# scripts/ai_mirror.py
# AI Mirror – camera + face + 10-mood heuristic + spoken advice
# Completely OFFLINE: only OpenCV (no OpenAI, no FER).
#
# Moods (10 total):
#   - happy
#   - excited
#   - playful
#   - focused
#   - neutral
#   - distracted
#   - sleepy
#   - tired
#   - overwhelmed
#   - curious
#
# Simple heuristics based on:
#   - smile detection (mouth region)
#   - eye detection (upper face)
#   - how centered the face is
#   - face size (distance to camera)
#   - face brightness
#
# Feedback behavior:
#   - When a face is first detected -> say ONE feedback for that mood.
#   - After that, ONLY speak again when the mood label CHANGES.

from __future__ import annotations

import time
from collections import deque

try:
    import cv2  # type: ignore
except Exception:
    cv2 = None

# --- Cascades: face + smile + eyes ---
if cv2 is not None:
    FACE_CASCADE = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )
    SMILE_CASCADE = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_smile.xml"
    )
    EYE_CASCADE = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_eye.xml"
    )
else:
    FACE_CASCADE = None
    SMILE_CASCADE = None
    EYE_CASCADE = None

# --- utils.sound (optional TTS) ---
try:
    from utils.sound import say as _say
except Exception:
    _say = None


def say(text: str) -> None:
    """Speak (if TTS available) and always print as console output."""
    print(f"[TTS] {text}")
    try:
        if _say:
            _say(text)
    except Exception:
        # Never break the app on TTS failure
        pass


def _open_camera() -> "cv2.VideoCapture | None":
    """Open default camera with a modest resolution."""
    if cv2 is None:
        return None
    try:
        cap = cv2.VideoCapture(0)
        if not cap or not cap.isOpened():
            return None

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
        return cap
    except Exception:
        return None


def _read_frame(cap) -> "object | None":
    if cv2 is None or cap is None:
        return None
    ok, frame = cap.read()
    if not ok or frame is None:
        return None
    return frame


def _draw_label(frame, text: str, x: int, y: int):
    """Draw a filled rectangle with text just above (x, y)."""
    if cv2 is None:
        return
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.6
    thickness = 2

    (text_w, text_h), baseline = cv2.getTextSize(text, font, scale, thickness)

    box_x1 = x
    box_y1 = max(0, y - text_h - baseline - 6)
    box_x2 = x + text_w + 8
    box_y2 = box_y1 + text_h + baseline + 6

    cv2.rectangle(frame, (box_x1, box_y1), (box_x2, box_y2), (0, 0, 0), -1)

    text_x = box_x1 + 4
    text_y = box_y2 - baseline - 3
    cv2.putText(frame, text, (text_x, text_y), font, scale, (255, 255, 255), thickness, cv2.LINE_AA)


def _advice_for_mood(mood: str) -> str:
    """Return a short spoken advice line based on mood."""
    m = (mood or "").lower()
    if m == "happy":
        return "You look happy today. Keep that energy going!"
    if m == "excited":
        return "You seem really excited! Maybe channel that into something fun or productive."
    if m == "playful":
        return "You look playful. Don't forget to enjoy the little things today."
    if m == "focused":
        return "You look focused. This is a great moment to tackle something important."
    if m == "neutral":
        return "You look calm and balanced. A nice starting point for your day."
    if m == "distracted":
        return "You seem a bit distracted. Take a breath and refocus on what matters most right now."
    if m == "sleepy":
        return "You look sleepy. Maybe stretch, drink some water, or close your eyes for a moment."
    if m == "tired":
        return "You seem tired. Remember it's okay to rest and slow down."
    if m == "overwhelmed":
        return "You look a bit overwhelmed. Try breaking things into smaller steps and breathe."
    if m == "curious":
        return "You look curious. Maybe explore something new or learn a small interesting fact today."
    # fallback
    return "Take a moment to check in with yourself."


def _detect_face_and_mood(frame):
    """
    Detect the largest face, then:
    - detect a smile in the lower half of the face
    - detect eyes in the upper half
    - compute face center, size, and brightness
    Returns (mood, face_box) where face_box = (x, y, w, h) or None.
    """
    if frame is None or cv2 is None or FACE_CASCADE is None:
        return None, None

    h_frame, w_frame = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    faces = FACE_CASCADE.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(40, 40),
    )

    if len(faces) == 0:
        return None, None

    # largest face
    x, y, w, h = max(faces, key=lambda r: r[2] * r[3])

    # Draw face box
    cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)

    if SMILE_CASCADE is None or EYE_CASCADE is None:
        # If cascades not loaded properly, fall back to neutral
        return "neutral", (x, y, w, h)

    # Regions of interest
    roi_gray_face = gray[y:y + h, x:x + w]
    roi_gray_mouth = roi_gray_face[h // 2 : h, :]      # lower half
    roi_gray_eyes = roi_gray_face[0 : h // 2, :]       # upper half

    # ---- Smile detection ----
    smiles = SMILE_CASCADE.detectMultiScale(
        roi_gray_mouth,
        scaleFactor=1.2,
        minNeighbors=15,
        minSize=(25, 25),
    )

    # ---- Eye detection ----
    eyes = EYE_CASCADE.detectMultiScale(
        roi_gray_eyes,
        scaleFactor=1.1,
        minNeighbors=10,
        minSize=(15, 15),
    )
    eyes_count = len(eyes)

    # ---- Centering (how far from screen center) ----
    face_center_x = x + w / 2
    center_offset = abs(face_center_x - w_frame / 2) / (w_frame / 2)  # 0 = center, 1 = edge

    # ---- Face size (area ratio) ----
    face_area_ratio = (w * h) / float(w_frame * h_frame)

    # ---- Brightness (mean gray) ----
    brightness = cv2.mean(roi_gray_face)[0]

    # Heuristic mood logic → 10 labels
    has_smile = len(smiles) > 0

    if has_smile:
        # Big close smile → excited
        if face_area_ratio > 0.15:
            mood = "excited"
        # Centered smile → happy
        elif center_offset < 0.2:
            mood = "happy"
        else:
            mood = "playful"
    else:
        if eyes_count >= 2:
            # Eyes visible, now check center & size
            if center_offset < 0.15:
                # Centered
                if face_area_ratio > 0.12:
                    # Close to camera, looking engaged
                    mood = "curious"
                elif face_area_ratio > 0.05:
                    mood = "focused"
                else:
                    mood = "neutral"
            else:
                # Eyes but off-center
                mood = "distracted"
        else:
            # Eyes not clearly seen -> use brightness to split sleepy/tired/overwhelmed
            if brightness < 70:
                mood = "sleepy"
            elif brightness > 150:
                mood = "overwhelmed"
            else:
                mood = "tired"

    return mood, (x, y, w, h)


class AIMirror:
    def __init__(self):
        self.ctx: deque[str] = deque(maxlen=12)
        self.cap = _open_camera()
        self.muted = False
        self.moods = deque(maxlen=12)
        self._last_mood_print = 0.0
        self._last_advised_mood: str | None = None

    def _speak(self, text: str) -> None:
        if not self.muted:
            say(text)
        else:
            print(f"[TTS muted] {text}")

    def run(self):
        print("[EMOTION] OFFLINE 10-mood mode (heuristic with face/smile/eyes/position/brightness).")
        print("[INFO] AI Mirror ready. Press Q to quit.")
        print("[INFO] It will speak once for the first mood,")
        print("       and then only when the mood label changes.")

        while True:
            if self.cap is None:
                time.sleep(0.1)
                continue

            frame = _read_frame(self.cap)
            if frame is None:
                continue

            mood = None
            face_box = None

            # ---- Face + mood detection ----
            mood, face_box = _detect_face_and_mood(frame)

            if mood and face_box:
                x, y, w, h = face_box
                self.moods.append(mood)

                # Draw label
                _draw_label(frame, f"Mood: {mood}", x, y)

                # Console
                now = time.time()
                if now - self._last_mood_print > 0.5:
                    print(f"[MOOD] {mood}")
                    self._last_mood_print = now

                # Speak ONLY when the mood changes
                if mood != self._last_advised_mood:
                    advice = _advice_for_mood(mood)
                    self._speak(advice)
                    self._last_advised_mood = mood
            else:
                # No face
                if cv2 is not None:
                    cv2.putText(
                        frame,
                        "No face detected",
                        (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0, 0, 255),
                        2,
                        cv2.LINE_AA,
                    )

            # ---- Show window & handle quit ----
            if cv2 is not None:
                try:
                    cv2.putText(
                        frame,
                        "Press Q to quit",
                        (10, frame.shape[0] - 10),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (255, 255, 255),
                        1,
                        cv2.LINE_AA,
                    )

                    cv2.imshow("AI Mirror (offline 10 moods)", frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord('q'):
                        self._speak("Goodbye.")
                        break
                except Exception:
                    pass

            time.sleep(0.05)

        # cleanup
        if self.cap is not None and cv2 is not None:
            try:
                self.cap.release()
                cv2.destroyAllWindows()
            except Exception:
                pass


def main():
    app = AIMirror()
    app.run()


if __name__ == "__main__":
    main()
