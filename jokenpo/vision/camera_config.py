import pyrealsense2 as rs

CAMERA_CONFIG = {
    "rgb": {
        "enable_auto_exposure": 1,
        "enable_auto_white_balance": 1,
        "gamma": 200,
        "contrast": 60,
        "brightness": 0,
        "saturation": 50,
        "sharpness": 50,
    },
    "depth": {
        "enable_auto_exposure": 1,
        "gain": 16,
    },
}

def apply_config(pipeline):
    sensor = pipeline.get_active_profile().get_device().query_sensors()
    for s in sensor:
        name = s.get_info(rs.camera_info.name)
        cfg = CAMERA_CONFIG.get("rgb" if "RGB" in name else "depth")
        if cfg is None:
            continue
        for opt_name, val in cfg.items():
            try:
                opt = rs.option.__members__[opt_name]
                if opt in s.get_supported_options():
                    s.set_option(opt, val)
            except Exception:
                pass
