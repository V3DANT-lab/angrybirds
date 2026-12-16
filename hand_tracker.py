"""hand_tracker.py -- MediaPipe one-hand tracking + palm-close detection + EMA smoothing.

    palm center : mean of landmarks 0 (wrist), 5, 9, 13, 17 (finger MCPs)
    closed      : a finger is FOLDED when its tip is closer to the wrist than
                  its PIP joint. fist  = <= 1 fingers extended -> grab
                  open  = >= 3 fingers extended -> release
                  (2 extended keeps the previous state -> hysteresis, no flicker)
                  the thumb is ignored (it barely changes tip-to-wrist distance)
    smoothing   : exponential moving average  s += alpha * (raw - s), alpha=0.4

Coordinate mapping: the frame is MIRRORED before detection, so the output
normalized coords (0..1) already match a selfie view and map straight onto
the game window as  screen = (x * W, y * H).

The frame is downscaled to 640x480 BEFORE MediaPipe to keep CPU cost low;
the game canvas itself stays 1280x720.

Works with both MediaPipe generations:
  - legacy `mp.solutions.hands` (older installs)
  - the Tasks API `HandLandmarker` (newer installs, >= 0.10.3x), downloading
    the model file once to assets/models/ on first use.
"""
import math
import os
import urllib.request

import cv2
import mediapipe as mp

ALPHA = 0.4                       # EMA smoothing factor
FIST_MAX_EXTENDED = 1             # <= this many fingers extended -> fist (grab)
OPEN_MIN_EXTENDED = 3             # >= this many fingers extended -> open (fire)
PROC_W, PROC_H = 640, 480         # MediaPipe input size
PREVIEW_W, PREVIEW_H = 160, 120   # corner inset size shown in-game
PALM_IDS = (0, 5, 9, 13, 17)      # wrist + MCP joints = palm corners

# index, middle, ring, pinky: (tip, pip) landmark ids (thumb ignored).
FINGERS = ((8, 6), (12, 10), (16, 14), (20, 18))

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
             "hand_landmarker/float16/1/hand_landmarker.task")
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "assets", "models", "hand_landmarker.task")

# 21-point hand topology (used when mp.solutions.HAND_CONNECTIONS is absent).
_TASK_CONN = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
              (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
              (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]
_HAS_SOLUTIONS = hasattr(mp, "solutions")
if _HAS_SOLUTIONS:
    _CONN = mp.solutions.hands.HAND_CONNECTIONS
else:
    _CONN = _TASK_CONN


def _ensure_model():
    """Download the Tasks-API hand model once (cached under assets/models/)."""
    if not os.path.exists(MODEL_PATH):
        os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
        print("[palm-birds] downloading hand-tracking model (~8 MB, one time)...")
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    return MODEL_PATH


def _extended_count(lm):
    """Number of clearly-extended fingers.

    Folded = tip not clearly beyond the PIP joint (8% margin, so half-curled
    fingers count as folded -> the fist grab feels reliable)."""
    wx, wy = lm[0].x, lm[0].y
    extended = 0
    for tip, pip in FINGERS:
        tip_d = math.hypot(lm[tip].x - wx, lm[tip].y - wy)
        pip_d = math.hypot(lm[pip].x - wx, lm[pip].y - wy)
        if tip_d > pip_d * 1.08:
            extended += 1
    return extended


def _ema(prev, raw, a=ALPHA):
    if raw is None:
        return prev
    if prev is None:
        return raw
    return (prev[0] + (raw[0] - prev[0]) * a, prev[1] + (raw[1] - prev[1]) * a)


class HandTracker:
    """Feed BGR frames via update(); read the returned smoothed result dict."""

    def __init__(self):
        self._ts_ms = 0
        self._landmarker = None
        if _HAS_SOLUTIONS:                                    # legacy API
            self._hands = mp.solutions.hands.Hands(
                static_image_mode=False, max_num_hands=1, model_complexity=0,
                min_detection_confidence=0.6, min_tracking_confidence=0.5)
        else:                                                 # Tasks API
            from mediapipe.tasks.python import vision
            opts = vision.HandLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=_ensure_model()),
                running_mode=vision.RunningMode.VIDEO, num_hands=1,
                min_hand_detection_confidence=0.6, min_tracking_confidence=0.5)
            self._landmarker = vision.HandLandmarker.create_from_options(opts)
        self.result = {"palm_center": None, "closed": False, "seen": False}
        self.preview_rgb = None          # 160x120 RGB inset frame (or None)
        self._closed = False

    def _detect(self, rgb):
        """First hand's landmark list (objects with .x/.y normalized), or None."""
        if self._landmarker is None:
            res = self._hands.process(rgb)
            return (res.multi_hand_landmarks[0].landmark
                    if res.multi_hand_landmarks else None)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        res = self._landmarker.detect_for_video(image, self._ts_ms)
        return res.hand_landmarks[0] if res.hand_landmarks else None

    def update(self, frame_bgr):
        """Process one camera frame. Returns {palm_center, closed, seen}.

        All coordinates are normalized (0..1) in mirrored (selfie) space.
        """
        self._ts_ms += 33
        small = cv2.resize(frame_bgr, (PROC_W, PROC_H), interpolation=cv2.INTER_AREA)
        small = cv2.flip(small, 1)                       # mirror -> selfie view
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        lm = self._detect(rgb)

        palm = palm_px = None
        if lm:
            # Palm center: average of the five palm-defining landmarks.
            palm = (sum(lm[i].x for i in PALM_IDS) / 5.0,
                    sum(lm[i].y for i in PALM_IDS) / 5.0)
            palm_px = (palm[0] * PROC_W, palm[1] * PROC_H)
            # Palm closed/open with hysteresis (see module docstring).
            extended = _extended_count(lm)
            if not self._closed and extended <= FIST_MAX_EXTENDED:
                self._closed = True
            elif self._closed and extended >= OPEN_MIN_EXTENDED:
                self._closed = False
            self._draw_skeleton(small, lm, palm_px, self._closed)

        self.result = {"palm_center": _ema(self.result["palm_center"], palm),
                       "closed": self._closed, "seen": palm is not None}
        self.preview_rgb = cv2.cvtColor(cv2.resize(small, (PREVIEW_W, PREVIEW_H)),
                                        cv2.COLOR_BGR2RGB)
        return self.result

    @staticmethod
    def _draw_skeleton(img, lm, palm_px, closed):
        """Overlay the hand skeleton + palm state indicator on the (mirrored) frame."""
        for a, b in _CONN:
            cv2.line(img, (int(lm[a].x * PROC_W), int(lm[a].y * PROC_H)),
                     (int(lm[b].x * PROC_W), int(lm[b].y * PROC_H)),
                     (80, 255, 140), 2)
        for p in lm:
            cv2.circle(img, (int(p.x * PROC_W), int(p.y * PROC_H)), 3, (0, 160, 255), -1)
        if palm_px:
            # Red filled = fist (grabbed), yellow ring = open (released).
            if closed:
                cv2.circle(img, (int(palm_px[0]), int(palm_px[1])), 16, (0, 0, 255), -1)
            else:
                cv2.circle(img, (int(palm_px[0]), int(palm_px[1])), 9, (0, 255, 255), 2)

    def close(self):
        if self._landmarker is not None:
            self._landmarker.close()
        else:
            self._hands.close()
