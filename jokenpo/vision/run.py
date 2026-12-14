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
import time
import torch
import threading
import sys
import termios
import roslibpy
from features import extract_features
from model_def import GestureTransformer

MAX_SEQ_LEN = 8
USB_HAND_SPEED = 1000
from hand_control import GESTURE_ANGLES, init_hand, send_gesture as send_gesture_dds, get_counter
from camera_config import apply_config

ros_client = None
acao_pub = None
reset_hand = False
round_finished = False
listening = False
buffer = []
last_sent = None
stable_gesture = None
no_hand_frames = 0
last_counter = None
smoothed_probs = None
stable_count = 0
pub_cooldown = 0

try:
    ros_host = os.environ.get('ROSBRIDGE_HOST', '127.0.0.1')
    ros_port = int(os.environ.get('ROSBRIDGE_PORT', '9090'))
    ros_client = roslibpy.Ros(host=ros_host, port=ros_port)
    ros_client.run()
    acao_pub = roslibpy.Topic(ros_client, '/Acao_Mao', 'std_msgs/String')

    def on_play_now(msg):
        global listening, last_sent, stable_gesture, buffer, smoothed_probs, stable_count, no_hand_frames, pub_cooldown, last_counter
        listening = True
        last_sent = None
        stable_gesture = None
        buffer.clear()
        last_counter = None
        smoothed_probs = None
        stable_count = 0
        no_hand_frames = 0
        pub_cooldown = 0
        if acao_pub:
            acao_pub.publish(roslibpy.Message({'data': '---'}))

    def on_robot_state(msg):
        global reset_hand, listening, round_finished
        if msg['data'] == 'AT_JOKENPO':
            listening = False
            round_finished = True
        if msg['data'] == 'READY_JOKENPO' and round_finished:
            reset_hand = True
            round_finished = False

    trigger_sub = roslibpy.Topic(ros_client, '/jokenpo/play_now', 'std_msgs/Empty')
    trigger_sub.subscribe(on_play_now)
    state_sub = roslibpy.Topic(ros_client, '/jokenpo/robot_state', 'std_msgs/String')
    state_sub.subscribe(on_robot_state)
    print(f"ROS conectado em {ros_host}:{ros_port}", flush=True)
except Exception as e:
    print(f"ROS nao disponivel (modo sem ROS): {e}", flush=True)

model_path = str(Path(__file__).resolve().parent / "transformer_model.pt")
model = GestureTransformer()
model.load_state_dict(torch.load(model_path, map_location="cpu", weights_only=True))
model.eval()

mp_model_path = str(Path(__file__).resolve().parent / "models/hand_landmarker.task")
base_options = python.BaseOptions(model_asset_path=mp_model_path)
options = vision.HandLandmarkerOptions(
    base_options=base_options,
    running_mode=vision.RunningMode.IMAGE,
    num_hands=1,
    min_hand_detection_confidence=0.5,
    min_tracking_confidence=0.5,
)
detector = vision.HandLandmarker.create_from_options(options)

external_frame = os.environ.get("JOKENPO_CAMERA_FRAME")
last_frame_stamp = None
pipeline = None
if external_frame is None:
    pipeline = rs.pipeline()
    config = rs.config()
    config.enable_stream(rs.stream.color, 640, 480, rs.format.rgb8, 30)
    pipeline.start(config)
    apply_config(pipeline)

frames_dir = str(Path(__file__).resolve().parent / "frames")
os.makedirs(frames_dir, exist_ok=True)
path = os.path.join(frames_dir, "frame.png")

serial_hand = None
serial_rock = None
last_usb_gesture = None
use_serial_hand = os.environ.get("JOKENPO_HAND_MODE") == "usb"
if use_serial_hand:
    if ros_client is not None and ros_client.is_connected:
        serial_hand = roslibpy.Topic(
            ros_client, "/pick_place/hand/joint_command", "std_msgs/Float64MultiArray"
        )
        serial_hand.advertise()
        serial_rock = roslibpy.Topic(ros_client, "/jokenpo/hand/rock", "std_msgs/UInt16")
        serial_rock.advertise()
        print("Mão configurada para o controlador USB no ROS.", flush=True)
    else:
        print("Controlador USB indisponível sem conexão ao ROS.", flush=True)
else:
    init_hand()


def send_gesture(gesture):
    global last_usb_gesture
    if not use_serial_hand:
        send_gesture_dds(gesture)
        return
    angles = GESTURE_ANGLES.get(gesture)
    if angles is None or serial_hand is None or not ros_client.is_connected:
        return
    if gesture == "pedra":
        if last_usb_gesture != gesture:
            serial_rock.publish(roslibpy.Message({"data": USB_HAND_SPEED}))
            last_usb_gesture = gesture
        return
    serial_hand.publish(roslibpy.Message({
        "layout": {"dim": [], "data_offset": 0},
        "data": [*angles, USB_HAND_SPEED],
    }))
    last_usb_gesture = gesture

LABEL_PT = {0: "PEDRA", 1: "PAPEL", 2: "TESOURA"}
LABEL_EN = {0: "pedra", 1: "papel", 2: "tesoura"}
ALPHA = 0.3
STABLE_REQUIRED = 3
PUB_INTERVAL = 30

pressed_key = None
lock = threading.Lock()

fd = sys.stdin.fileno()
old_attr = None
if os.isatty(fd):
    old_attr = termios.tcgetattr(fd)
    new_attr = termios.tcgetattr(fd)
    new_attr[3] &= ~(termios.ECHO | termios.ICANON)
    new_attr[6][termios.VMIN] = 1
    new_attr[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, new_attr)

def listen_keys():
    global pressed_key
    while True:
        k = sys.stdin.read(1)
        with lock:
            pressed_key = k

if old_attr is not None:
    threading.Thread(target=listen_keys, daemon=True).start()

print("=== Jokenpo IA vs Robo ===", flush=True)
print("Camera observando... Q para sair", flush=True)

try:
    while True:
        with lock:
            key = pressed_key
            pressed_key = None
        if key and key.lower() == "q":
            break

        if external_frame:
            try:
                frame_info = os.stat(external_frame)
                if (frame_info.st_mtime_ns == last_frame_stamp or
                        time.time() - frame_info.st_mtime > 2):
                    time.sleep(0.04)
                    continue
                with open(external_frame, "rb") as source:
                    data = source.read()
            except OSError:
                time.sleep(0.04)
                continue
            last_frame_stamp = frame_info.st_mtime_ns
            frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                continue
            img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        else:
            frames = pipeline.wait_for_frames(timeout_ms=5000)
            if not frames:
                continue
            color_frame = frames.get_color_frame()
            if not color_frame:
                continue
            img_rgb = np.asanyarray(color_frame.get_data())

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
        result = detector.detect(mp_image)

        gesture = None
        prediction = "---"
        if result.hand_landmarks:
            hand = result.hand_landmarks[0]
            pts = extract_features(hand)
            buffer.append(pts)
            if len(buffer) > MAX_SEQ_LEN:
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

            if len(buffer) >= 2:
                recent = buffer[-5:]
                with torch.no_grad():
                    inp = torch.tensor([recent], dtype=torch.float32)
                    nf = inp.size(1)
                    mask = torch.zeros(1, nf, dtype=torch.bool)
                    logits = model(inp, mask)
                    probs = torch.softmax(logits, dim=1)[0].numpy()

                    if smoothed_probs is None:
                        smoothed_probs = probs.copy()
                    else:
                        smoothed_probs = ALPHA * probs + (1 - ALPHA) * smoothed_probs

                    pred = smoothed_probs.argmax().item()
                    conf = smoothed_probs[pred].item()
                    gesture = pred
                    prediction = f"{LABEL_PT[gesture]} ({conf*100:.0f}%)"

                    if conf >= 0.7:
                        if gesture == stable_gesture:
                            stable_count = 0
                        else:
                            stable_count += 1
                            if stable_count >= STABLE_REQUIRED:
                                stable_gesture = gesture
                                stable_count = 0
                    elif stable_gesture is not None and conf < 0.4:
                        stable_count = 0
                        stable_gesture = None

        else:
            buffer.clear()
            stable_gesture = None
            smoothed_probs = None
            stable_count = 0
            no_hand_frames += 1

        if listening:
            pub_cooldown += 1

            if stable_gesture is not None:
                no_hand_frames = 0
                gesture_name = LABEL_EN[stable_gesture]
                if gesture_name != last_sent or pub_cooldown >= PUB_INTERVAL:
                    pub_cooldown = 0
                    counter = get_counter(gesture_name)
                    last_counter = counter
                    print(f"Humano: {gesture_name.upper()} -> Robo: {counter.upper()}", flush=True)
                    if acao_pub:
                        acao_pub.publish(roslibpy.Message({'data': gesture_name}))
                    send_gesture(counter)
                    last_sent = gesture_name
            elif no_hand_frames == 3 and last_sent is not None:
                pub_cooldown = 0
                print(f"Sem mao -> ultimo contragolpe: {last_counter}", flush=True)
                if acao_pub:
                    acao_pub.publish(roslibpy.Message({'data': last_counter}))
                send_gesture(last_counter)
                last_sent = None

        if reset_hand:
            print("Voltando para posicao ociosa (meio)", flush=True)
            send_gesture("meio")
            last_sent = None
            reset_hand = False

        cv2.putText(img_rgb, prediction, (10, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
        fdt, tmp = tempfile.mkstemp(dir=frames_dir, suffix=".png")
        os.close(fdt)
        cv2.imwrite(tmp, img_bgr)
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
        os.replace(tmp, path)

        if gesture is not None:
            status = LABEL_PT[gesture]
        else:
            status = "---"
        indicator = "OUVINDO" if listening else "..."
        print(f"\r{status} buffer={len(buffer)} {indicator}", end="", flush=True)

except KeyboardInterrupt:
    pass
finally:
    if old_attr is not None:
        termios.tcsetattr(fd, termios.TCSANOW, old_attr)
    if pipeline is not None:
        pipeline.stop()
    detector.close()
    if serial_hand is not None:
        serial_hand.unadvertise()
        serial_rock.unadvertise()
    if ros_client:
        ros_client.terminate()
    print("\nParou", flush=True)
