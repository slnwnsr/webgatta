"""
Webgatta Phase 2: connect to multiple Concept2 PM5 monitors and display live data.
Requires Python 3.10+ and Bleak 1.x.
"""
import asyncio
import sys
import time
from dataclasses import dataclass
from typing import Optional

from bleak import BleakClient, BleakScanner

SCAN_SECONDS = 12
SAMPLE_RATE_VALUE = 0  # Request approximately one notification per second.

GENERAL_STATUS_UUID = "CE060031-43E5-11E4-916C-0800200C9A66"
ADDITIONAL_STATUS_1_UUID = "CE060032-43E5-11E4-916C-0800200C9A66"
SAMPLE_RATE_UUID = "CE060034-43E5-11E4-916C-0800200C9A66"


@dataclass
class MonitorState:
    name: str
    address: str
    status: str = "Selected"
    elapsed_seconds: Optional[float] = None
    distance_m: Optional[float] = None
    speed_mps: Optional[float] = None
    stroke_rate: Optional[int] = None
    heart_rate: Optional[int] = None
    current_pace_seconds: Optional[float] = None
    average_pace_seconds: Optional[float] = None
    last_update: Optional[float] = None
    error: Optional[str] = None


def u24(data, offset):
    return int.from_bytes(data[offset:offset + 3], "little")


def u16(data, offset):
    return int.from_bytes(data[offset:offset + 2], "little")


def decode_general_status(data, state):
    # Elapsed time is in 0.01-second units; distance is in 0.1-metre units.
    if len(data) < 6:
        return
    state.elapsed_seconds = u24(data, 0) * 0.01
    state.distance_m = u24(data, 3) * 0.1
    state.last_update = time.time()


def decode_additional_status_1(data, state):
    if len(data) < 11:
        return
    speed = u16(data, 3)
    stroke_rate = data[5]
    heart_rate = data[6]
    current_pace = u16(data, 7)
    average_pace = u16(data, 9)

    state.speed_mps = None if speed == 0xFFFF else speed * 0.001
    state.stroke_rate = None if stroke_rate == 0xFF else stroke_rate
    state.heart_rate = None if heart_rate in (0, 0xFF) else heart_rate
    state.current_pace_seconds = (
        None if current_pace == 0xFFFF else current_pace * 0.01
    )
    state.average_pace_seconds = (
        None if average_pace == 0xFFFF else average_pace * 0.01
    )
    state.last_update = time.time()


def fmt_time(seconds):
    if seconds is None:
        return "--:--"
    tenths = int(seconds * 10)
    minutes, remainder = divmod(tenths, 600)
    whole_seconds, tenth = divmod(remainder, 10)
    return f"{minutes:02d}:{whole_seconds:02d}.{tenth}"


def fmt_pace(seconds):
    if seconds is None:
        return "--:--"
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def render_dashboard(states):
    sys.stdout.write("\033[2J\033[H")
    print("WEBGATTA — LIVE PM5 DASHBOARD")
    print("=" * 112)
    print(
        f"{'MONITOR':<24} {'STATUS':<18} {'TIME':>9} {'DISTANCE':>12} "
        f"{'PACE /500m':>12} {'AVG /500m':>11} {'SPM':>6} {'HR':>5}"
    )
    print("-" * 112)
    for s in states:
        distance = "--" if s.distance_m is None else f"{s.distance_m:.1f} m"
        spm = "--" if s.stroke_rate is None else str(s.stroke_rate)
        hr = "--" if s.heart_rate is None else str(s.heart_rate)
        print(
            f"{s.name[:23]:<24} {s.status[:18]:<18} {fmt_time(s.elapsed_seconds):>9} "
            f"{distance:>12} {fmt_pace(s.current_pace_seconds):>12} "
            f"{fmt_pace(s.average_pace_seconds):>11} {spm:>6} {hr:>5}"
        )
        if s.error:
            print(f"    Last error: {s.error[:140]}")
    print("-" * 112)
    print("Distance is cumulative distance reported by the PM5.")
    print("Press Ctrl+C to stop. Disconnected monitors are retried automatically.")
    sys.stdout.flush()


def choose_devices(devices):
    if not devices:
        print("\nNo PM5 monitors were found.")
        print("Make sure each PM5 is awake and wireless is enabled.")
        return []

    print(f"\nFound {len(devices)} possible PM5 monitor(s):")
    for i, device in enumerate(devices, 1):
        print(f"  {i}. {device.name} [{device.address}]")
    print("\nEnter 'all' to connect to every monitor, or numbers separated by commas.")
    while True:
        choice = input("Monitors to connect to: ").strip().lower()
        if choice == "all":
            return devices
        try:
            indexes = [int(x.strip()) for x in choice.split(",") if x.strip()]
            if not indexes or any(i < 1 or i > len(devices) for i in indexes):
                raise ValueError
            indexes = list(dict.fromkeys(indexes))
            return [devices[i - 1] for i in indexes]
        except ValueError:
            print(f"Enter 'all' or valid numbers from 1 to {len(devices)}.")


async def monitor_device(device, state):
    """Keep this PM5 connected; retry it independently if its link drops."""
    while True:
        try:
            state.status = "Connecting"
            state.error = None
            async with BleakClient(device, timeout=20.0) as client:
                def general_callback(_sender, data):
                    decode_general_status(bytearray(data), state)

                def additional_callback(_sender, data):
                    decode_additional_status_1(bytearray(data), state)

                await client.start_notify(GENERAL_STATUS_UUID, general_callback)
                await client.start_notify(ADDITIONAL_STATUS_1_UUID, additional_callback)

                try:
                    await client.write_gatt_char(
                        SAMPLE_RATE_UUID, bytes([SAMPLE_RATE_VALUE]), response=True
                    )
                except Exception as exc:
                    state.error = f"Sample-rate setting unavailable: {exc}"

                state.status = "Connected"
                while client.is_connected:
                    await asyncio.sleep(0.5)

            state.status = "Disconnected; retrying"
        except asyncio.CancelledError:
            state.status = "Stopped"
            raise
        except Exception as exc:
            state.status = "Disconnected; retrying"
            state.error = f"{type(exc).__name__}: {exc}"
        await asyncio.sleep(5)


async def dashboard_loop(states):
    while True:
        render_dashboard(states)
        await asyncio.sleep(0.5)


async def run():
    print(f"Scanning for Concept2 PM5 monitors for {SCAN_SECONDS} seconds...")
    found = await BleakScanner.discover(timeout=SCAN_SECONDS)
    # On macOS/Bleak, BLEDevice does not necessarily expose .metadata.
    # Use the advertised device name, as in the corrected Phase 1 scanner.
    pm5s = [d for d in found if d.name and "PM5" in d.name.upper()]
    selected = choose_devices(pm5s)
    if not selected:
        return

    states = [
        MonitorState(name=d.name or f"PM5 {i}", address=d.address, status="Starting")
        for i, d in enumerate(selected, 1)
    ]
    print(f"\nStarting {len(selected)} independent monitor connection(s)...")
    await asyncio.sleep(1)

    tasks = [
        asyncio.create_task(monitor_device(d, s))
        for d, s in zip(selected, states)
    ]
    screen = asyncio.create_task(dashboard_loop(states))
    try:
        await asyncio.gather(*tasks, screen)
    finally:
        for task in tasks + [screen]:
            task.cancel()
        await asyncio.gather(*tasks, screen, return_exceptions=True)
        print("\nWebgatta Phase 2 stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nStopping Webgatta Phase 2...")
