from pathlib import Path
import pyrealsense2 as rs
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np
import cv2
import os
import stat
import tempfile

model_path = str(Path(__file__).resolve().parent / "models/hand_landmarker.task")

base_options = python.BaseOptions(model_asset_path=model_path)
options = vision.HandLandmarkerOptions(
    base_options=base_options,
    running_mode=vision.RunningMode.IMAGE,
    num_hands=1,
    min_hand_detection_confidence=0.5,
    min_tracking_confidence=0.5,
)

detector = vision.HandLandmarker.create_from_options(options)

pipeline = rs.pipeline()
config = rs.config()
config.enable_stream(rs.stream.color)
pipeline.start(config)

frames_dir = str(Path(__file__).resolve().parent / "frames")
os.makedirs(frames_dir, exist_ok=True)
path = os.path.join(frames_dir, "frame.png")
print("Stream OK - detectando mão", flush=True)

try:
    n = 0
    while True:
        frames = pipeline.wait_for_frames(timeout_ms=5000)
        if not frames: continue
        color_frame = frames.get_color_frame()
        if not color_frame: continue
        img_rgb = np.asanyarray(color_frame.get_data())

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
        result = detector.detect(mp_image)

        if result.hand_landmarks:
            for landmarks in result.hand_landmarks:
                h, w = img_rgb.shape[:2]
                for lm in landmarks:
                    x, y = int(lm.x * w), int(lm.y * h)
                    cv2.circle(img_rgb, (x, y), 4, (0, 255, 0), -1)
                connections = mp.tasks.vision.HandLandmarksConnections
                for conn in connections.HAND_CONNECTIONS:
                    a = landmarks[conn.start]
                    b = landmarks[conn.end]
                    x1, y1 = int(a.x * w), int(a.y * h)
                    x2, y2 = int(b.x * w), int(b.y * h)
                    cv2.line(img_rgb, (x1, y1), (x2, y2), (0, 255, 255), 2)

        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
        fd, tmp = tempfile.mkstemp(dir=frames_dir, suffix=".png")
        os.close(fd)
        cv2.imwrite(tmp, img_bgr)
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
        os.replace(tmp, path)
        n += 1
        if n % 30 == 0:
            print(f"{n} frames salvos {'(mão)' if result.hand_landmarks else ''}", flush=True)
except KeyboardInterrupt:
    print(f"\nTotal: {n} frames", flush=True)
finally:
    pipeline.stop()
    detector.close()
    print("Parou", flush=True)
