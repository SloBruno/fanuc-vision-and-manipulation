import pyrealsense2 as rs
ctx = rs.context()
devs = ctx.query_devices()
print("Devices:", len(devs))
for d in devs:
    print("  ", d.get_info(rs.camera_info.name))
p = rs.pipeline()
cfg = rs.config()
cfg.enable_stream(rs.stream.color, 848, 480, rs.format.rgb8, 60)
p.start(cfg)
f = p.wait_for_frames(5000)
print("Frame OK:", f.get_color_frame().get_width())
p.stop()
print("Camera OK")
