"""
Concept2 PM5 Phase 1: read live data from one PM5 over Bluetooth LE.

Tested design target: macOS + Python + Bleak.
Requires the PM5 to be on its "Connect Device" / wireless pairing screen.
"""

import asyncio
import sys
from datetime import timedelta

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

# Concept2 proprietary UUID base: CE06XXXX-43E5-11E4-916C-0800200C9A66
ROWING_SERVICE_UUID = "CE060030-43E5-11E4-916C-0800200C9A66"
GENERAL_STATUS_UUID = "CE060031-43E5-11E4-916C-0800200C9A66"
ADDITIONAL_STATUS_1_UUID = "CE060032-43E5-11E4-916C-0800200C9A66"
SAMPLE_RATE_UUID = "CE060034-43E5-11E4-916C-0800200C9A66"

SCAN_SECONDS = 12


def u24_le(data: bytearray, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 3], byteorder="little")


def pace_text(seconds_per_500m: float | None) -> str:
    if seconds_per_500m is None or seconds_per_500m <= 0:
        return "--:--"
    whole = int(seconds_per_500m)
    return f"{whole // 60}:{whole % 60:02d}"


def parse_general_status(data: bytearray) -> dict:
    # Concept2 spec: 19 bytes; time in 0.01s units, distance in 0.1m units.
    if len(data) < 6:
        raise ValueError(f"General Status packet too short: {len(data)} bytes")
    elapsed_s = u24_le(data, 0) * 0.01
    distance_m = u24_le(data, 3) * 0.1
    return {"elapsed_s": elapsed_s, "distance_m": distance_m}


def parse_additional_status_1(data: bytearray) -> dict:
    # Concept2 spec: elapsed time[0:3], speed[3:5], rate[5],
    # heart rate[6], current pace[7:9], average pace[9:11].
    if len(data) < 11:
        raise ValueError(f"Additional Status 1 packet too short: {len(data)} bytes")

    speed_m_s = int.from_bytes(data[3:5], "little") * 0.001
    stroke_rate = int(data[5])
    heart_rate_raw = int(data[6])
    current_pace_raw = int.from_bytes(data[7:9], "little")
    average_pace_raw = int.from_bytes(data[9:11], "little")

    current_pace = current_pace_raw * 0.01 if current_pace_raw not in (0, 65535) else None
    average_pace = average_pace_raw * 0.01 if average_pace_raw not in (0, 65535) else None

    return {
        "speed_m_s": speed_m_s,
        "stroke_rate_spm": stroke_rate,
        "heart_rate_bpm": heart_rate_raw if heart_rate_raw not in (0, 255) else None,
        "pace_500m_s": current_pace,
        "average_pace_500m_s": average_pace,
    }


def print_status(status: dict) -> None:
    elapsed = str(timedelta(seconds=int(status.get("elapsed_s", 0))))
    distance = status.get("distance_m")
    pace = status.get("pace_500m_s")
    speed = status.get("speed_m_s")
    rate = status.get("stroke_rate_spm")
    hr = status.get("heart_rate_bpm")

    fields = [
        f"time {elapsed}",
        f"distance {distance:.1f} m" if distance is not None else "distance --",
        f"pace {pace_text(pace)} /500m",
        f"speed {speed:.2f} m/s" if speed is not None else "speed --",
        f"rate {rate} spm" if rate is not None else "rate --",
    ]
    if hr is not None:
        fields.append(f"HR {hr} bpm")
    print("\r" + " | ".join(fields) + " " * 8, end="", flush=True)


async def choose_pm5():
    print(f"Scanning for Concept2 PM5 monitors for {SCAN_SECONDS} seconds...")
    devices = await BleakScanner.discover(timeout=SCAN_SECONDS)

    candidates = []
    for device in devices:
        name = device.name or ""
        uuids = []
        # PM5 commonly advertises a name containing PM5. Include devices
        # advertising the Concept2 rowing service even if the name is hidden.
        if "PM5" in name.upper() or ROWING_SERVICE_UUID.upper() in uuids:
            candidates.append(device)

    if not candidates:
        print("\nNo obvious PM5 found.")
        print("Nearby BLE devices seen:")
        for device in devices:
            print(f"  - {device.name or '(unnamed)'}  [{device.address}]")
        print("\nCheck that the PM5 is on its Connect Device screen, then try again.")
        return None

    print("\nFound possible PM5 monitor(s):")
    for i, device in enumerate(candidates, start=1):
        print(f"  {i}. {device.name or 'Unnamed PM5'}  [{device.address}]")

    while True:
        choice = input("Select a monitor number (or q to quit): ").strip().lower()
        if choice == "q":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(candidates):
            return candidates[int(choice) - 1]
        print("Please enter one of the listed numbers.")


async def run():
    device = await choose_pm5()
    if device is None:
        return

    print(f"\nConnecting to {device.name or device.address} ...")
    latest = {}
    last_print = 0.0

    def on_general_status(_sender, data: bytearray):
        nonlocal last_print
        try:
            latest.update(parse_general_status(data))
            # Print once we have the core distance/time data. Pace may arrive
            # on the separate Additional Status characteristic.
            print_status(latest)
        except (ValueError, IndexError) as exc:
            print(f"\nCould not parse general status: {exc}")

    def on_additional_status(_sender, data: bytearray):
        try:
            latest.update(parse_additional_status_1(data))
            print_status(latest)
        except (ValueError, IndexError) as exc:
            print(f"\nCould not parse additional status: {exc}")

    try:
        async with BleakClient(device, timeout=20.0) as client:
            print("Connected. Discovering PM5 characteristics...")
            services = client.services
            available = {c.uuid.upper() for s in services for c in s.characteristics}

            if GENERAL_STATUS_UUID.upper() not in available:
                print("This device did not expose the expected Concept2 General Status characteristic.")
                print("It may not be a PM5, or its firmware/connection mode may differ.")
                return

            # Request 1-second updates (0=1s, 1=500ms, 2=250ms, 3=100ms).
            # The spec describes this characteristic as read/write.
            if SAMPLE_RATE_UUID.upper() in available:
                try:
                    await client.write_gatt_char(SAMPLE_RATE_UUID, bytearray([0]), response=True)
                except BleakError as exc:
                    print(f"Note: couldn't set sample rate; using monitor default ({exc})")

            await client.start_notify(GENERAL_STATUS_UUID, on_general_status)
            if ADDITIONAL_STATUS_1_UUID.upper() in available:
                await client.start_notify(ADDITIONAL_STATUS_1_UUID, on_additional_status)
            else:
                print("Warning: Additional Status characteristic not found; pace/rate may be unavailable.")

            print("\nReceiving live data. Start rowing to see values change.")
            print("Press Ctrl+C to disconnect.\n")
            while client.is_connected:
                await asyncio.sleep(1)

    except KeyboardInterrupt:
        print("\nDisconnecting...")
    except BleakError as exc:
        print(f"\nBluetooth error: {exc}")
        print("Check macOS Bluetooth permission and that no other app is connected to this PM5.")
    finally:
        print("\nFinished.")


if __name__ == "__main__":
    if sys.version_info < (3, 10):
        raise SystemExit("Please use Python 3.10 or newer.")
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nStopped.")
