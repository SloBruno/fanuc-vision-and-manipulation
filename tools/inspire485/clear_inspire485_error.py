#!/usr/bin/env python3
"""Clear clearable Inspire RH56 actuator errors without commanding motion."""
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
    client = ModbusSerialClient(port=args.port, baudrate=args.baudrate,
                                timeout=1.0)

if not client.connect():
    raise SystemExit("cannot open {}".format(args.port))

major = int(str(getattr(pymodbus, "__version__", "2")).split(".")[0])
kwargs = {"unit": args.device_id} if major < 3 else {"slave": args.device_id}
try:
    response = client.write_register(1004, 1, **kwargs)
    if response is None or response.isError():
        raise SystemExit("CLEAR_ERROR failed: {!r}".format(response))
    print("CLEAR_ERROR accepted on {} (device ID {})".format(
        args.port, args.device_id))
finally:
    client.close()
