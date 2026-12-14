#!/usr/bin/env python3
"""Show the latest recognition frame without accessing the camera twice."""
import os
import time
from functools import lru_cache

import cv2
import numpy as np
import roslibpy
from PIL import Image, ImageDraw, ImageFont


def round_prompt(phase, elapsed, play_received, ready, requested):
    if phase == "AT_JOKENPO":
        return "Rodada concluída", "Aguarde a próxima rodada", "#166534"
    if phase == "MOVING_TO_JOKENPO_FULL_SPEED" or (phase == "AT_ZERO" and play_received):
        return "PÔ", "Mostre seu gesto agora!", "#166534"
    if phase == "AT_ZERO":
        count = "JO" if elapsed < 1 else "KEN"
        return count, "Jogue no PÔ", "#1e3a5f"
    if phase in ("IA_PREPARE", "MOVING_TO_JOKENPO_SLOW", "MOVING_TO_ZERO_HALF_SPEED") or requested:
        return "Prepare-se", "Jogue no PÔ", "#9a3412"
    if ready:
        return "JOKENPÔ", "Aperte espaço para jogar", "#172554"
    return "JOKENPÔ", "Aguarde o jogo ficar pronto", "#111827"


@lru_cache(maxsize=16)
def render_banner(width, title, subtitle, color):
    font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    canvas = Image.new("RGB", (width, 92), color)
    draw = ImageDraw.Draw(canvas)
    draw.text((width // 2, 8), title, anchor="mt", fill="white",
              font=ImageFont.truetype(font_path, 40))
    draw.text((width // 2, 59), subtitle, anchor="mt", fill="white",
              font=ImageFont.truetype(font_path, 20))
    return cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)

path = os.path.expanduser(os.environ.get("JOKENPO_VIEW_FRAME", "~/summit_ai/video/frames/frame.png"))
window = "Jokenpo - camera e reconhecimento"
ros = roslibpy.Ros(host=os.environ.get("ROSBRIDGE_HOST", "127.0.0.1"), port=int(os.environ.get("ROSBRIDGE_PORT", "9090")))
ros.run(timeout=10)
space = roslibpy.Topic(ros, "/jokenpo/space_pressed", "std_msgs/Empty")
space.advertise()
calibrate = roslibpy.Topic(ros, "/pick_place/hand/calibrate", "std_msgs/String")
calibrate.advertise()
unknown_state = "Aguardando estado do robo"
state = {"round": (unknown_state, 0), "play_at": 0,
         "stationary": (False, 0), "hand": "", "calibration": ""}

def on_state(message):
    state["round"] = message.get("data", ""), time.monotonic()


def on_play(_message):
    state["play_at"] = time.monotonic()


def on_robot_status(message):
    stationary = message.get("in_motion", {}).get("val") == 0
    state["stationary"] = stationary, time.monotonic()


def on_hand_state(message):
    state["hand"] = message.get("data", "")
    if state["hand"].startswith(("CALIBRATION_", "FAULT:", "REJECTED_", "DRY_RUN_CALIBRATION")):
        state["calibration"] = state["hand"]


status = roslibpy.Topic(ros, "/jokenpo/robot_state", "std_msgs/String")
status.subscribe(on_state)
play_cue = roslibpy.Topic(ros, "/jokenpo/play_now", "std_msgs/Empty")
play_cue.subscribe(on_play)
robot_status = roslibpy.Topic(ros, "/robot_status", "industrial_msgs/RobotStatus", throttle_rate=250)
robot_status.subscribe(on_robot_status)
hand_status = roslibpy.Topic(ros, "/pick_place/hand/state", "std_msgs/String")
hand_status.subscribe(on_hand_state)
cv2.namedWindow(window, cv2.WINDOW_NORMAL)
last_start = float("-inf")
confirm_until = 0
calibration_until = 0
calibration_notice = ""
while True:
    now = time.monotonic()
    stationary, status_time = state["stationary"]
    phase, phase_started = state["round"]
    between_rounds = phase in ("READY_JOKENPO", unknown_state)
    if calibration_until:
        result = state["calibration"]
        if result == "CALIBRATION_VERIFIED":
            calibration_notice = "Calibracao concluida. Seis canais verificados."
            calibration_until = 0
        elif result == "CALIBRATION_DONE":
            calibration_notice = "Calibracao de forca concluida"
            calibration_until = 0
        elif result.startswith(("FAULT:", "REJECTED_", "DRY_RUN_CALIBRATION")):
            calibration_notice = "Falha na calibracao. Verifique o controlador da mao."
            calibration_until = 0
        elif now >= calibration_until:
            calibration_notice = "Sem confirmacao da calibracao"
            calibration_until = 0
    stale = True
    frame = cv2.imread(path)
    if frame is not None:
        try:
            stale = time.time() - os.path.getmtime(path) > 3
        except OSError:
            stale = True
        if stale:
            cv2.putText(frame, "CAMERA PARADA - VERIFIQUE CONEXAO", (10, 65),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 255), 2)
        height, width = frame.shape[:2]
        cv2.rectangle(frame, (0, height - 90), (width, height), (20, 20, 20), -1)
        cv2.putText(frame, "C: calibrar  |  Q: fechar", (10, height - 64),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        if calibration_until or state["hand"] == "CALIBRATION_STARTED":
            detail = "Calibrando e testando. Deixe os dedos livres."
        elif now < confirm_until:
            detail = "Dedos sem carga e livres? ENTER confirma, ESC cancela."
        else:
            detail = calibration_notice
        cv2.putText(frame, detail, (10, height - 37),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.56, (0, 255, 255), 1)
        cv2.putText(frame, "Robo: " + phase, (10, height - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        sitting_out = calibration_until or state["hand"] == "CALIBRATION_STARTED" or now < confirm_until
        banner = round_prompt(
            phase, now - phase_started, state["play_at"] > phase_started,
            ready=between_rounds and not stale and ros.is_connected and not sitting_out,
            requested=between_rounds and now - last_start < 3,
        )
        cv2.imshow(window, cv2.vconcat([render_banner(width, *banner), frame]))
    key = cv2.waitKey(30) & 0xff
    calibrating = calibration_until or state["hand"] == "CALIBRATION_STARTED"
    if (key == 32 and not stale and ros.is_connected and not calibrating
            and now >= confirm_until and now - last_start > 3 and between_rounds):
        space.publish(roslibpy.Message({}))
        last_start = now
    elif key in (ord("c"), ord("C")) and not calibrating:
        confirm_until = now + 12
        calibration_notice = ""
    elif key in (10, 13) and now < confirm_until:
        confirm_until = 0
        if not (ros.is_connected and between_rounds and stationary and now - status_time < 2
                and now - last_start > 3 and state["hand"]):
            calibration_notice = "Aguarde o robo parado entre rodadas e a mao conectada."
        else:
            state["calibration"] = ""
            calibration_until = now + 22
            calibrate.publish(roslibpy.Message({"data": "CALIBRATE_AND_VERIFY_NO_LOAD"}))
    elif key == 27 and now < confirm_until:
        confirm_until = 0
        calibration_notice = "Calibracao cancelada"
        continue
    if key in (ord("q"), 27):
        break
    time.sleep(0.01)
cv2.destroyAllWindows()
status.unsubscribe()
play_cue.unsubscribe()
robot_status.unsubscribe()
hand_status.unsubscribe()
calibrate.unadvertise()
ros.terminate()
