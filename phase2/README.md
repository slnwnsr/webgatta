# Webgatta — Phase 2: multiple PM5 monitors

**TLDR: A continuation of the previous prototype that works with multiple PM5 connections at the same time instead of just one**

This prototype scans for nearby Concept2 PM5 monitors, lets you select one or
more, connects to them concurrently, and displays their live data in a terminal
dashboard.

## Requirements

- macOS with Bluetooth enabled
- Python 3.10 or newer
- One or more awake Concept2 PM5 monitors
- Wireless enabled on each PM5

## 1. Enable wireless on each PM5

1. Wake the PM5.
2. Open **More Options** from the menu.
3. Select **Turn Wireless ON** (wording can vary by firmware).
4. Leave the monitor awake, preferably on its device connection screen.

You do not need to pair the PM5 manually in macOS Bluetooth Settings.

## 2. Install

In Terminal, change into the extracted project directory:

```bash
cd ~/Downloads/webgatta_phase2
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If you already have a working Phase 1 virtual environment, you can activate
that environment and install Bleak there instead.

## 3. Run

```bash
python main.py
```

After the scan, enter `all` to connect to every detected PM5, or enter monitor
numbers separated by commas, such as `1,3`.

The dashboard refreshes twice per second. The program requests PM5 data at
approximately one update per second. Press **Ctrl+C** to stop.

## macOS Bluetooth permission

If scanning or connecting fails, open **System Settings → Privacy & Security
→ Bluetooth** and allow Terminal (or the IDE running Python) to use Bluetooth.
Also confirm Bluetooth is enabled in macOS.

## Notes and limitations

- The Mac opens one BLE connection per selected PM5. The number of simultaneous
  connections depends on the Mac, Bluetooth environment, and PM5 firmware.
  Start by testing with two monitors.
- If one monitor disconnects, only that monitor is retried (after five seconds);
  the other connections continue.
- Discovery filters on the advertised name containing `PM5`. If a PM5 is visible
  in another BLE scanner but not listed here, its advertised name may differ.
- This phase displays live data only. It does not yet synchronize race starts,
  assign lane names, or provide the browser-based race visualization.
- The sample-rate write is best-effort; monitor firmware may use its own default.
- If you encounter an error, keep the full traceback and note how many PM5s
  were awake and selected.
