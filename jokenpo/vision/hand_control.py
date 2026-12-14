import time

GESTURE_ANGLES = {
    "pedra":   [0, 0, 0, 0, 0, 1000],
    "papel":   [1000, 1000, 1000, 1000, 1000, 1000],
    "tesoura": [0, 0, 1000, 1000, 0, 0],
    "meio":    [500, 500, 500, 500, 500, 0],
}

COUNTER = {
    "pedra": "papel",
    "papel": "tesoura",
    "tesoura": "pedra",
}

_pub = None
_cmd = None
_initialized = False

def init_hand(interface="eth0"):
    global _pub, _cmd, _initialized
    try:
        from unitree_sdk2py.core.channel import ChannelPublisher, ChannelFactoryInitialize
        from inspire_sdkpy import inspire_dds, inspire_hand_defaut
        ChannelFactoryInitialize(0, interface)
        _pub = ChannelPublisher("rt/inspire_hand/ctrl/l", inspire_dds.inspire_hand_ctrl)
        _pub.Init()
        _cmd = inspire_hand_defaut.get_inspire_hand_ctrl()
        _initialized = True
        print("Hand DDS initialized", flush=True)
    except Exception as e:
        print(f"Hand init failed (simulation mode): {e}", flush=True)
        _initialized = False

def send_gesture(gesture):
    if not _initialized:
        return
    angles = GESTURE_ANGLES.get(gesture)
    if angles is None:
        return
    _cmd.angle_set = angles
    _cmd.mode = 0b1001
    _cmd.speed_set = [30000] * 6
    _pub.Write(_cmd)

def get_counter(gesture):
    return COUNTER.get(gesture)
