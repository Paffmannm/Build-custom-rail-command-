#!/usr/bin/env python3
"""
Rail Command — eWeLink Bridge
═══════════════════════════════════════════════════════════════
A lightweight local Python server that:
  1. Authenticates with the eWeLink cloud API (REST)
  2. Controls your relay boards via WebSocket
     (WebSocket bypasses REST permission restrictions that
      affect third-party app IDs)
  3. Serves your train-commander.html on http://localhost:8080
  4. Handles CORS so the HTML file can call the bridge freely

HOW TO RUN:
  python3 ewelink_bridge.py
  Then open: http://localhost:8080/train-commander.html

REQUIREMENTS:
  Python 3.7+ — no external packages needed (stdlib only)

YOUR SETUP:
  1. Replace APPID / APP_SECRET below with your own eWeLink
     developer credentials from https://dev.ewelink.cc
     (or keep the defaults to try — may stop working anytime)
  2. Put this file in the same folder as train-commander.html
  3. Run it, then log in via the UI
═══════════════════════════════════════════════════════════════
"""
import json, hmac, hashlib, time, random, string, base64
import urllib.request, urllib.parse, urllib.error
import threading, ssl
from http.server import HTTPServer, BaseHTTPRequestHandler

# ── eWeLink App Credentials ───────────────────────────────────────────────────
# Get your own at https://dev.ewelink.cc → My Apps → Create App
# These defaults are borrowed third-party credentials and may stop working.
APPID      = "YOUR_EWELINK_APP_ID"
APP_SECRET = "YOUR_EWELINK_APP_SECRET"
# ─────────────────────────────────────────────────────────────────────────────

config = {"api_base": "https://us-apia.coolkit.cc", "region": "us"}

# In-memory token store — resets each time the bridge restarts
token_store = {
    "access_token": None,
    "apikey": None,
    "expires_at": 0
}


def nonce(n=8):
    """Generate a random nonce string for API requests."""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=n))


def sign_body(data_bytes):
    """HMAC-SHA256 sign the request body using APP_SECRET."""
    return base64.b64encode(
        hmac.new(APP_SECRET.encode(), data_bytes, hashlib.sha256).digest()
    ).decode()


def login(email, password):
    """
    Authenticate with eWeLink REST API.
    Stores access token + apikey in token_store on success.
    Accepts email or phone number as the first argument.
    """
    payload = {"password": password, "countryCode": "+1"}
    if "@" in email:
        payload["email"] = email
    else:
        payload["phoneNumber"] = email

    body = json.dumps(payload).encode()
    headers = {
        "Authorization": "Sign " + sign_body(body),
        "Content-Type": "application/json",
        "X-CK-Appid": APPID,
    }
    req = urllib.request.Request(
        config["api_base"] + "/v2/user/login",
        data=body, headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            result = json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            result = json.loads(e.read())
        except:
            result = {"error": e.code, "msg": str(e)}
    except Exception as e:
        result = {"error": -1, "msg": str(e)}

    print(f"[login] error={result.get('error')} msg={result.get('msg','')}")

    if result.get("error") == 0:
        d = result["data"]
        token_store["access_token"] = d.get("at") or d.get("accessToken")
        token_store["apikey"]        = d.get("user", {}).get("apikey")
        token_store["expires_at"]    = time.time() + 2592000  # 30 days

        # Switch to the correct regional API endpoint
        region = d.get("region", "us")
        config["region"]   = region
        config["api_base"] = f"https://{region}-apia.coolkit.cc"
        print(f"[login] OK — region={region}")
        return True

    return False


def get_devices():
    """Fetch list of all devices from eWeLink account."""
    token = token_store.get("access_token")
    if not token:
        return {"error": -1, "msg": "Not logged in"}

    nc, ts = nonce(), str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "X-CK-Appid": APPID,
        "X-CK-Nonce": nc,
        "X-CK-Ts": ts,
        "Authorization": f"Bearer {token}",
    }
    req = urllib.request.Request(
        config["api_base"] + "/v2/device/thing",
        headers=headers, method="GET"
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())
    except Exception as e:
        return {"error": -1, "msg": str(e)}


def control_via_ws(device_id, channel, on):
    """
    Control a relay channel via eWeLink WebSocket API.

    Why WebSocket instead of REST?
    The eWeLink REST control endpoint requires official app permissions
    that third-party app IDs don't have. The WebSocket API (used by the
    official mobile app) works fine with any valid access token.

    Args:
        device_id (str): eWeLink device ID (find in the eWeLink app)
        channel (int):   Channel number, 1-indexed (e.g. 1, 2, 3, 4)
        on (bool):       True = turn on, False = turn off

    Returns:
        dict: {"error": 0} on success, {"error": N, "msg": "..."} on failure
    """
    token  = token_store.get("access_token")
    apikey = token_store.get("apikey")
    if not token or not apikey:
        return {"error": -1, "msg": "Not logged in"}

    region  = config.get("region", "us")
    ws_host = f"{region}-pconnect3.coolkit.cc"

    result = {"error": -1, "msg": "WebSocket timeout"}

    try:
        import struct, os

        # Open SSL WebSocket connection
        ctx   = ssl.create_default_context()
        sock  = __import__("socket").create_connection((ws_host, 8080), timeout=10)
        ssock = ctx.wrap_socket(sock, server_hostname=ws_host)

        # WebSocket HTTP upgrade handshake
        ws_key = base64.b64encode(os.urandom(16)).decode()
        handshake = (
            f"GET /api/ws HTTP/1.1\r\n"
            f"Host: {ws_host}:8080\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"\r\n"
        )
        ssock.send(handshake.encode())

        # Consume the HTTP response headers
        resp = b""
        while b"\r\n\r\n" not in resp:
            resp += ssock.recv(1024)

        def ws_send(msg_str):
            """Send a masked WebSocket text frame (client→server must be masked)."""
            data   = msg_str.encode()
            mask   = os.urandom(4)
            masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            length = len(data)
            if length < 126:
                header = bytes([0x81, 0x80 | length]) + mask
            elif length < 65536:
                header = bytes([0x81, 0xFE]) + struct.pack(">H", length) + mask
            else:
                header = bytes([0x81, 0xFF]) + struct.pack(">Q", length) + mask
            ssock.send(header + masked)

        def ws_recv():
            """Read one WebSocket text frame from server."""
            header = ssock.recv(2)
            if len(header) < 2:
                return None
            length = header[1] & 0x7F
            if length == 126:
                length = struct.unpack(">H", ssock.recv(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", ssock.recv(8))[0]
            data = b""
            while len(data) < length:
                data += ssock.recv(length - len(data))
            return data.decode()

        # Step 1: Authenticate the WebSocket session ("userOnline")
        login_msg = json.dumps({
            "action":     "userOnline",
            "userAgent":  "app",
            "version":    8,
            "nonce":      nonce(),
            "apkVesrion": "1.8",   # typo is intentional — matches eWeLink protocol
            "os":         "ios",
            "at":         token,
            "apikey":     apikey,
            "ts":         str(int(time.time())),
            "model":      "iPhone10,6",
            "romVersion": "11.1.2",
            "sequence":   str(int(time.time() * 1000))
        })
        ws_send(login_msg)
        resp1 = ws_recv()
        print(f"[ws] userOnline response: {resp1[:200] if resp1 else None}")

        r1 = json.loads(resp1) if resp1 else {}
        if r1.get("error") != 0:
            result = {"error": r1.get("error"), "msg": r1.get("reason", "WS auth failed")}
            ssock.close()
            return result

        # Step 2: Send the control command
        # "outlet" is 0-indexed in the eWeLink protocol, so subtract 1 from channel
        ctrl_msg = json.dumps({
            "action":    "update",
            "userAgent": "app",
            "params": {
                "switches": [{"switch": "on" if on else "off", "outlet": channel - 1}]
            },
            "apikey":   apikey,
            "deviceid": device_id,
            "sequence": str(int(time.time() * 1000)),
            "ts":       "0"
        })
        ws_send(ctrl_msg)
        resp2 = ws_recv()
        print(f"[ws] control response: {resp2[:200] if resp2 else None}")

        ssock.close()
        r2 = json.loads(resp2) if resp2 else {}
        result = {"error": 0} if r2.get("error") == 0 else \
                 {"error": r2.get("error", -1), "msg": r2.get("reason", "control failed")}

    except Exception as e:
        print(f"[ws] exception: {e}")
        result = {"error": -1, "msg": str(e)}

    print(f"[control] device={device_id} CH{channel} {'ON' if on else 'OFF'} → {result}")
    return result


# ── HTTP Request Handler ──────────────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):
    """
    Handles all HTTP requests to the local bridge server.

    Routes:
      GET  /                          → serves train-commander.html
      GET  /<filename>                → serves any file in current directory
      GET  /ewelink/status            → {"authenticated": true/false}
      GET  /ewelink/devices           → list of eWeLink devices
      POST /ewelink/login             → {"email": "...", "password": "..."}
      POST /ewelink/control           → {"device_id": "...", "channel": N, "on": true/false}
    """

    def log_message(self, *a):
        pass  # Suppress default access log spam; control messages print their own logs

    def cors(self):
        """Add CORS headers so the HTML file can call this from any origin."""
        self.send_header("Access-Control-Allow-Origin",  "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        """Preflight CORS requests."""
        self.send_response(200)
        self.cors()
        self.end_headers()

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path

        if p == "/ewelink/status":
            self.send_json({"authenticated": token_store["access_token"] is not None})
            return

        if p == "/ewelink/devices":
            self.send_json(get_devices())
            return

        # Serve static files from the current directory
        try:
            fname = p.lstrip("/") or "train-commander.html"
            with open(fname, "rb") as f:
                data = f.read()
            self.send_response(200)
            ct = "text/html" if fname.endswith(".html") else "application/octet-stream"
            self.send_header("Content-Type", ct)
            self.cors()
            self.end_headers()
            self.wfile.write(data)
        except FileNotFoundError:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body   = json.loads(self.rfile.read(length)) if length else {}
        p      = urllib.parse.urlparse(self.path).path

        if p == "/ewelink/login":
            success = login(body.get("email", ""), body.get("password", ""))
            if success:
                self.send_json({"ok": True})
            else:
                self.send_json({"ok": False, "msg": "Login failed — check credentials"}, 401)
            return

        if p == "/ewelink/control":
            result = control_via_ws(
                body.get("device_id"),
                body.get("channel", 1),
                body.get("on", False)
            )
            self.send_json(result)
            return

        self.send_json({"error": "Unknown endpoint"}, 404)


# ── Entry Point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    PORT = 8080
    print("=" * 52)
    print("  Rail Command — eWeLink Bridge")
    print("=" * 52)
    print(f"  Open: http://localhost:{PORT}/train-commander.html")
    print(f"  API:  http://localhost:{PORT}/ewelink/status")
    print("  Press Ctrl+C to stop")
    print("=" * 52)
    HTTPServer(("", PORT), Handler).serve_forever()
