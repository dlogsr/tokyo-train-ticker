# Tokyo Train Ticker

Real-time Tokyo train departure board for Raspberry Pi + Adafruit PiTFT 2.8" (320×240). Works in demo mode with no API key, or live with a free ODPT key.

![320×240 display](https://img.shields.io/badge/display-320×240-informational) ![Python 3](https://img.shields.io/badge/python-3.9+-blue) ![License](https://img.shields.io/badge/license-MIT-green)

## Features

- **Station mode** — next trains at a station, platform filter, 60-min lookahead
- **Line mode** — all current trains on a line with journey and delay info
- **Loop mode** — follows one Yamanote train around the loop, styled after JR's in-train display (map and next-stops views, light/dark; tap the header to switch theme). On the angled next-stops strip, Pensta cycles through Wave, Conductor, and Waddle when the tracked train or its next stop changes.
- **Demo mode** — realistic simulated data with peak-hour headways, no API key needed
- **Pi display** — direct `/dev/fb0` framebuffer rendering via Pillow, no X11/SDL required
- **Touch input** — capacitive touchscreen support for navigation on Pi

Pensta animates on the web (including the Android app) and the Pi. The wide Android widget uses a still pose for the current train phase. The artwork is drawn in `frontend/pensta/draw.py`; regenerate the web SVG and both device atlases with `python3 frontend/pensta/draw.py --devices` (ImageMagick required only to regenerate the atlases).

## Screenshots

Captured from the Pi's 320×240 screen, showing live ODPT data.

| Station | Line |
|---|---|
| ![Station board for Shibuya](docs/screenshots/pi-station.png) | ![Trains on the Yamanote line](docs/screenshots/pi-line.png) |

| Loop: map | Loop: next stops | Loop: light theme |
|---|---|---|
| ![Yamanote loop map with the tracked train](docs/screenshots/pi-loop-map.png) | ![Next five stops with transfers](docs/screenshots/pi-loop-strip.png) | ![Loop map in the light theme](docs/screenshots/pi-loop-map-light.png) |

## Architecture

```
browser / Pi display
        │  HTTP + WebSocket
        ▼
FastAPI backend (port 8000)
        │
        ▼
ODPT API  ──or──  demo data generator
```

- **`backend/`** — FastAPI server, ODPT client, demo data, WebSocket push
- **`frontend/`** — single-page 320×240 UI (HTML/CSS/JS)
- **`pi/`** — framebuffer renderer + systemd service files

## Quick Start

### Prerequisites

- Python 3.9+
- (Optional) Free ODPT API key from [developer.odpt.org](https://developer.odpt.org/)

### Run locally

```bash
make install       # create venv + install deps
cp .env.example .env
# edit .env — leave ODPT_API_KEY blank to use demo mode
make dev           # starts server + opens http://localhost:8000
```

### Docker

```bash
docker-compose up
```

### Deploy to Railway

This repo builds and runs as-is on [Railway](https://railway.app):

1. Push this repo to GitHub (already done if you're reading this from there).
2. On Railway: **New Project → Deploy from GitHub repo** and pick this repo.
3. Railway detects the root `Dockerfile` and builds it automatically — no config needed.
4. (Optional) Set the `ODPT_API_KEY` environment variable in the Railway service settings for live data; leave it unset to run in demo mode.
5. Railway assigns a public URL and injects `PORT`, which the container already listens on.

`railway.json` pins the build to the Dockerfile and adds a `/api/status` healthcheck.

## Configuration

Copy `.env.example` to `.env` and edit:

| Variable | Default | Description |
|---|---|---|
| `ODPT_API_KEY` | _(empty)_ | ODPT API key — leave blank for demo mode |
| `DEFAULT_STATION` | `shibuya` | Station shown on boot |
| `DEFAULT_MODE` | `station` | Boot mode: `station` or `line` |

## Raspberry Pi Setup

Tested on Pi Zero 2 W with Adafruit PiTFT 2.8" (320×240, SPI, `/dev/fb0`).

### First-time setup (on the Pi)

```bash
git clone https://github.com/dlogsr/tokyo-train-ticker.git && cd tokyo-train-ticker
bash pi/setup.sh                                   # packages, /opt install, display overlay, services
sudo nano /opt/tokyo-train-ticker/.env             # ODPT_API_KEY / ODPT_CHALLENGE_KEY (optional)
sudo reboot
sudo bash /opt/tokyo-train-ticker/pi/setup_touch.sh  # tap the crosshairs to calibrate touch
```

The display service renders directly to the framebuffer (`/dev/fb0`). No desktop environment needed.

### Deploying updates (from your dev machine)

```bash
pi/deploy.sh --dry-run   # show what would change
pi/deploy.sh             # sync working tree to /opt, restart services
```

The deployed commit is recorded in `/opt/tokyo-train-ticker/VERSION`. Override the target with `PI_HOST=user@host`.

### Check status

```bash
sudo systemctl status tokyo-train-backend tokyo-train-display
sudo journalctl -u tokyo-train-display -f
```

## Makefile

| Target | Description |
|---|---|
| `make dev` | Start dev server with hot reload |
| `make install` | Create venv and install dependencies |
| `make stop` | Kill the running server |

## Android App

`android/` is a native Android wrapper around this same backend, plus a resizable
home-screen widget:

- **App** — a thin WebView shell that loads the existing `frontend/` UI from whatever
  backend URL you point it at (a Railway deployment, or your Pi's LAN address).
- **Widget** — a native, resizable home-screen widget (**2×2** and up) showing either the
  next departures for one station (refreshes every 5 minutes, or on tap) or one train on
  the **Yamanote loop** (about once a minute while the phone is awake). It's configured
  independently of the app: pick a backend URL, station and mode when you place it.

| Widget: map | Widget: next stops | App |
|---|---|---|
| ![Loop widget showing the map](docs/screenshots/android-widget-map.png) | ![Loop widget showing the next stops](docs/screenshots/android-widget-strip.png) | <img src="docs/screenshots/android-app-loop.png" alt="Loop mode in the Android app" width="220"> |

Screenshots show demo data (marked DEMO), which is what you get without ODPT keys.

### CI builds

Every push to `android/**` runs [`.github/workflows/android.yml`](.github/workflows/android.yml),
which builds a debug APK and uploads it as a workflow artifact (**Actions tab → latest
run → Artifacts**). Pushing a tag like `android-v1` also attaches the APK to a GitHub
Release. The debug build is signed with Gradle's auto-generated debug key — fine for
sideloading onto your own device, not for the Play Store.

### Build locally

```bash
cd android
./gradlew assembleDebug
# APK lands at app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Requires JDK 17+ and the Android SDK (`ANDROID_HOME`/`local.properties` → `sdk.dir`).

### Using it

1. Open the app once and enter your backend URL (e.g. your Railway URL, or
   `http://192.168.1.20:8000` for a Pi on your LAN).
2. Long-press the home screen → **Widgets** → **Tokyo Train Ticker** → drag it out,
   which opens the station picker (same backend URL + a station from `/api/stations`).
3. Drag the widget's handles to resize it — the layout switches automatically (3 departure
   rows at 2×2, 4 rows with platform/delay at 4×2; the loop map needs 4 columns).
4. On a loop widget, tap the body to switch between map and next stops, or the header to
   open the app. Long-press the widget → edit to change its mode or style.
