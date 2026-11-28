# Concept2 PM5 Phase 1 — live Bluetooth data reader

**TLDR: A proof-of-concept Python program that connects to a single PM5 via Bluetooth and prints the rowing data it receives**

This is a small Python command-line proof of concept for macOS. It scans for a
Concept2 PM5, connects to one monitor, subscribes to its live rowing data, and
prints elapsed time, cumulative distance, pace, speed, and stroke rate.

It uses the official Concept2 PM5 Bluetooth Smart interface and the Bleak
Python BLE library. It is for one PM5 only; multi-monitor support comes later.

## Requirements

- A Concept2 PM5 monitor (not PM3/PM4).
- A Mac with Bluetooth enabled.
- macOS 10.15 or newer.
- Python 3.10 or newer.
- The PM5 must be available for a Bluetooth connection.

## 1. Prepare the PM5

1. Wake the monitor with its Menu button.
2. From the Main Menu, open **More Options**.
3. Select **Turn Wireless ON** (some firmware versions may show **Connect**).
4. Leave the monitor on the **Connect Device** screen while running the script.
5. If a phone/tablet app is already connected, disconnect it first.

The PM5 should display a device identifier while it is advertising. You do not
need to pair it in macOS Bluetooth Settings first; the script connects through
BLE directly.

## 2. Set up the Python project

Open Terminal and move into this folder:

```bash
cd phase1
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install the dependency:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 3. Run it

```bash
python main.py
```

The program scans for 12 seconds, lists possible PM5s, and asks you to select
one. Once connected, start rowing and watch the live values update.

Stop with `Ctrl+C`.

## macOS Bluetooth permission

The first time Python/Bleak accesses Bluetooth, macOS should ask for
permission. Choose **Allow**.

If you denied it or do not see a prompt:
1. Open **System Settings**.
2. Go to **Privacy & Security → Bluetooth**.
3. Enable access for the app launching Python (often Terminal, iTerm, or your
   IDE).
4. Quit and reopen that app, then run the script again.

Also make sure Bluetooth is enabled under **System Settings → Bluetooth**.

## Troubleshooting

- **No PM5 appears:** confirm the PM5 is on its Connect Device screen, move
  the Mac close to it, and make sure another phone/tablet is not connected.
- **A device appears but does not connect:** restart the PM5 wireless mode and
  try again. macOS may cache BLE identifiers; scan again after toggling
  wireless off/on.
- **No Bluetooth permission prompt:** check System Settings → Privacy & Security
  → Bluetooth for Terminal/your IDE.
- **The monitor connects but data does not change:** start a workout or begin
  rowing; confirm the script subscribed to the General Status characteristic.
- **Wrong Python:** run `python3 --version`. Use Python 3.10+.

## Notes / limitations

- This prototype is intended to validate one monitor. It does not yet provide
  a web server, race synchronization, reconnection logic, or multiple monitor
  support.
- PM5 data is decoded from the Concept2 Bluetooth specification. General
  Status provides elapsed time and cumulative distance. Additional Status 1
  provides speed, stroke rate, heart rate, and current/average 500m pace.
- The sample-rate request asks for one update per second. The monitor may use
  its default if it does not accept the write.
- No data is uploaded anywhere; output stays in this local terminal.
