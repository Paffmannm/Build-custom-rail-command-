# 🚂 Rail Command — Model Train Web Controller

A sleek, single-file web dashboard for controlling a model train layout via **eWeLink WiFi relay boards** and **Lionel LionChief Bluetooth** locomotives. Built for O-gauge layouts with multiple loops, trolleys, lighting systems, and track switches.

![Rail Commander Screenshot](screenshot.png)

---

## Features

- **4 LionChief Bluetooth locomotive panels** — speed, direction, horn, bell, lights, emergency stop
- **Track power control** — Elevated Loop, Yard Track, Outer Loop, Outside & Elevated Trolleys
- **Lighting system** — Individual tower lights, right-side towers, crossing signals (Showtime Start sequence)
- **Track switches** — Momentary ML1/ML2 switch control via eWeLink
- **Train Roster** — Full rolling stock inventory with filter tabs
- **Layout map** — Visual canvas track diagram
- **Activity log** — Real-time command log
- **PWA ready** — Installable as a home screen app on mobile/desktop

---

## Hardware Requirements

| Board | Role | Channels |
|---|---|---|
| **Main Smart Board** (eWeLink WiFi) | Track power + right-side lights | CH1=Elevated Loop, CH2=Yard, CH3=Right Towers, CH4=Outer Loop |
| **Lights Board** (eWeLink WiFi) | Left-side light towers | CH1=Tower A, CH2=Tower B, CH3=Tower C, CH4=Tower D |
| **Trolley Board** (eWeLink WiFi, CK-BL602-4SW-HS) | Trolleys + crossings | CH1=Outside Trolley, CH2=Elevated Trolley, CH3=Crossing, CH4=Crossing 2 |

Compatible relay boards: any **4-channel eWeLink WiFi relay** (SONOFF, CK-BL602-4SW-HS, etc.)

Locomotives must support **Lionel LionChief Bluetooth** protocol.

---

## Setup

### 1. Clone / Download

```bash
git clone https://github.com/YOUR_USERNAME/rail-command.git
```

Or just download `rail-commander.html` — it's a single self-contained file.

### 2. Configure Your Device IDs

Open `rail-commander.html` in a text editor and replace the placeholder device IDs with your actual eWeLink device IDs. Find these in the eWeLink app under each device's settings.

Search for and replace:

| Placeholder | Replace With | Where to find it |
|---|---|---|
| `YOUR_MAIN_BOARD_DEVICE_ID` | Your Main Smart Board ID | eWeLink app → device → Device ID |
| `YOUR_LIGHTS_BOARD_DEVICE_ID` | Your Lights Board ID | eWeLink app → device → Device ID |
| `YOUR_TROLLEY_BOARD_DEVICE_ID` | Your Trolley Board ID | eWeLink app → device → Device ID |

### 3. eWeLink Login

Open the file in a browser, click **CONNECT** on the Lights or Tracks panel, and log in with your eWeLink credentials. The system uses eWeLink's web API for device control.

### 4. Bluetooth Locomotives

Click **CONNECT** on any locomotive panel. Your browser will scan for nearby Bluetooth devices — select your LionChief locomotive. Requires a Chromium-based browser (Chrome, Edge, Opera) for Web Bluetooth support.

> ⚠️ Web Bluetooth is **not supported in Firefox or Safari**.

### 5. Open the File

Just open `rail-commander.html` directly in Chrome or Edge — no server needed.

```
File → Open → rail-commander.html
```

Or serve locally for PWA install:
```bash
npx serve .
```

---

## Customizing the Locomotive Roster

In the JavaScript section near the top, find the `const ROSTER = [...]` array and edit it with your own rolling stock. Each entry looks like:

```js
{type:'Engine', color:'Black', name:'My Locomotive Name'},
```

Types used for filter tabs: `Engine`, `Boxcar`, `Caboose`, `Coal Hopper`, `Passenger Car`, `Flat Car`, `Oil Car`, `Follower Car`, `Trolley`, `Other`

---

## Customizing Locomotive Panels

In the `trains` object, update labels to match your engines:

```js
const trains = {
  1:{..., label:'YOUR ENGINE NAME'},
  2:{..., label:'YOUR ENGINE NAME'},
  3:{..., label:'YOUR ENGINE NAME'},
  4:{..., label:'YOUR ENGINE NAME'}
};
```

---

## Channel Mapping Notes

- **swSend(ch, on/off)** → controls Main Smart Board
- **sw3Toggle(ch)** → controls Lights Board  
- **sw4Toggle(ch)** / **sw4Send(ch, on/off)** → controls Trolley Board
- **crossingToggle()** → Trolley Board CH3
- Switch channels (ML1/ML2) fire momentary pulses (~1 second) to avoid motor damage

---

## Browser Compatibility

| Feature | Chrome | Edge | Firefox | Safari |
|---|---|---|---|---|
| eWeLink control | ✅ | ✅ | ✅ | ✅ |
| Bluetooth locomotives | ✅ | ✅ | ❌ | ❌ |
| PWA install | ✅ | ✅ | ⚠️ | ⚠️ |

---

## Tech Stack

- Pure HTML/CSS/JavaScript — zero dependencies, zero build step
- [eWeLink Web API](https://ewelink.cc) for relay board control
- [Web Bluetooth API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Bluetooth_API) for LionChief
- Google Fonts: Bebas Neue, Share Tech Mono, Rajdhani

---

## License

MIT — use it, modify it, run your layout with it.

---

## The Bridge — eWeLink Local Server

The `ewelink_bridge.py` is a required local Python server that acts as the middleman between your browser and eWeLink's cloud. It's needed because:

- Browsers can't directly call eWeLink's WebSocket API (CORS restriction)
- eWeLink's REST control API blocks third-party app IDs — WebSocket works around this

### How it works

```
[train-commander.html]  →  [ewelink_bridge.py:8080]  →  [eWeLink Cloud]
     (your browser)           (runs on your PC)           (relay boards)
```

The bridge runs entirely on your local machine. Nothing is sent to any external server except eWeLink itself.

### Running the bridge

```bash
python3 ewelink_bridge.py
```

Then open: **http://localhost:8080/train-commander.html**

> ⚠️ Both files must be in the **same folder**. The bridge serves the HTML file.

### App credentials

By default the bridge uses placeholder credentials. Get your own free developer credentials at **https://dev.ewelink.cc** → My Apps → Create App, then replace `YOUR_EWELINK_APP_ID` and `YOUR_EWELINK_APP_SECRET` at the top of `ewelink_bridge.py`.

### Bridge API endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/ewelink/status` | Check if logged in |
| POST | `/ewelink/login` | `{"email": "...", "password": "..."}` |
| POST | `/ewelink/control` | `{"device_id": "...", "channel": 1, "on": true}` |
| GET | `/ewelink/devices` | List all devices on the account |
| GET | `/<filename>` | Serves static files from current directory |
