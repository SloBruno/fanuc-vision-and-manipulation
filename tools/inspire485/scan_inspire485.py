#!/usr/bin/env python3
"""Read-only Modbus RTU discovery for an Inspire hand."""
import argparse
import glob
import struct
import time
import serial


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def request(device_id, address=1000, count=1):
    body = struct.pack(">BBHH", device_id, 3, address, count)
    return body + struct.pack("<H", crc16(body))


def valid_response(data, device_id):
    if len(data) != 7 or data[0] != device_id or data[1:3] != b"\x03\x02":
        return None
    if crc16(data[:-2]) != struct.unpack("<H", data[-2:])[0]:
        return None
    return struct.unpack(">H", data[3:5])[0]


parser = argparse.ArgumentParser(description="Read-only Inspire Modbus discovery")
parser.add_argument("ports", nargs="*", help="Serial ports to scan (default: /dev/ttyUSB*)")
args = parser.parse_args()
ports = args.ports or sorted(glob.glob("/dev/ttyUSB*"))
bauds = (115200, 57600, 19200, 921600)
print("Read-only scan: register 1000, IDs 1..5")
for port in ports:
    for baud in bauds:
        try:
            with serial.Serial(port, baudrate=baud, timeout=0.12) as link:
                for device_id in range(1, 6):
                    link.reset_input_buffer()
                    link.write(request(device_id))
                    link.flush()
                    value = valid_response(link.read(7), device_id)
                    if value is not None:
                        print("FOUND port={} baud={} queried_id={} hand_id={}".format(
                            port, baud, device_id, value))
                    time.sleep(0.03)
        except serial.SerialException as exc:
            print("PORT_ERROR {}: {}".format(port, exc))
