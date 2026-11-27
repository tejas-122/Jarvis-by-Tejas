"""
hand_tracking.py — control the mouse cursor by moving your open palm, and
left-click by closing your hand into a fist. Full hand skeleton is drawn
live in a preview window so you can see exactly what's being tracked.

Uses MediaPipe's Tasks API (HandLandmarker) — NOT the legacy
mp.solutions.hands API, which Google deprecated in 2023 and which current
mediapipe pip releases increasingly break outright.

Interaction model:
  - Move your OPEN PALM  -> cursor follows the center of your palm
                             (steadier than tracking a single fingertip)
  - CLOSE your hand into
    a fist                -> left click (debounced + hysteresis, so a
                             half-closed hand mid-motion won't misfire)
  - Hold the fist + move  -> drag (mouse stays down while fist is held)

Runs in its own daemon thread so it never blocks the asyncio voice loop.
Started/stopped by voice: "start hand tracking" / "stop hand tracking".

Setup:
    pip install mediapipe
(the model file, ~10MB, downloads automatically the first time you start
hand tracking — needs an internet connection just for that one download)

CAMERA CONTENTION: this opens cv2.VideoCapture(0), the same device
screen_processor.py's webcam vision likely uses. Only one can hold the
camera at a time on most systems — stop hand tracking before asking
FRIDAY to look through the webcam, and vice versa. This module always
releases the camera on stop() so other features can reacquire it.
"""

import threading
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import pyautogui

pyautogui.FAILSAFE = True  # moving cursor to a screen corner still aborts, as a safety net
pyautogui.PAUSE = 0        # pyautogui defaults to a 0.1s sleep after EVERY call — that alone
                            # caps cursor updates to ~10/sec. Disabling it kills most input lag.

try:
    import mediapipe as mp
    _MEDIAPIPE_OK = True
except ImportError:
    _MEDIAPIPE_OK = False

BASE_DIR   = Path(__file__).resolve().parent.parent
MODEL_PATH = BASE_DIR / "config" / "hand_landmarker.task"
MODEL_URL  = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"

# --- 21-point hand landmark indices ---
_WRIST = 0
_THUMB_CMC = 1
_INDEX_MCP, _INDEX_TIP   = 5, 8
_MIDDLE_MCP, _MIDDLE_TIP = 9, 12
_RING_MCP, _RING_TIP     = 13, 16
_PINKY_MCP, _PINKY_TIP   = 17, 20

# Points averaged together to get a stable "palm center" for cursor tracking
# — steadier than any single joint since it's less sensitive to individual
# finger movement.
_PALM_POINTS = [_WRIST, _THUMB_CMC, _INDEX_MCP, _MIDDLE_MCP, _RING_MCP, _PINKY_MCP]

# Hand-drawn skeleton connections (mirrors MediaPipe's standard 21-point
# hand topology) — used for the live preview.
_HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),          # thumb
    (0, 5), (5, 6), (6, 7), (7, 8),          # index
    (5, 9), (9, 10), (10, 11), (11, 12),     # middle
    (9, 13), (13, 14), (14, 15), (15, 16),   # ring
    (13, 17), (17, 18), (18, 19), (19, 20),  # pinky
    (0, 17),                                  # palm base
]

# Fraction of the frame treated as an inactive border, so the hand doesn't
# need to touch the literal camera edge to reach the screen edge.
_FRAME_MARGIN = 0.15

# Fist ("curl") detection: average distance from the four fingertips
# (index/middle/ring/pinky) to the palm center, normalized by hand size.
# Open hand -> large value. Closed fist -> small value. Two thresholds
# (hysteresis) stop a single noisy frame near the boundary from flickering
# the click state — closing needs to curl tighter than opening needs to release.
_FIST_ENGAGE_THRESHOLD  = 0.55
_FIST_RELEASE_THRESHOLD = 0.75

# Consecutive frames a fist state must hold before it's trusted — filters
# out one-frame landmark jitter that would otherwise register as a click.
_FIST_DEBOUNCE_FRAMES = 3

_CURL_SMOOTHING_ALPHA = 0.5   # smooths the raw curl metric itself
_CURSOR_SMOOTHING_ALPHA = 0.35  # higher = more responsive, lower = smoother/laggier


def _ensure_model() -> bool:
    """Downloads the hand_landmarker.task model file on first use."""
    if MODEL_PATH.exists():
        return True
    try:
        MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(MODEL_URL, str(MODEL_PATH))
        return True
    except Exception:
        return False


class HandTracker:
    def __init__(self, ui=None):
        self.ui = ui
        self._thread = None
        self._stop_event = threading.Event()
        self._running = False
        self._lock = threading.Lock()

        self._smoothed_x = None
        self._smoothed_y = None

        self._fist_closed = False
        self._smoothed_curl = None
        self._fist_candidate_state = False
        self._fist_candidate_frames = 0

        self.click_enabled = True
        self.show_preview = True  # default on — the point of this mode is to see what's tracked

        self._latest_landmarks = None
        self._result_lock = threading.Lock()

    def is_running(self) -> bool:
        with self._lock:
            return self._running

    def start(self, click_enabled=True, show_preview=True) -> str:
        if not _MEDIAPIPE_OK:
            return "mediapipe isn't installed. Run: pip install mediapipe"
        if self.is_running():
            return "Hand tracking is already running."
        if not _ensure_model():
            return (
                "Couldn't download the hand-tracking model file "
                "(needs internet the first time). Check your connection and try again."
            )

        self.click_enabled = click_enabled
        self.show_preview = show_preview
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

        with self._lock:
            self._running = True
        return "Hand tracking started. Move your open palm to control the cursor; close your fist to click."

    def stop(self) -> str:
        if not self.is_running():
            return "Hand tracking isn't running."
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
        with self._lock:
            self._running = False
        return "Hand tracking stopped."

    def status(self) -> str:
        return "Hand tracking is running." if self.is_running() else "Hand tracking is stopped."

    # ------------------------------------------------------------------

    def _on_result(self, result, output_image, timestamp_ms):
        """Callback invoked by MediaPipe (LIVE_STREAM mode) whenever a
        frame finishes processing. Runs on MediaPipe's internal thread."""
        with self._result_lock:
            if result.hand_landmarks:
                self._latest_landmarks = result.hand_landmarks[0]
            else:
                self._latest_landmarks = None

    def _run_loop(self):
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            self._log("HAND: Couldn't open the webcam — is it in use by another feature?")
            with self._lock:
                self._running = False
            return

        # Lower capture resolution = faster per-frame inference = less lag.
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)

        BaseOptions            = mp.tasks.BaseOptions
        HandLandmarker         = mp.tasks.vision.HandLandmarker
        HandLandmarkerOptions  = mp.tasks.vision.HandLandmarkerOptions
        VisionRunningMode      = mp.tasks.vision.RunningMode

        options = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(MODEL_PATH)),
            running_mode=VisionRunningMode.LIVE_STREAM,
            num_hands=1,
            min_hand_detection_confidence=0.6,
            min_tracking_confidence=0.5,
            result_callback=self._on_result,
        )

        screen_w, screen_h = pyautogui.size()
        start_time = time.monotonic()
        self._log("HAND: Tracking started.")
        preview_window = "FRIDAY Hand Tracking — palm moves cursor, fist clicks (Q to close preview)"

        try:
            with HandLandmarker.create_from_options(options) as landmarker:
                while not self._stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok:
                        time.sleep(0.05)
                        continue

                    frame = cv2.flip(frame, 1)  # mirror, feels natural to control
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    timestamp_ms = int((time.monotonic() - start_time) * 1000)
                    landmarker.detect_async(mp_image, timestamp_ms)

                    with self._result_lock:
                        landmarks = self._latest_landmarks

                    if landmarks:
                        self._handle_landmarks(landmarks, screen_w, screen_h)
                    else:
                        if self._fist_closed:
                            pyautogui.mouseUp()
                        self._fist_closed = False  # lost hand -> release any held click
                        self._fist_candidate_state = False
                        self._fist_candidate_frames = 0
                        self._smoothed_curl = None

                    if self.show_preview:
                        self._draw_preview(frame, landmarks)
                        cv2.imshow(preview_window, frame)
                        if cv2.waitKey(1) & 0xFF == ord("q"):
                            self.show_preview = False
                            cv2.destroyWindow(preview_window)

        except Exception as e:
            self._log(f"HAND: Tracking error: {e}")
        finally:
            cap.release()
            if self.show_preview:
                cv2.destroyAllWindows()
            self._log("HAND: Camera released.")

    def _handle_landmarks(self, landmarks, screen_w, screen_h):
        wrist = landmarks[_WRIST]

        # --- Cursor position: map palm center -> screen coords ---
        palm_x = float(np.mean([landmarks[i].x for i in _PALM_POINTS]))
        palm_y = float(np.mean([landmarks[i].y for i in _PALM_POINTS]))

        x = self._remap(palm_x, _FRAME_MARGIN, 1 - _FRAME_MARGIN)
        y = self._remap(palm_y, _FRAME_MARGIN, 1 - _FRAME_MARGIN)
        target_x = np.clip(x, 0.0, 1.0) * screen_w
        target_y = np.clip(y, 0.0, 1.0) * screen_h

        if self._smoothed_x is None:
            self._smoothed_x, self._smoothed_y = target_x, target_y
        else:
            self._smoothed_x += _CURSOR_SMOOTHING_ALPHA * (target_x - self._smoothed_x)
            self._smoothed_y += _CURSOR_SMOOTHING_ALPHA * (target_y - self._smoothed_y)

        try:
            pyautogui.moveTo(self._smoothed_x, self._smoothed_y, duration=0)
        except pyautogui.FailSafeException:
            self._log("HAND: Cursor hit a screen corner (failsafe) — pausing tracking.")
            self._stop_event.set()
            return

        # --- Click gesture: closing the hand into a fist ---
        if not self.click_enabled:
            return

        hand_size = np.hypot(landmarks[_MIDDLE_MCP].x - wrist.x, landmarks[_MIDDLE_MCP].y - wrist.y) or 1e-6
        fingertip_ids = [_INDEX_TIP, _MIDDLE_TIP, _RING_TIP, _PINKY_TIP]
        curl = float(np.mean([
            np.hypot(landmarks[t].x - palm_x, landmarks[t].y - palm_y) for t in fingertip_ids
        ])) / hand_size

        if self._smoothed_curl is None:
            self._smoothed_curl = curl
        else:
            self._smoothed_curl += _CURL_SMOOTHING_ALPHA * (curl - self._smoothed_curl)

        # Hysteresis: which threshold applies depends on current state, so a
        # value sitting between the two thresholds can't flip anything.
        if self._fist_closed:
            candidate_closed = self._smoothed_curl < _FIST_RELEASE_THRESHOLD
        else:
            candidate_closed = self._smoothed_curl < _FIST_ENGAGE_THRESHOLD

        # Debounce: the candidate state must hold for several consecutive
        # frames before it's trusted, filtering out one-frame jitter.
        if candidate_closed == self._fist_candidate_state:
            self._fist_candidate_frames += 1
        else:
            self._fist_candidate_state = candidate_closed
            self._fist_candidate_frames = 1

        confirmed = self._fist_candidate_frames >= _FIST_DEBOUNCE_FRAMES

        if confirmed and candidate_closed and not self._fist_closed:
            pyautogui.mouseDown()
            self._fist_closed = True
        elif confirmed and not candidate_closed and self._fist_closed:
            pyautogui.mouseUp()
            self._fist_closed = False

    def _draw_preview(self, frame, landmarks):
        """Draws the full hand skeleton, palm center, and click state onto
        the preview frame — so you can see exactly what's being tracked."""
        if not landmarks:
            return
        h, w = frame.shape[:2]
        points = [(int(lm.x * w), int(lm.y * h)) for lm in landmarks]

        for a, b in _HAND_CONNECTIONS:
            cv2.line(frame, points[a], points[b], (200, 200, 200), 2)

        for idx, pt in enumerate(points):
            is_fingertip = idx in (_INDEX_TIP, _MIDDLE_TIP, _RING_TIP, _PINKY_TIP, 4)
            color = (0, 255, 0) if is_fingertip else (255, 180, 0)
            cv2.circle(frame, pt, 5 if is_fingertip else 4, color, -1)

        palm_x = int(np.mean([points[i][0] for i in _PALM_POINTS]))
        palm_y = int(np.mean([points[i][1] for i in _PALM_POINTS]))
        palm_color = (0, 0, 255) if self._fist_closed else (255, 0, 0)
        cv2.circle(frame, (palm_x, palm_y), 10, palm_color, -1)
        label = "CLICK (fist closed)" if self._fist_closed else "cursor (open palm)"
        cv2.putText(frame, label, (palm_x + 15, palm_y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, palm_color, 2)

    @staticmethod
    def _remap(value, low, high):
        return (value - low) / (high - low)

    def _log(self, message):
        if self.ui:
            try:
                self.ui.write_log(message)
            except Exception:
                pass


# Module-level singleton so the tool dispatcher can share one tracker
# instance across calls without main.py needing to manage its lifecycle.
_tracker_instance = None


def get_tracker(ui=None) -> HandTracker:
    global _tracker_instance
    if _tracker_instance is None:
        _tracker_instance = HandTracker(ui=ui)
    return _tracker_instance


def hand_tracking(parameters: dict, player=None) -> str:
    action = (parameters.get("action") or "status").lower()
    tracker = get_tracker(ui=player)

    if action == "start":
        return tracker.start(
            click_enabled=parameters.get("click_enabled", True),
            show_preview=parameters.get("show_preview", True),
        )
    elif action == "stop":
        return tracker.stop()
    elif action == "status":
        return tracker.status()
    else:
        return f"Unknown hand tracking action: {action}"
