import sys, os
os.environ["PYTHONUNBUFFERED"] = "1"
sys.stdout = open(sys.stdout.fileno(), mode='w', buffering=1)

print("Starting...", flush=True)
import pyrealsense2 as rs
print("Imported rs", flush=True)

ctx = rs.context()
print("Context created", flush=True)
devs = ctx.query_devices()
print(f"Devices: {len(devs)}", flush=True)

for d in devs:
    print(f"  Name: {d.get_info(rs.camera_info.name)}", flush=True)
    print(f"  Serial: {d.get_info(rs.camera_info.serial_number)}", flush=True)
    try:
        print(f"  Firmware: {d.get_info(rs.camera_info.firmware_version)}", flush=True)
    except:
        pass

if len(devs) == 0:
    print("No devices found, trying pipeline directly...", flush=True)

print("Creating pipeline...", flush=True)
p = rs.pipeline()
cfg = rs.config()
cfg.enable_stream(rs.stream.color, 848, 480, rs.format.rgb8, 60)

print("Starting pipeline...", flush=True)
profile = p.start(cfg)
print(f"Started: {profile.get_stream().as_video_stream_profile().width()}x{profile.get_stream().as_video_stream_profile().height()}", flush=True)

print("Waiting for frames...", flush=True)
f = p.wait_for_frames(10000)
print(f"Frame OK: {f.get_color_frame().get_width()}x{f.get_color_frame().get_height()}", flush=True)

p.stop()
print("Camera OK!", flush=True)
