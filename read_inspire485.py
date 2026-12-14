#!/usr/bin/env python3
"""Read-only feedback probe for an Inspire RH56 hand."""
import argparse

import pymodbus

try:
    from pymodbus.client import ModbusSerialClient
except ImportError:
    from pymodbus.client.sync import ModbusSerialClient


parser = argparse.ArgumentParser()
parser.add_argument("--port", required=True)
parser.add_argument("--device-id", type=int, default=1)
parser.add_argument("--baudrate", type=int, default=115200)
args = parser.parse_args()

try:
    client = ModbusSerialClient(method="rtu", port=args.port,
                                baudrate=args.baudrate, timeout=1.0)
except TypeError:
    client = ModbusSerialClient(port=args.port, baudrate=args.baudrate, timeout=1.0)

if not client.connect():
    raise SystemExit("cannot open {}".format(args.port))

major = int(str(getattr(pymodbus, "__version__", "2")).split(".")[0])
kwargs = {"unit": args.device_id} if major < 3 else {"slave": args.device_id}
try:
    for label, address in (("target", 1486), ("actual", 1546),
                           ("force", 1582), ("current", 1594),
                           ("error", 1606), ("status", 1612),
                           ("temperature", 1618)):
        response = client.read_holding_registers(address, 6, **kwargs)
        if response is None or response.isError():
            print("{}=ERROR {!r}".format(label, response))
        else:
            print("{}={}".format(label, list(response.registers)))
finally:
    client.close()
