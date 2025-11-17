# utils/emotion.py
# Very simple placeholder emotion estimator.

import cv2  # not strictly needed yet, but kept for future use

def estimate_emotion_from_face(face_bgr):
    """
    Placeholder function for emotion estimation.
    For now, always returns 'neutral' so the rest of the pipeline works.
    Later you can replace this with a real model (e.g., using `fer`).
    """
    if face_bgr is None:
        return None
    return "neutral"
