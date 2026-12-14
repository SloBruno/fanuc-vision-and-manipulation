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
import json
import threading
import sys
import termios
from features import extract_features

model_path = str(Path(__file__).resolve().parent / "models/hand_landmarker.task")
base_options = python.BaseOptions(model_asset_path=model_path)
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
config.enable_stream(rs.stream.color, 848, 480, rs.format.rgb8, 60)
pipeline.start(config)

SEQ_LEN = 30

dataset_path = str(Path(__file__).resolve().parent / "sequence_dataset.json")
data = {"sequences": []}
if os.path.exists(dataset_path):
    with open(dataset_path) as f:
        data = json.load(f)

frames_dir = str(Path(__file__).resolve().parent / "frames")
os.makedirs(frames_dir, exist_ok=True)
path = os.path.join(frames_dir, "frame.png")

labels_map = {"p": "pedra", "a": "papel", "t": "tesoura"}
pressed_key = None
lock = threading.Lock()

# Put terminal in raw mode for single-key input
fd = sys.stdin.fileno()
old_attr = termios.tcgetattr(fd)
new_attr = termios.tcgetattr(fd)
new_attr[3] = new_attr[3] & ~(termios.ECHO | termios.ICANON)
new_attr[6][termios.VMIN] = 1
new_attr[6][termios.VTIME] = 0
termios.tcsetattr(fd, termios.TCSANOW, new_attr)

def listen_keys():
    global pressed_key
    while True:
        k = sys.stdin.read(1)
        with lock:
            pressed_key = k

threading.Thread(target=listen_keys, daemon=True).start()

print("=== Coleta de Sequencias Temporais ===", flush=True)
print("1. Coloque a mao no gesto INICIAL (ex: tesoura)", flush=True)
print("2. Aperte P/A/T para o DESTINO no terminal", flush=True)
print("3. Durante 30 frames, transicione para o destino", flush=True)
print("Pressione no terminal:", flush=True)
print("  P -> PEDRA", flush=True)
print("  A -> PAPEL", flush=True)
print("  T -> TESOURA", flush=True)
print("  Q -> sair", flush=True)
print(f"Sequencias atuais: {len(data['sequences'])}", flush=True)

try:
    buffer = []
    recording = False
    record_label = None
    record_frames = []

    while True:
        frames = pipeline.wait_for_frames(timeout_ms=5000)
        if not frames: continue
        color_frame = frames.get_color_frame()
        if not color_frame: continue
        img_rgb = np.asanyarray(color_frame.get_data())

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
        result = detector.detect(mp_image)
        hand_detected = bool(result.hand_landmarks)

        if result.hand_landmarks:
            hand = result.hand_landmarks[0]
            pts = extract_features(hand)
            buffer.append(pts)
            if len(buffer) > SEQ_LEN:
                buffer.pop(0)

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

        if recording:
            if hand_detected and len(record_frames) < SEQ_LEN:
                hand = result.hand_landmarks[0]
                record_frames.append(extract_features(hand))
                remaining = SEQ_LEN - len(record_frames)
                print(f"\rGravando {record_label}... faltam {remaining}   ", end="", flush=True)
            if len(record_frames) >= SEQ_LEN:
                data["sequences"].append({"label": record_label, "frames": record_frames})
                with open(dataset_path, "w") as f:
                    json.dump(data, f, indent=2)
                print(f"\nSalvo! Total: {len(data['sequences'])} sequencias", flush=True)
                recording = False
                record_frames = []

        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
        status = "GRAVANDO" if recording else "PRONTO"
        cv2.putText(img_bgr, status, (img_bgr.shape[1] - 150, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255) if recording else (0, 255, 0), 2)
        fdt, tmp = tempfile.mkstemp(dir=frames_dir, suffix=".png")
        os.close(fdt)
        cv2.imwrite(tmp, img_bgr)
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
        os.replace(tmp, path)

        if not recording:
            with lock:
                key = pressed_key
                pressed_key = None
            if key:
                key = key.lower()
                if key == "q":
                    break
                elif key in labels_map:
                    if hand_detected:
                        record_label = labels_map[key]
                        recording = True
                        record_frames = list(buffer[-max(1, len(buffer)):])
                        print(f"\nIniciando captura de {record_label}...", flush=True)
                    else:
                        print("\nMao nao detectada!", flush=True)
except KeyboardInterrupt:
    pass
finally:
    termios.tcsetattr(fd, termios.TCSANOW, old_attr)
    pipeline.stop()
    detector.close()
    print(f"\nDataset salvo em {dataset_path} com {len(data['sequences'])} sequencias", flush=True)
