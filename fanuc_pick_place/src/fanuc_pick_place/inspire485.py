"""Safety-first Inspire hand Modbus RTU driver."""
from dataclasses import dataclass
import glob
import struct
import threading
import time

ANGLE_SET_REGISTER = 1486
SPEED_SET_REGISTER = 1522
FORCE_CALIBRATION_REGISTER = 1009
CLEAR_ERROR_REGISTER = 1004
ANGLE_ACT_REGISTER = 1546
ERROR_REGISTER = 1606
STATUS_REGISTER = 1612
THUMBS_UP_CANDIDATE = (0, 0, 0, 0, 1000, 1000)


def _crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def discover_inspire_port(preferred, device_id, baudrate, timeout=0.18):
    """Find the FTDI channel that answers a read of HAND_ID (register 1000)."""
    import serial
    candidates = []
    if preferred and preferred.lower() != "auto":
        candidates.append(preferred)
    candidates.extend(port for port in sorted(glob.glob("/dev/ttyUSB*"))
                      if port not in candidates)
    body = struct.pack(">BBHH", device_id, 3, 1000, 1)
    request = body + struct.pack("<H", _crc16(body))
    for port in candidates:
        try:
            with serial.Serial(port, baudrate=baudrate, timeout=timeout) as link:
                link.reset_input_buffer()
                link.write(request); link.flush()
                response = link.read(7)
            valid = (len(response) == 7 and response[0] == device_id and
                     response[1:3] == b"\x03\x02" and
                     _crc16(response[:-2]) == struct.unpack("<H", response[-2:])[0])
            if valid and struct.unpack(">H", response[3:5])[0] == device_id:
                return port
        except (OSError, serial.SerialException):
            continue
    raise IOError("Inspire hand not found on /dev/ttyUSB* (ID {}, {} baud)".format(
        device_id, baudrate))


@dataclass(frozen=True)
class HandConfig:
    port: str = "/dev/ttyUSB2"
    baudrate: int = 115200
    device_id: int = 1
    timeout: float = 1.0

    def __post_init__(self):
        if not self.port:
            raise ValueError("serial port cannot be empty")
        if self.baudrate not in (19200, 57600, 115200, 921600):
            raise ValueError("unsupported Inspire baudrate")
        if not 0 <= self.device_id <= 247:
            raise ValueError("Modbus device ID must be within 0..247")


class Inspire485Hand:
    def __init__(self, config, execute=False):
        self.config = config
        self.execute = execute
        self.client = None
        # rospy may execute subscriber callbacks on different threads. Keep a
        # complete speed+angle command atomic on the half-duplex RS485 bus.
        self._command_lock = threading.Lock()
        self._last_transaction = 0.0
        self._minimum_interval = 0.04

    @staticmethod
    def validate(values, name):
        values = tuple(values)
        if len(values) != 6 or any(isinstance(v, bool) or not isinstance(v, int) for v in values):
            raise ValueError("{} must contain six integers".format(name))
        if any(v < 0 or v > 1000 for v in values):
            raise ValueError("{} must be within 0..1000".format(name))
        return values

    def connect(self):
        if not self.execute:
            return
        try:
            from pymodbus.client import ModbusSerialClient
        except ImportError:
            try:
                from pymodbus.client.sync import ModbusSerialClient
            except ImportError as exc:
                raise RuntimeError("pymodbus is required for live hand control") from exc
        try:
            self.client = ModbusSerialClient(method="rtu", port=self.config.port,
                                             baudrate=self.config.baudrate,
                                             timeout=self.config.timeout)
        except TypeError:
            self.client = ModbusSerialClient(port=self.config.port,
                                             baudrate=self.config.baudrate,
                                             timeout=self.config.timeout)
        if not self.client.connect():
            raise IOError("cannot open {}".format(self.config.port))
        serial_socket = getattr(self.client, "socket", None)
        if serial_socket is not None:
            if hasattr(serial_socket, "reset_input_buffer"):
                serial_socket.reset_input_buffer()
            if hasattr(serial_socket, "reset_output_buffer"):
                serial_socket.reset_output_buffer()

    def close(self):
        if self.client is not None:
            self.client.close()
            self.client = None

    def _write_six_once(self, address, values):
        if self.client is None:
            self.connect()
        delay = self._minimum_interval - (time.monotonic() - self._last_transaction)
        if delay > 0:
            time.sleep(delay)
        # pymodbus 2.x calls the Modbus address ``unit``; 3.x calls it
        # ``slave``. 2.x accepts unknown kwargs, so a TypeError fallback is
        # insufficient and can silently send to unit 0.
        import pymodbus
        major = int(str(getattr(pymodbus, "__version__", "2")).split(".")[0])
        if major < 3:
            response = self.client.write_registers(
                address, list(values), unit=self.config.device_id)
        else:
            response = self.client.write_registers(
                address, list(values), slave=self.config.device_id)
        self._last_transaction = time.monotonic()
        if response is None or response.isError():
            raise IOError("Modbus write failed at register {}: {!r}".format(address, response))

    def _write_one_once(self, address, value):
        if self.client is None:
            self.connect()
        import pymodbus
        major = int(str(getattr(pymodbus, "__version__", "2")).split(".")[0])
        if major < 3:
            response = self.client.write_register(
                address, int(value), unit=self.config.device_id)
        else:
            response = self.client.write_register(
                address, int(value), slave=self.config.device_id)
        self._last_transaction = time.monotonic()
        if response is None or response.isError():
            raise IOError("Modbus write failed at register {}: {!r}".format(address, response))

    def _recover_connection(self, delay):
        """Release a stale usbip descriptor and rediscover the live adapter."""
        self.close()
        time.sleep(delay)
        discovered = discover_inspire_port(
            self.config.port, self.config.device_id, self.config.baudrate)
        if discovered != self.config.port:
            self.config = HandConfig(
                discovered, self.config.baudrate,
                self.config.device_id, self.config.timeout)
        self.connect()
        time.sleep(0.10)

    def _write_with_reconnect(self, operation):
        """Retry the same atomic command after USB/RS485 rediscovery."""
        last_error = None
        for attempt in range(4):
            try:
                operation()
                return
            except Exception as exc:
                last_error = exc
                self.close()
                if attempt == 3:
                    break
                try:
                    self._recover_connection(0.25 * (attempt + 1))
                except Exception as reconnect_error:
                    last_error = reconnect_error
        raise IOError("Inspire reconnect failed after 4 attempts: {}".format(
            last_error))

    def _write_six_with_reconnect(self, address, values):
        self._write_with_reconnect(lambda: self._write_six_once(address, values))

    def _write_one_with_reconnect(self, address, value):
        self._write_with_reconnect(lambda: self._write_one_once(address, value))

    def write_six(self, address, values):
        if not self.execute:
            return
        with self._command_lock:
            try:
                self._write_six_with_reconnect(address, values)
            finally:
                # Long-lived serial descriptors over usbip can retain stale
                # URBs after a timeout. Release the FTDI channel between ROS
                # commands so the next transaction starts with a clean port.
                self.close()

    def thumbs_up(self, angles=THUMBS_UP_CANDIDATE, speeds=(100,) * 6):
        angles = self.validate(angles, "angles")
        speeds = self.validate(speeds, "speeds")
        if self.execute:
            with self._command_lock:
                try:
                    self._write_six_with_reconnect(SPEED_SET_REGISTER, speeds)
                    self._write_six_with_reconnect(ANGLE_SET_REGISTER, angles)
                finally:
                    self.close()
        return {"angles": angles, "speeds": speeds, "execute": self.execute}

    def _read_registers(self, address):
        import pymodbus

        major = int(str(getattr(pymodbus, "__version__", "2")).split(".")[0])
        unit = {"unit" if major < 3 else "slave": self.config.device_id}
        response = self.client.read_holding_registers(address, 6, **unit)
        if response is None or response.isError() or len(response.registers) != 6:
            raise IOError("Falha de leitura da mao no registrador {}".format(address))
        return list(response.registers)

    def _wait_for_angles(self, target, tolerance=45, timeout=1.6):
        deadline = time.monotonic() + timeout
        actual = []
        while time.monotonic() < deadline:
            time.sleep(0.08)
            actual = self._read_registers(ANGLE_ACT_REGISTER)
            if all(
                abs(measured - wanted) <= tolerance
                for measured, wanted in zip(actual, target)
            ):
                return
        raise IOError("Mao fora da posicao: alvo {}, leitura {}".format(
            target, actual))

    def rock_pose(self, speed):
        """Open the thumb before closing the four fingers for rock."""
        speeds = self.validate((speed,) * 6, "speed")
        open_hand = (1000,) * 6
        rock = (0, 0, 0, 0, 1000, 1000)
        if not self.execute:
            return False
        with self._command_lock:
            try:
                self._write_six_with_reconnect(SPEED_SET_REGISTER, speeds)
                self._write_six_with_reconnect(ANGLE_SET_REGISTER, open_hand)
                self._wait_for_angles(open_hand)
                self._write_six_once(ANGLE_SET_REGISTER, rock)
                self._wait_for_angles(rock)
            finally:
                self.close()
        return True

    def calibrate_force_sensors(self, verify=False):
        """Calibrate without load and optionally verify all six axes."""
        if not self.execute:
            return {"execute": False}
        with self._command_lock:
            try:
                self._write_one_once(FORCE_CALIBRATION_REGISTER, 1)
                self.close()
                time.sleep(7.0)
                if verify:
                    self.connect()
                    self._wait_for_angles((1000,) * 6, timeout=5.0)
                    rest = (500, 500, 500, 500, 500, 0)
                    self._write_six_once(SPEED_SET_REGISTER, (250,) * 6)
                    self._write_six_once(ANGLE_SET_REGISTER, rest)
                    self._wait_for_angles(rest, tolerance=25, timeout=5.0)
                    # The positional tolerance may be reached just before the
                    # actuators report that they have stopped.
                    time.sleep(0.25)
                    errors = self._read_registers(ERROR_REGISTER)
                    states = self._read_registers(STATUS_REGISTER)
                    if any(errors) or any(state != 2 for state in states):
                        raise IOError("Calibracao: erros {}, estados {}".format(errors, states))
            finally:
                self.close()
        return {"execute": True}

    def clear_errors(self):
        """Clear clearable actuator faults; this command causes no motion."""
        if not self.execute:
            return {"execute": False}
        with self._command_lock:
            try:
                self._write_one_with_reconnect(CLEAR_ERROR_REGISTER, 1)
            finally:
                self.close()
        return {"execute": True, "port": self.config.port}
