#!/usr/bin/env python3
"""Plan a thumbs-up command; hardware writes require explicit arming."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from inspire485 import HandConfig, Inspire485Hand


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default="/dev/ttyUSB0")
    parser.add_argument("--baudrate", type=int, default=115200)
    parser.add_argument("--device-id", type=int, default=1)
    parser.add_argument("--angles", type=int, nargs=6, default=(0, 0, 0, 0, 1000, 1000))
    parser.add_argument("--speeds", type=int, nargs=6, default=(100, 100, 100, 100, 100, 100))
    parser.add_argument("--execute", action="store_true", help="enable real Modbus writes")
    parser.add_argument("--confirm", default="", help="must be exactly MOVE_INSPIRE_485")
    args = parser.parse_args()

    if args.execute and args.confirm != "MOVE_INSPIRE_485":
        parser.error("--execute also requires --confirm MOVE_INSPIRE_485")

    config = HandConfig(args.port, args.baudrate, args.device_id)
    with Inspire485Hand(config, execute=args.execute) as hand:
        plan = hand.thumbs_up(angles=args.angles, speeds=args.speeds)
    print(json.dumps(plan, indent=2))
    if not args.execute:
        print("DRY-RUN: serial port was not opened and no register was written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
