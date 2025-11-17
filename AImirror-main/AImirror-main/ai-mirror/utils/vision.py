# utils/vision.py
import cv2
from typing import List, Tuple

# Use built-in frontal face cascade
_CASCADE_PATH = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
_CASCADE = cv2.CascadeClassifier(_CASCADE_PATH)


def detect_faces_fast(frame_bgr, detect_scale: float = 0.8) -> List[Tuple[int, int, int, int]]:
    """
    Return a list of (x, y, w, h) for faces in a BGR frame.

    detect_scale < 1.0 -> run detection on a smaller image for speed and
    scale boxes back up. Smaller minSize so it can see faces that are
    a bit further away.
    """
    if frame_bgr is None:
        return []

    try:
        h, w = frame_bgr.shape[:2]

        # Optionally shrink for speed
        if detect_scale != 1.0:
            frame_small = cv2.resize(
                frame_bgr,
                (int(w * detect_scale), int(h * detect_scale)),
                interpolation=cv2.INTER_LINEAR,
            )
        else:
            frame_small = frame_bgr

        gray = cv2.cvtColor(frame_small, cv2.COLOR_BGR2GRAY)

        faces = _CASCADE.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(40, 40),  # was (80, 80) -> more sensitive now
            flags=cv2.CASCADE_SCALE_IMAGE,
        )

        result = []
        for (x, y, fw, fh) in faces:
            if detect_scale != 1.0:
                x = int(x / detect_scale)
                y = int(y / detect_scale)
                fw = int(fw / detect_scale)
                fh = int(fh / detect_scale)
            result.append((x, y, fw, fh))

        return result
    except Exception:
        return []
