import sys, os
os.environ["PYTHONUNBUFFERED"] = "1"

import pyrealsense2 as rs
ctx = rs.context()
print("Context OK", flush=True)
devs = ctx.query_devices()
print(f"Devices: {len(devs)}", flush=True)
for d in devs:
    print(f"  {d.get_info(rs.camera_info.name)}", flush=True)

p = rs.pipeline()
cfg = rs.config()
# Use lower resolution and framerate for USB/IP stability
cfg.enable_stream(rs.stream.color, 640, 480, rs.format.rgb8, 30)
print("Starting pipeline...", flush=True)
profile = p.start(cfg)
print(f"Started {profile.get_stream().as_video_stream_profile().width()}x{profile.get_stream().as_video_stream_profile().height()}", flush=True)

f = p.wait_for_frames(10000)
print(f"Frame OK: {f.get_color_frame().get_width()}x{f.get_color_frame().get_height()}", flush=True)
p.stop()
print("All OK", flush=True)
