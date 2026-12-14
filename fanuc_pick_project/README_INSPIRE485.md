# Inspire 485 USB integration

This module controls the USB/RS-485 Inspire hand directly with Modbus RTU and
can run in the same Ubuntu 20.04 WSL as the FANUC ROS stack. It is **dry-run by
default**: without `--execute`, it does not even open the serial port.

## Discovered hardware and protocol

- Windows sees an FTDI FT4232H-class quad serial interface (`VID_0403`,
  `PID_6011`) as COM5, COM6, COM7 and COM8.
- No `/dev/ttyUSB*` device is currently visible inside Ubuntu 20.04 or 24.04.
- The existing Inspire SDK uses Modbus RTU, 115200 baud by default.
- Its examples use device IDs 1 and 2 and `/dev/ttyUSB0` or `/dev/ttyUSB1`.
- Angle command starts at register 1486; speed starts at 1522; both contain six
  registers ordered little, ring, middle, index, thumb flexion, thumb rotation.

Do not guess which COM channel is wired to the hand. Attach the USB device to
the target WSL and identify the resulting `/dev/ttyUSB*` by stable USB metadata.

## Safe dry-run

From `fanuc_pick_project`:

```bash
python3 scripts/thumbs_up.py
python3 -m unittest discover -s tests
```

The proposed thumbs-up pose is `[0, 0, 0, 0, 1000, 1000]` at speed 100. It is
a candidate derived from SDK gesture conventions, not yet hardware-validated.
Before execution, use low robot speed, clear the cell, enable E-stop access,
confirm the correct hand ID/port, and be ready to remove power.

Real motion is deliberately double-armed and must only be run after validation:

```bash
python3 scripts/thumbs_up.py --port /dev/ttyUSB0 --device-id 1 \
  --execute --confirm MOVE_INSPIRE_485
```

The module does not write reset, calibration, flash-save, force, or network
configuration registers.
