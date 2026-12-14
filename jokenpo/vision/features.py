import numpy as np

def extract_features(landmarks):
    pts = np.array([[lm.x, lm.y, lm.z] for lm in landmarks])
    wrist = pts[0]
    rel = pts - wrist
    hand_size = np.linalg.norm(pts[9] - wrist)
    if hand_size > 0:
        rel /= hand_size
    return rel.flatten().tolist()
