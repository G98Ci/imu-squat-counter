"""
BLE bridge between a SensorTile.box and LabVIEW.

LabVIEW calls these functions through a Python Node:
    start_ble()     -> start the BLE connection in a background thread
    is_ready()      -> True when the sensor is connected and streaming
    get_data()      -> list of new IMU samples since the last call
                       (each sample: [ax, ay, az, gx, gy, gz, mx, my, mz], raw values)
    get_env_data()  -> last environmental reading [pressure, humidity, temperature]
    stop_ble()      -> stop streaming and disconnect

Requires: Python 3.10 and the `bleak` package (pip install bleak).

Note: this file was reconstructed from the compiled bytecode (.pyc) of the
original script, so the original comments are not available.
"""

import asyncio
import struct
import threading

from bleak import BleakClient, BleakScanner

# ----------------------------- Configuration -----------------------------
DEVICE_NAME = "LAB8430"  # BLE name of the SensorTile.box to connect to (sensor 8)

# BlueST characteristics of the SensorTile.box
ENV_UUID_BASE = "0001-11E1-AC36-0002A5D5C51B"                # environmental data (suffix)
INERTIAL_UUID = "00E00000-0001-11E1-AC36-0002A5D5C51B"       # accelerometer + gyroscope + magnetometer

# ------------------------------ Shared state -----------------------------
last_env_data = [0, 0, 0]   # [pressure hPa, humidity %, temperature °C]
data_buffer = []            # IMU samples not yet read by LabVIEW
active_env_uuid = None
client = None
stop_event = threading.Event()
ble_thread = None
intentional_stop = False
system_ready = False
data_lock = threading.Lock()


def handle_disconnect(client):
    """Called by bleak when the device disconnects (nothing to do)."""
    return None


def env_handler(sender, data):
    """Decode an environmental notification (pressure, humidity, temperature)."""
    global last_env_data
    try:
        if not active_env_uuid:
            return None

        # The UUID prefix is a bit mask saying which quantities the packet contains
        mask = int(active_env_uuid[2:4], 16)
        has_press = bool(mask & 16)
        has_hum = bool(mask & 8)
        has_temp = bool(mask & 4) or bool(mask & 5)

        pos = 2  # skip the 2-byte timestamp
        press, hum, temp = (0, 0, 0)

        if has_press and len(data) >= pos + 4:
            press = int.from_bytes(data[pos:pos + 4], byteorder="little", signed=False) / 100
            pos += 4
        if has_hum and len(data) >= pos + 2:
            hum = int.from_bytes(data[pos:pos + 2], byteorder="little", signed=False) / 10
            pos += 2
        if has_temp and len(data) >= pos + 2:
            temp = int.from_bytes(data[pos:pos + 2], byteorder="little", signed=True) / 10

        last_env_data = [press, hum, temp]
    except:
        return None


def inertial_handler(sender, data):
    """Decode an inertial notification: 9 int16 values after a 2-byte timestamp."""
    try:
        if len(data) >= 20:
            ax, ay, az, gx, gy, gz, mx, my, mz = struct.unpack("<hhhhhhhhh", data[2:20])
            with data_lock:
                data_buffer.append([float(ax), float(ay), float(az),
                                    float(gx), float(gy), float(gz),
                                    float(mx), float(my), float(mz)])
    except:
        return None


async def run_ble():
    """Connect to the sensor, enable notifications and keep streaming until stop_ble()."""
    global system_ready, last_env_data, client, active_env_uuid

    system_ready = False
    last_env_data = [0, 0, 0]

    device = await BleakScanner.find_device_by_name(DEVICE_NAME, timeout=10)
    if not device:
        return None

    try:
        async with BleakClient(device, disconnected_callback=handle_disconnect) as c:
            client = c
            await asyncio.sleep(1)

            # Pick the environmental characteristic that carries the most quantities
            best_mask = -1
            active_env_uuid = None
            for service in client.services:
                for char in service.characteristics:
                    if ENV_UUID_BASE.upper() in char.uuid.upper():
                        current_mask = int(char.uuid[2:4], 16)
                        if bin(current_mask).count("1") > best_mask:
                            best_mask = bin(current_mask).count("1")
                            active_env_uuid = char.uuid.upper()

            # Environmental data: wait (max 10 s) for the first valid packet
            if active_env_uuid:
                try:
                    await client.start_notify(active_env_uuid, env_handler)
                    timeout_counter = 0
                    while sum(last_env_data) == 0 and timeout_counter < 100 and not stop_event.is_set():
                        await asyncio.sleep(0.1)
                        timeout_counter += 1
                except:
                    pass

            await asyncio.sleep(1)

            # Inertial data (accelerometer, gyroscope, magnetometer)
            try:
                await client.start_notify(INERTIAL_UUID, inertial_handler)
            except:
                pass
            await asyncio.sleep(0.5)

            system_ready = True
            while not stop_event.is_set():
                await asyncio.sleep(0.1)

            # Clean shutdown
            try:
                await client.stop_notify(INERTIAL_UUID)
            except:
                pass
            await asyncio.sleep(0.5)

            if active_env_uuid:
                try:
                    await client.stop_notify(active_env_uuid)
                except:
                    pass
            await asyncio.sleep(0.5)
    except:
        return None


def start_ble():
    """Start the BLE loop in a background thread (non-blocking for LabVIEW)."""
    stop_event.clear()
    threading.Thread(target=lambda: asyncio.run(run_ble()), daemon=True).start()
    return True


def is_ready():
    """True when the sensor is connected and streaming."""
    return system_ready


def get_data():
    """Return and clear all IMU samples received since the last call."""
    with data_lock:
        if not data_buffer:
            return []
        res = data_buffer[:]
        data_buffer.clear()
        return res


def get_env_data():
    """Return the last environmental reading [pressure, humidity, temperature]."""
    return last_env_data


def stop_ble():
    """Ask the BLE loop to stop and disconnect."""
    stop_event.set()
    return True
