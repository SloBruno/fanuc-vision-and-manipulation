"""Minimal, safety-first Inspire 485 Modbus RTU controller.

This module never opens a serial port unless ``execute=True``.  It is kept
independent from DDS so it can live in the same ROS Noetic WSL as the FANUC
controller.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


ANGLE_SET_REGISTER = 1486
SPEED_SET_REGISTER = 1522
AXIS_COUNT = 6

# SDK axis order: little, ring, middle, index, thumb flexion, thumb rotation.
# 0 = closed and 1000 = open in the gestures shipped with the existing SDK.
# This is a conservative candidate and must be visually checked at low speed.
THUMBS_UP_CANDIDATE = (0, 0, 0, 0, 1000, 1000)


@dataclass(frozen=True)
class HandConfig:
    port: str = "/dev/ttyUSB0"
    baudrate: int = 115200
    device_id: int = 1
    timeout: float = 1.0

    def __post_init__(self) -> None:
        if not self.port:
            raise ValueError("serial port cannot be empty")
        if self.baudrate not in (19200, 57600, 115200, 921600):
            raise ValueError("unsupported Inspire baudrate")
        if not 0 <= self.device_id <= 247:
            raise ValueError("Modbus device ID must be between 0 and 247")
        if self.timeout <= 0:
            raise ValueError("timeout must be positive")


class Inspire485Hand:
    """Inspire hand controller with dry-run enabled by construction."""

    def __init__(self, config: HandConfig, *, execute: bool = False) -> None:
        self.config = config
        self.execute = execute
        self._client = None

    @staticmethod
    def _validate_six(values: Sequence[int], name: str) -> tuple[int, ...]:
        result = tuple(values)
        if len(result) != AXIS_COUNT:
            raise ValueError(f"{name} must contain exactly six values")
        if any(isinstance(value, bool) or not isinstance(value, int) for value in result):
            raise TypeError(f"{name} values must be integers")
        if any(not 0 <= value <= 1000 for value in result):
            raise ValueError(f"{name} values must be within 0..1000")
        return result

    def connect(self) -> None:
        if not self.execute:
            return
        try:
            from pymodbus.client import ModbusSerialClient
        except ImportError as exc:
            raise RuntimeError("Install pymodbus before using --execute") from exc

        # SDK in the existing Ubuntu 24.04 workspace uses the pymodbus 2.x API.
        try:
            client = ModbusSerialClient(
                method="rtu",
                port=self.config.port,
                baudrate=self.config.baudrate,
                timeout=self.config.timeout,
            )
        except TypeError:  # pymodbus 3.x no longer accepts method="rtu"
            client = ModbusSerialClient(
                port=self.config.port,
                baudrate=self.config.baudrate,
                timeout=self.config.timeout,
            )
        if not client.connect():
            raise ConnectionError(f"could not open Modbus RTU device {self.config.port}")
        self._client = client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self) -> "Inspire485Hand":
        self.connect()
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _write_six(self, address: int, values: Sequence[int]) -> None:
        if not self.execute:
            return
        if self._client is None:
            raise RuntimeError("serial connection is not open")
        payload = list(values)
        try:
            response = self._client.write_registers(address, payload, slave=self.config.device_id)
        except TypeError:  # pymodbus 2.x / vendor SDK positional unit argument
            response = self._client.write_registers(address, payload, self.config.device_id)
        if response.isError():
            raise IOError(f"Modbus write failed at register {address}: {response}")

    def thumbs_up(self, *, angles: Sequence[int] = THUMBS_UP_CANDIDATE,
                  speeds: Sequence[int] = (100, 100, 100, 100, 100, 100)) -> dict:
        """Plan or execute a low-speed thumbs-up candidate pose.

        Speed is written first, then angle.  No reset/calibration/configuration
        registers are touched.
        """
        checked_angles = self._validate_six(angles, "angles")
        checked_speeds = self._validate_six(speeds, "speeds")
        plan = {
            "execute": self.execute,
            "port": self.config.port,
            "baudrate": self.config.baudrate,
            "device_id": self.config.device_id,
            "writes": [
                {"register": SPEED_SET_REGISTER, "values": checked_speeds},
                {"register": ANGLE_SET_REGISTER, "values": checked_angles},
            ],
        }
        self._write_six(SPEED_SET_REGISTER, checked_speeds)
        self._write_six(ANGLE_SET_REGISTER, checked_angles)
        return plan
