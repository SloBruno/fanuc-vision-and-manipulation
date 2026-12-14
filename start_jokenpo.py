"""Start the Jokenpo stack from Windows and report which component is missing."""
import msvcrt
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
TEMP = Path(tempfile.gettempdir())
FRAME = TEMP / "jokenpo-camera.jpg"
ROBOT = "Ubuntu-20.04"
VISION = "Ubuntu-24.04"
ROS = "source /opt/ros/noetic/setup.bash && source /home/labsim/summit_ai/devel/setup.bash"
VISION_DIR = PROJECT / "jokenpo" / "vision"
PROCESSED_FRAME = VISION_DIR / "frames" / "frame.png"
PYTHON = "/home/labsim/inspire_hand_ws/venv/bin/python"


def run(*args, timeout=25):
    return subprocess.run(args, capture_output=True, text=True,
                          errors="replace", timeout=timeout)


def require(result, message):
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"{message}\n{detail}" if detail else message)
    return result.stdout.strip()


def wsl(distro, script):
    return run("wsl.exe", "-d", distro, "--", "bash", "-c", script)


def ros(script):
    return wsl(ROBOT, f"{ROS} && {script}")


def wait_for(check, seconds, message):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.5)
    raise RuntimeError(message)


def launch(distro, command, log, setup=""):
    script = f"{setup}setsid -f {command} </dev/null >{log} 2>&1"
    require(wsl(distro, script), f"Falha ao iniciar o processo. Log: {log}")


def ros_nodes():
    result = ros("timeout 3 rosnode list")
    return set(result.stdout.splitlines()) if result.returncode == 0 else set()


def ensure_node(node, command, log, seconds=18):
    if node not in ros_nodes():
        launch(ROBOT, command, log, setup=f"{ROS} && ")
        wait_for(lambda: node in ros_nodes(), seconds,
                 f"{node} nao iniciou. Log no {ROBOT}: {log}")


def usb_devices():
    output = require(run("usbipd", "list"), "Nao consegui consultar os dispositivos USB.")
    pattern = r"^\s*(\d+-[\d.]+)\s+([\da-f]{4}:[\da-f]{4})\s+.*?\s+(Not shared|Shared|Attached)\s*$"
    return re.findall(pattern, output, re.MULTILINE | re.IGNORECASE)


def select_usb(devices, vid_pid, name):
    matches = [(bus, state) for bus, usb_id, state in devices if usb_id.lower() == vid_pid]
    if len(matches) != 1:
        raise RuntimeError(f"{name}: encontrei {len(matches)} dispositivos com ID {vid_pid}.")
    return matches[0]


def connect_devices():
    devices = usb_devices()
    camera, camera_state = select_usb(devices, "8086:0b3a", "RealSense D435i")
    hand, hand_state = select_usb(devices, "0403:6011", "Conversor da mao")
    if camera_state == "Attached":
        require(run("usbipd", "detach", "--busid", camera),
                "Nao consegui devolver a RealSense ao Windows.")
    if hand_state == "Not shared":
        require(run("usbipd", "bind", "--busid", hand),
                f"Compartilhe o conversor uma vez no PowerShell admin: usbipd bind --busid {hand}")
    if hand_state != "Attached":
        require(run("usbipd", "attach", "--wsl", "--busid", hand),
                "Nao consegui conectar o conversor da mao ao WSL.")


def ensure_hand_monitor():
    processes = run("powershell.exe", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process -Filter \"Name = 'usbipd.exe'\" | "
                    "Select-Object -ExpandProperty CommandLine")
    commands = require(processes, "Nao consegui verificar o monitor USB da mao.")
    if any("--hardware-id 0403:6011" in line and "--auto-attach" in line
           for line in commands.splitlines()):
        return
    with (TEMP / "jokenpo-hand-reconnect.log").open("ab") as log:
        subprocess.Popen(
            ["usbipd", "attach", "--wsl", ROBOT, "--hardware-id", "0403:6011", "--auto-attach"],
            stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )


def frame_stamp(path):
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return 0


def wait_for_frames(path, message):
    first = frame_stamp(path)
    wait_for(lambda: frame_stamp(path) > first, 20, message)


def ensure_capture():
    capture = PROJECT / "capture_realsense_windows.py"
    probe = run("powershell.exe", "-NoProfile", "-Command",
                "Get-CimInstance Win32_Process -Filter \"Name = 'python.exe'\" | "
                "Select-Object -ExpandProperty CommandLine")
    command_lines = require(probe, "Nao consegui verificar a captura no Windows.")
    if str(capture).casefold() not in command_lines.casefold():
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            packages = Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Packages"
            ffmpeg = next(packages.glob("Gyan.FFmpeg.Essentials*/*/bin/ffmpeg.exe"), None)
        if ffmpeg is None:
            raise RuntimeError("FFmpeg nao encontrado. Instale Gyan.FFmpeg.Essentials.")
        with (TEMP / "jokenpo-realsense.log").open("ab") as log:
            subprocess.Popen(
                [sys.executable, str(capture), "--ffmpeg", str(ffmpeg), "--output", str(FRAME)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
    wait_for_frames(FRAME, f"RealSense sem quadros. Log: {TEMP / 'jokenpo-realsense.log'}")


def linux_path(path):
    return require(run("wsl.exe", "-d", VISION, "--", "wslpath", "-u", path.as_posix()),
                   f"Nao consegui acessar {path} no WSL.")


def ensure_vision():
    frame = shlex.quote(linux_path(FRAME))
    recognition = shlex.quote(linux_path(VISION_DIR / "run.py"))
    if wsl(VISION, "pgrep -f '[j]okenpo/vision/run.py'").returncode != 0:
        launch(VISION, f"env JOKENPO_HAND_MODE=usb JOKENPO_CAMERA_FRAME={frame} {PYTHON} -u {recognition}",
               "/tmp/jokenpo-usb-vision.log")
    wait_for_frames(PROCESSED_FRAME,
                    "Reconhecimento sem quadros. Log no Ubuntu 24.04: /tmp/jokenpo-usb-vision.log")
    viewer = shlex.quote(linux_path(PROJECT / "live_camera_view.py"))
    if wsl(VISION, "pgrep -f '[l]ive_camera_view.py'").returncode != 0:
        processed_frame = shlex.quote(linux_path(PROCESSED_FRAME))
        launch(VISION, f"env JOKENPO_VIEW_FRAME={processed_frame} {PYTHON} -u {viewer}",
               "/tmp/live_camera_view.log")
        wait_for(lambda: wsl(VISION, "pgrep -f '[l]ive_camera_view.py'").returncode == 0,
                 8, "Janela nao abriu. Log no Ubuntu 24.04: /tmp/live_camera_view.log")


def start():
    print("Conferindo WSL, USB e RealSense...", flush=True)
    require(wsl(VISION, "test -x " + PYTHON), f"Ambiente Python ausente no {VISION}.")
    require(wsl(ROBOT, "test -r /home/labsim/summit_ai/devel/setup.bash"),
            f"Workspace ROS ausente no {ROBOT}.")
    connect_devices()
    ensure_hand_monitor()
    ensure_capture()

    print("Conferindo ROS, FANUC e controlador da mao...", flush=True)
    ensure_node("/rosout", "roscore", "/tmp/jokenpo_roscore.log")
    ensure_node("/rosbridge_websocket",
                "roslaunch rosbridge_server rosbridge_websocket.launch address:=127.0.0.1",
                "/tmp/jokenpo_rosbridge.log")
    if "/move_group" in ros_nodes() and "/motion_streaming_interface" not in ros_nodes():
        raise RuntimeError("O MoveIt esta aberto sem o driver do FANUC. Feche essa sessao antes de iniciar o jogo.")
    ensure_node("/motion_streaming_interface",
                "env LIBGL_ALWAYS_SOFTWARE=1 roslaunch fanuc_lrmate200id7l_moveit_config "
                "moveit_planning_execution.launch robot_ip:=10.0.0.40 sim:=false",
                "/tmp/jokenpo_moveit.log")
    require(ros("timeout 7 rostopic echo -n 1 /robot_status"),
            "FANUC sem retorno no ROS. Confira cabo, IP 10.0.0.40 e o TP.")
    ensure_node("/inspire485_hand",
                "rosrun fanuc_pick_place inspire485_hand_node.py _dry_run:=false _enable_hand:=true "
                "_confirmation_token:=MOVE_INSPIRE_485 _port:=auto _device_id:=1 _baudrate:=115200 "
                "'_thumbs_up_angles:=[0,0,0,0,1000,1000]' '_thumbs_up_speeds:=[100,100,100,100,100,100]'",
                "/tmp/jokenpo-hand-usb.log")
    require(ros("timeout 5 rostopic echo -n 1 /pick_place/hand/state"),
            "Controlador da mao sem estado. Log no Ubuntu 20.04: /tmp/jokenpo-hand-usb.log")
    scripts = "/home/labsim/summit_ai/src/fanuc/scripts"
    ensure_node("/jokenpo_ui", f"python3 {scripts}/jokenpo_ui.py", "/tmp/jokenpo_ui.log")
    ensure_node("/jokenpo", f"python3 {scripts}/jokenpo.py", "/tmp/jokenpo_robot.log")
    ensure_vision()
    print("Jokenpo pronto. Use Espaco na janela da camera.", flush=True)


if __name__ == "__main__":
    try:
        with (TEMP / "jokenpo-start.lock").open("a+b") as lock:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError("O iniciador do Jokenpo ja esta em execucao.") from exc
            start()
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"Jokenpo: {exc}", file=sys.stderr)
        sys.exit(1)
