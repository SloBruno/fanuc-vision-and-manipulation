"""Feed the RealSense RGB stream from Windows to the WSL recognizer."""
import argparse
import os
import subprocess
import tempfile
import threading
import time

import cv2
import numpy as np

WIDTH, HEIGHT = 640, 480
DEVICE = "Intel(R) RealSense(TM) Depth Camera 435i RGB"


def stream(command, output):
    temporary = output + ".tmp.jpg"
    finished = threading.Event()
    last_frame = time.monotonic()
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        def watchdog():
            while not finished.wait(1):
                if time.monotonic() - last_frame > 8:
                    process.kill()
                    return

        monitor = threading.Thread(target=watchdog, daemon=True)
        monitor.start()
        first_frame = True
        try:
            while True:
                data = process.stdout.read(WIDTH * HEIGHT * 3)
                if len(data) != WIDTH * HEIGHT * 3:
                    return
                last_frame = time.monotonic()
                if first_frame:
                    print("RealSense RGB transmitindo em 640 x 480 a 15 FPS.", flush=True)
                    first_frame = False
                frame = np.frombuffer(data, dtype=np.uint8).reshape(HEIGHT, WIDTH, 3)
                if cv2.imwrite(temporary, frame):
                    try:
                        os.replace(temporary, output)
                    except PermissionError:
                        # The consumer may have the previous frame open.
                        pass
        finally:
            finished.set()
            monitor.join()
            if process.poll() is None:
                process.kill()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--output", default=os.path.join(tempfile.gettempdir(), "jokenpo-camera.jpg"))
    args = parser.parse_args()
    command = [
        args.ffmpeg, "-loglevel", "error", "-nostdin", "-f", "dshow",
        "-video_size", f"{WIDTH}x{HEIGHT}", "-framerate", "15",
        "-pixel_format", "yuyv422", "-i", f"video={DEVICE}",
        "-an", "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1",
    ]
    while True:
        stream(command, args.output)
        print("RealSense sem quadros. Tentando reconectar.", flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main()
