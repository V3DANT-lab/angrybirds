# Palm Birds — palm-controlled Angry Birds (webcam + MediaPipe)

Control the slingshot with your bare hand: **close your palm (fist) near the
bird to grab it, drag your hand back to aim, open your palm to fire.** Runs
entirely on CPU.

## Setup (one command)

```bash
./run.sh
```

Creates the virtualenv, installs dependencies, and launches the game — first
run takes ~1 min, after that it starts instantly. Manual equivalent:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

## Run

```bash
python main.py
```

## Controls

| Action | Hand mode | Mouse fallback |
|---|---|---|
| Grab bird | close your palm into a fist (anywhere in view) | hold left mouse button |
| Aim | keep the fist and drag your hand back | drag mouse |
| Fire | open your palm | release button |
| Restart level | `R` key | `R` key |
| Quit | `ESC` | `ESC` |

Grabbing is **relative** (joystick style): closing the fist grabs the bird no
matter where your hand is in frame; while the fist stays closed the bird
follows your hand's movement, and opening the palm releases. You never have to
hover your hand over the bird.

- The smoothed **palm center** (landmarks 0, 5, 9, 13, 17 averaged) is the cursor.
- **Fist** = a finger counts as folded when its tip is not clearly beyond its
  PIP joint; ≤1 extended fingers = fist (grab), ≥3 = open (fire). The thumb is
  ignored and 2 fingers extended keeps the previous state — a hysteresis band
  so the grab never flickers.
- A 160x120 webcam preview with the hand skeleton sits in the top-right corner
  so you can always see tracking quality (red dot = fist, yellow ring = open).
- No webcam (or MediaPipe)? The game prints a notice and falls back to mouse
  control automatically.

## Game

- 3 levels, 3 birds each (Red Cardinal, Blue Jay, Yellow Finch — cut from
  `birds.webp`).
- Score: 5000 per pig + 10000 per unused bird at level clear.
- Win a level by clearing all pigs; run out of birds first and the pigs win.
- `R` restarts the current level.

## Files

```
main.py          game loop, pinch state machine, HUD, rendering
hand_tracker.py  MediaPipe hand tracking + pinch detection + EMA smoothing
camera.py        threaded webcam capture (latest-frame queue)
physics.py       ballistic birds, circle/AABB collisions, damage model
levels.py        the 3 level layouts
assetgen.py      builds sprites/textures once (cuts birds out of birds.webp)
assets/          generated art + README describing real-photo sources
```

## Troubleshooting

- **"hand control unavailable" printed at startup** — no webcam found or
  MediaPipe import failed; the game still runs with the mouse.
- **Tracking is jittery** — sit in even lighting, keep your whole hand in
  frame; the EMA smoothing (alpha 0.4) handles the rest.
- **Runs slow** — close other camera apps; MediaPipe runs at 640x480 with
  `model_complexity=0` already.
