from pathlib import Path
import pyrealsense2 as rs
import cv2
import numpy as np
import os

p = rs.pipeline()
cfg = rs.config()
cfg.enable_stream(rs.stream.color, 848, 480, rs.format.rgb8, 60)
p.start(cfg)

from camera_config import apply_config
apply_config(p)

f = p.wait_for_frames(5000)
img = np.asanyarray(f.get_color_frame().get_data())
img_bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
out = str(Path(__file__).resolve().parent / "frames/test_frame.png")
Path(out).parent.mkdir(parents=True, exist_ok=True)
if not cv2.imwrite(out, img_bgr):
    raise OSError(f"Falha ao salvar o quadro em {out}")
sz = os.path.getsize(out)
print(f"Frame salvo: {sz} bytes")
p.stop()
print("OK")
