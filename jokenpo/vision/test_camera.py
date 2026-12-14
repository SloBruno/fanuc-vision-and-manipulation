import pyrealsense2 as rs
import cv2
import numpy as np
from camera_config import CAMERA_CONFIG, apply_config

pipeline = rs.pipeline()
config = rs.config()
config.enable_stream(rs.stream.color, 848, 480, rs.format.bgr8, 30)
pipeline.start(config)
apply_config(pipeline)

sensor = pipeline.get_active_profile().get_device().query_sensors()
rgb_sensor = [s for s in sensor if "RGB" in s.get_info(rs.camera_info.name)][0]

print("Teclas: 1=contrast+, 2=contrast-, 3=exposure+, 4=exposure-")
print("        5=brightness+, 6=brightness-, 7=gamma+, 8=gamma-")
print("        r=reset default, ESC= sair")

def set_opt(name, val):
    try:
        opt = rs.option.__members__[name]
        rgb_sensor.set_option(opt, max(rgb_sensor.get_option_range(opt).min, min(val, rgb_sensor.get_option_range(opt).max)))
        print(f"  {name} = {rgb_sensor.get_option(opt)}")
    except Exception as e:
        print(f"  erro: {e}")

try:
    while True:
        frames = pipeline.wait_for_frames(timeout_ms=5000)
        color = frames.get_color_frame()
        if not color:
            continue
        img = np.asanyarray(color.get_data())
        cv2.putText(img, f"Contrast:{CAMERA_CONFIG['rgb']['contrast']} Exp:{CAMERA_CONFIG['rgb']['exposure']} Bright:{CAMERA_CONFIG['rgb']['brightness']} Gamma:{CAMERA_CONFIG['rgb']['gamma']}", (10,30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,255,0), 2)
        cv2.imshow("Camera", img)
        k = cv2.waitKey(1) & 0xFF
        if k == 27:
            break
        elif k == ord('1'):
            CAMERA_CONFIG['rgb']['contrast'] = min(100, CAMERA_CONFIG['rgb']['contrast'] + 5)
            set_opt('contrast', CAMERA_CONFIG['rgb']['contrast'])
        elif k == ord('2'):
            CAMERA_CONFIG['rgb']['contrast'] = max(0, CAMERA_CONFIG['rgb']['contrast'] - 5)
            set_opt('contrast', CAMERA_CONFIG['rgb']['contrast'])
        elif k == ord('3'):
            CAMERA_CONFIG['rgb']['exposure'] = min(10000, CAMERA_CONFIG['rgb']['exposure'] + 50)
            set_opt('exposure', CAMERA_CONFIG['rgb']['exposure'])
        elif k == ord('4'):
            CAMERA_CONFIG['rgb']['exposure'] = max(1, CAMERA_CONFIG['rgb']['exposure'] - 50)
            set_opt('exposure', CAMERA_CONFIG['rgb']['exposure'])
        elif k == ord('5'):
            CAMERA_CONFIG['rgb']['brightness'] = min(64, CAMERA_CONFIG['rgb']['brightness'] + 4)
            set_opt('brightness', CAMERA_CONFIG['rgb']['brightness'])
        elif k == ord('6'):
            CAMERA_CONFIG['rgb']['brightness'] = max(-64, CAMERA_CONFIG['rgb']['brightness'] - 4)
            set_opt('brightness', CAMERA_CONFIG['rgb']['brightness'])
        elif k == ord('7'):
            CAMERA_CONFIG['rgb']['gamma'] = min(500, CAMERA_CONFIG['rgb']['gamma'] + 20)
            set_opt('gamma', CAMERA_CONFIG['rgb']['gamma'])
        elif k == ord('8'):
            CAMERA_CONFIG['rgb']['gamma'] = max(100, CAMERA_CONFIG['rgb']['gamma'] - 20)
            set_opt('gamma', CAMERA_CONFIG['rgb']['gamma'])
        elif k == ord('r'):
            for opt_name, val in CAMERA_CONFIG['rgb'].items():
                set_opt(opt_name, val)
finally:
    pipeline.stop()
    cv2.destroyAllWindows()
