"""camera.py -- threaded webcam capture.

cv2.VideoCapture.read() blocks for 15-40 ms, which would throttle a 60 FPS
game loop if called inline. A daemon thread continuously grabs frames into a
size-1 queue; get_latest_frame() hands the game only the MOST RECENT frame
(stale ones are dropped), decoupling capture from rendering.
"""
import queue
import threading
import time

import cv2


class Camera:
    def __init__(self, index=0, width=640, height=480):
        self.cap = cv2.VideoCapture(index)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if not self.cap.isOpened():
            raise IOError(f"no webcam found at index {index}")

        self._frames = queue.Queue(maxsize=1)
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while self._running:
            ok, frame = self.cap.read()
            if not ok:
                time.sleep(0.02)
                continue
            try:
                self._frames.put_nowait(frame)
            except queue.Full:
                # Consumer is behind: evict the stale frame, keep the newest.
                try:
                    self._frames.get_nowait()
                    self._frames.put_nowait(frame)
                except queue.Empty:
                    pass

    def get_latest_frame(self):
        """Most recent BGR frame, or None if nothing new since the last call."""
        try:
            return self._frames.get_nowait()
        except queue.Empty:
            return None

    def release(self):
        self._running = False
        self._thread.join(timeout=1.0)
        self.cap.release()
