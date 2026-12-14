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
import joblib
import select
import termios
import sys

model_path = str(Path(__file__).resolve().parent / "gesture_model.pkl")
clf = joblib.load(model_path)

mp_model_path = str(Path(__file__).resolve().parent / "models/hand_landmarker.task")
base_options = python.BaseOptions(model_asset_path=mp_model_path)
options = vision.HandLandmarkerOptions(
    base_options=base_options,
    running_mode=vision.RunningMode.IMAGE,
    num_hands=1,
    min_hand_detection_confidence=0.7,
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

print("Classificando gestos em tempo real (Q pra sair)", flush=True)

fd = sys.stdin.fileno()
old_attr = termios.tcgetattr(fd)
new_attr = termios.tcgetattr(fd)
new_attr[3] = new_attr[3] & ~(termios.ECHO | termios.ICANON)
new_attr[6][termios.VMIN] = 1
new_attr[6][termios.VTIME] = 0
termios.tcsetattr(fd, termios.TCSANOW, new_attr)

map_label_pt = {"pedra": "PEDRA", "papel": "PAPEL", "tesoura": "TESOURA"}

try:
    while True:
        frames = pipeline.wait_for_frames(timeout_ms=5000)
        if not frames: continue
        color_frame = frames.get_color_frame()
        if not color_frame: continue
        img_rgb = np.asanyarray(color_frame.get_data())

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
        result = detector.detect(mp_image)

        gesture = None
        if result.hand_landmarks:
            hand = result.hand_landmarks[0]
            from features import extract_features
            pts = extract_features(hand)
            gesture = clf.predict([pts])[0]
            probs = clf.predict_proba([pts])[0]
            confidence = max(probs)

            h, w = img_rgb.shape[:2]
            for lm in hand:
                x, y = int(lm.x * w), int(lm.y * h)
                cv2.circle(img_rgb, (x, y), 4, (0, 255, 0), -1)
            for conn in mp.tasks.vision.HandLandmarksConnections.HAND_CONNECTIONS:
                a = hand[conn.start]
                b = hand[conn.end]
                x1, y1 = int(a.x * w), int(a.y * h)
                x2, y2 = int(b.x * w), int(b.y * h)
                cv2.line(img_rgb, (x1, y1), (x2, y2), (0, 255, 255), 2)

            cv2.putText(img_rgb, f"{map_label_pt[gesture]} ({confidence*100:.0f}%)",
                        (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
        fdt, tmp = tempfile.mkstemp(dir=frames_dir, suffix=".png")
        os.close(fdt)
        cv2.imwrite(tmp, img_bgr)
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
        os.replace(tmp, path)

        if gesture:
            print(f"\r{map_label_pt[gesture]} ({confidence*100:.0f}%)   ", end="", flush=True)
        else:
            print("\r---   ", end="", flush=True)

        r, _, _ = select.select([sys.stdin], [], [], 0.01)
        if r:
            key = os.read(fd, 1).decode().lower()
            if key == "q":
                break
except KeyboardInterrupt:
    pass
finally:
    termios.tcsetattr(fd, termios.TCSANOW, old_attr)
    pipeline.stop()
    detector.close()
    print("\nParou", flush=True)
