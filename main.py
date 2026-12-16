"""main.py -- palm-controlled Angry Birds clone.

Webcam + MediaPipe hand tracking: CLOSE your palm (fist) near the bird to grab
it, drag your hand back to aim (live trajectory dots), OPEN your palm to fire.
Falls back to the mouse automatically when no webcam / MediaPipe is available.

    python main.py        ESC quit - R restart level
"""
import os
import time

import numpy as np
import pygame

import assetgen
import levels
from physics import (W, H, GROUND_Y, GRAVITY, Bird, Pig, resolve_collisions)

PIG_POINTS = 5000      # score per pig
BIRD_BONUS = 10000     # score per unused bird at level clear
INSET = (160, 120)     # webcam corner preview size

# Control tuning (screen pixels).
MAX_DRAG = 230         # max pull-back distance -> launch speed cap
MIN_DRAG = 30          # below this an open palm cancels instead of firing
POWER = 6.2            # launch velocity = drag vector * POWER
HAND_LOST_GRACE = 0.7  # seconds without a hand before aiming is cancelled


class Game:
    def __init__(self):
        os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
        pygame.mixer.pre_init(22050, -16, 1, 256)       # optional, tiny buffer
        pygame.init()
        pygame.display.set_caption("Palm Birds - pinch, drag, release")
        self.screen = pygame.display.set_mode((W, H))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("arial", 22, bold=True)
        self.font_big = pygame.font.SysFont("arial", 44, bold=True)

        assetgen.ensure_assets()
        self._load_art()
        self.sounds = self._load_sounds()

        # --- input: hand tracking, or mouse fallback ------------------------
        self.using_hand = False
        try:
            from camera import Camera
            from hand_tracker import HandTracker
            self.camera = Camera()
            self.tracker = HandTracker()
            self.using_hand = True
            print("[palm-birds] webcam + hand tracking ready")
        except Exception as exc:                         # noqa: BLE001 - any
            print(f"[palm-birds] hand control unavailable ({exc}); "
                  f"falling back to MOUSE control.")
            self.camera = self.tracker = None

        self.running = True
        self.fps_ema = 60.0
        self._fps_txt = "60"
        self._fps_t = 0.0
        self._text_cache = {}
        self._sprite_cache = {}
        self._block_cache = {}
        self._dots = self._make_dots()

        self.score = 0
        self.level_idx = 0
        self._load_level(0)
        # Palm state machine + input bookkeeping.
        self.state = "IDLE"
        self.closed_prev = False
        self.hand_lost_t = 0.0
        self.ctl = None                  # smoothed palm point (screen px)
        self.ctl_closed = False
        self.grab_palm = None            # palm pos when the fist closed
        self._hand_was_seen = False
        self.phase = "play"              # play | win | lose | done
        self.phase_t = 0.0
        self.banner_t = 2.0
        self.bonus = 0

    # ------------------------------------------------------------------ art
    def _load_art(self):
        a = "assets"
        self.bg = pygame.image.load(os.path.join(a, "background.png")).convert()
        self.art = {}
        for kind in ("cardinal", "bluejay", "finch"):
            self.art[kind] = pygame.image.load(
                os.path.join(a, "sprites", f"bird_{kind}.png")).convert_alpha()
        self.art["pig"] = pygame.image.load(
            os.path.join(a, "sprites", "pig.png")).convert_alpha()
        self.textures = {}
        for mat in ("wood", "stone", "glass"):
            self.textures[mat] = pygame.image.load(
                os.path.join(a, "textures", f"{mat}.png")).convert_alpha()

    def _load_sounds(self):
        """Optional: load assets/sounds/*.wav only if present. Silent otherwise."""
        try:
            if not pygame.mixer.get_init():
                return {}
            out = {}
            for name in ("launch", "pig", "block", "break", "win"):
                p = os.path.join("assets", "sounds", f"{name}.wav")
                if os.path.exists(p):
                    out[name] = pygame.mixer.Sound(p)
            return out
        except Exception:
            return {}

    def _play(self, name):
        s = self.sounds.get(name)
        if s:
            s.play()

    def _scaled(self, key, width):
        """Cache scaled sprite versions -- never rescale per frame."""
        s = self._sprite_cache.get((key, width))
        if s is None:
            img = self.art[key]
            k = width / img.get_width()
            s = pygame.transform.smoothscale(img, (width, int(img.get_height() * k)))
            self._sprite_cache[(key, width)] = s
        return s

    def _block_surface(self, block):
        key = (int(block.w), int(block.h), block.material)
        s = self._block_cache.get(key)
        if s is None:
            s = pygame.transform.smoothscale(
                self.textures[block.material], (int(block.w), int(block.h)))
            self._block_cache[key] = s
        return s

    def _make_dots(self):
        """Pre-rendered, reused trajectory dots (fading alpha, shrinking)."""
        dots = []
        for i in range(6):
            r = 5 - i // 2
            s = pygame.Surface((2 * r + 4, 2 * r + 4), pygame.SRCALPHA)
            pygame.draw.circle(s, (60, 40, 30, min(255, 255 - i * 38)),
                               (r + 2, r + 2), r + 1)          # dark rim
            pygame.draw.circle(s, (255, 255, 255, 235 - i * 38), (r + 2, r + 2), r)
            dots.append(s)
        return dots

    def _text(self, txt, size=22, color=(25, 32, 40)):
        key = (txt, size, color)
        s = self._text_cache.get(key)
        if s is None:
            s = (self.font_big if size > 26 else self.font).render(txt, True, color)
            self._text_cache[key] = s
        return s

    # ---------------------------------------------------------------- level
    def _load_level(self, idx):
        lv = levels.LEVELS[idx]()
        self.queue = list(lv["birds"])           # birds waiting their turn
        self.pigs = lv["pigs"]
        self.blocks = lv["blocks"]
        self.bird = Bird(self.queue.pop(0), levels.SLING)
        self.state = "IDLE"
        self.phase = "play"
        self.banner_t = 2.0
        self.bonus = 0

    def _birds_left(self):
        return len(self.queue) + (0 if self.state == "FIRE" else 1)

    def _next_bird(self):
        """After a shot: load the next bird, or finish the level."""
        pigs_alive = any(p.alive for p in self.pigs)
        if not pigs_alive:                       # level cleared
            self.bonus = (len(self.queue) + 1) * BIRD_BONUS
            self.score += self.bonus
            self._play("win")
            self.phase = "done" if self.level_idx == len(levels.LEVELS) - 1 else "win"
            self.phase_t = 2.6
            self.state = "IDLE"
        elif self.queue:
            self.bird = Bird(self.queue.pop(0), levels.SLING)
            self.state = "IDLE"
        else:                                    # out of birds, pigs remain
            self.phase = "lose"
            self.phase_t = 2.6
            self.state = "IDLE"

    # --------------------------------------------------------------- control
    def _read_control(self):
        """Returns (palm_point | None, closed_bool).

        Hand mode: the smoothed palm center drives the cursor; "closed" means
        the palm is shut into a fist. Coordinate mapping lives in
        HandTracker: the frame is mirrored, then normalized coords (0..1) are
        scaled straight onto the window here:  screen = (x * W, y * H).
        Mouse mode: cursor = mouse position, fist = left button held.
        """
        if self.using_hand:
            frame = self.camera.get_latest_frame()
            if frame is not None:                # consume latest frame only
                r = self.tracker.update(frame)
                if r["seen"]:
                    new_pt = (r["palm_center"][0] * W, r["palm_center"][1] * H)
                    # Hand re-acquired mid-drag -> re-anchor the drag reference
                    # so the bird holds still instead of teleporting.
                    if not self._hand_was_seen and self.state in ("AIMING", "CHARGING"):
                        self.grab_palm = new_pt
                    self.ctl = new_pt
                    self.hand_lost_t = 0.0
                else:
                    self.hand_lost_t += 1 / 60
                self._hand_was_seen = r["seen"]
                self.ctl_closed = r["closed"]
            return self.ctl, self.ctl_closed
        return pygame.mouse.get_pos(), pygame.mouse.get_pressed()[0]

    def _update_control(self, dt):
        """The palm state machine (relative control).

        Grabbing is POSITION-INDEPENDENT: closing the fist ANYWHERE in view
        grabs the bird off the sling -- you never have to hover your hand
        over the bird. While the fist stays closed, the bird moves with the
        palm's MOVEMENT (delta from the grab point, joystick style), clamped
        to a circle around the sling anchor. Opening the palm releases.

            IDLE     -> AIMING   : palm CLOSES into a fist (rising edge)
            AIMING/CHARGING     : bird = anchor + (palm - palm_at_grab)
            CHARGING -> FIRE     : palm OPENS -> velocity = (anchor - bird)*POWER
            CHARGING -> IDLE     : opened with a too-weak drag (cancel)
            AIMING/CHARGING -> IDLE : hand lost for > HAND_LOST_GRACE seconds
            FIRE     -> IDLE     : bird finished -> _next_bird() decides
        """
        point, closed = self._read_control()
        bird = self.bird

        if self.state == "IDLE":
            if point and closed and not self.closed_prev:
                self.state = "AIMING"            # fist closed -> grab the bird
                self.grab_palm = point           # drag reference point

        elif self.state in ("AIMING", "CHARGING"):
            hand_gone = self.using_hand and self.hand_lost_t > HAND_LOST_GRACE
            if hand_gone or point is None or self.grab_palm is None:
                bird.pos = list(levels.SLING)    # lost tracking -> cancel
                self.state = "IDLE"
            else:
                # Relative drag: palm movement since the fist closed moves
                # the bird 1:1 (clamped to the MAX_DRAG circle).
                dx = point[0] - self.grab_palm[0]
                dy = point[1] - self.grab_palm[1]
                d = (dx * dx + dy * dy) ** 0.5
                if d > MAX_DRAG:
                    dx, dy, d = dx / d * MAX_DRAG, dy / d * MAX_DRAG, MAX_DRAG
                bird.pos = [levels.SLING[0] + dx, levels.SLING[1] + dy]
                bird.pos[1] = min(bird.pos[1], GROUND_Y - bird.radius)
                drag = ((levels.SLING[0] - bird.pos[0]) ** 2
                        + (levels.SLING[1] - bird.pos[1]) ** 2) ** 0.5
                self.state = "CHARGING" if drag > MIN_DRAG else "AIMING"
                if not closed:                   # palm opened -> release
                    if drag > MIN_DRAG:
                        bird.launch((levels.SLING[0] - bird.pos[0],
                                     levels.SLING[1] - bird.pos[1]), POWER)
                        self.state = "FIRE"
                        self._play("launch")
                    else:                        # too weak -> put it back
                        bird.pos = list(levels.SLING)
                        self.state = "IDLE"
        self.closed_prev = closed

    # ---------------------------------------------------------------- update
    def update(self, dt):
        self.fps_ema = self.fps_ema * 0.92 + (1.0 / max(dt, 1e-4)) * 0.08
        self._fps_t -= dt
        if self._fps_t <= 0:                     # re-render FPS text 4x/s only
            self._fps_txt = str(int(round(self.fps_ema)))
            self._fps_t = 0.25
        self.banner_t = max(0.0, self.banner_t - dt)

        if self.phase == "play":
            if self.state in ("IDLE", "AIMING", "CHARGING"):
                self._update_control(dt)
            self.bird.update(dt)
            events = resolve_collisions(self.bird, self.pigs, self.blocks)
            for ev in events:
                self._play(ev)
                if ev == "pig":
                    self.score += PIG_POINTS
            if self.state == "FIRE" and self.bird.done:
                self._next_bird()
        else:
            self.phase_t -= dt
            if self.phase_t <= 0:
                if self.phase == "win":
                    self._load_level(self.level_idx + 1)
                    self.level_idx += 1
                elif self.phase == "lose":
                    self._load_level(self.level_idx)
                else:                            # finished everything
                    self.score = 0
                    self.level_idx = 0
                    self._load_level(0)

    # ----------------------------------------------------------------- draw
    def _draw_sling(self):
        x, y = levels.SLING
        pygame.draw.line(self.screen, (94, 60, 32), (x, GROUND_Y), (x, y + 12), 14)
        pygame.draw.line(self.screen, (94, 60, 32), (x, y + 12), (x - 17, y - 14), 9)
        pygame.draw.line(self.screen, (112, 72, 40), (x, y + 12), (x + 17, y - 6), 9)

    def _draw_bands(self, front):
        """Rubber bands: rear band behind the bird, front band in front."""
        x, y = levels.SLING
        anchor = (x - 17, y - 14) if not front else (x + 17, y - 6)
        if self.state in ("AIMING", "CHARGING"):
            target = (self.bird.pos[0], self.bird.pos[1] + 4)
        else:
            target = (x, y + 2)
        pygame.draw.line(self.screen, (52, 36, 26), anchor, target, 6)

    def _draw_trajectory(self):
        """12 fading dots along the predicted parabola (reused dot sprites)."""
        drag = (levels.SLING[0] - self.bird.pos[0], levels.SLING[1] - self.bird.pos[1])
        v = [drag[0] * POWER, drag[1] * POWER]
        p = list(self.bird.pos)
        step = 0.05
        for i in range(12):
            v[1] += GRAVITY * step
            p[0] += v[0] * step
            p[1] += v[1] * step
            dot = self._dots[min(i // 2, 5)]
            self.screen.blit(dot, (p[0] - dot.get_width() / 2,
                                   p[1] - dot.get_height() / 2))

    def _draw_hud(self):
        hud = [f"SCORE {self.score}",
               f"LEVEL {self.level_idx + 1}/{len(levels.LEVELS)}",
               f"BIRDS {self._birds_left()}",
               f"FPS {self._fps_txt}"]
        for i, line in enumerate(hud):
            pos = (14, 10 + i * 27)
            self.screen.blit(self._text(line, color=(255, 255, 255)), pos)
        hint = ("close FIST anywhere to grab - move hand back - open palm to fire"
                if self.using_hand else
                "hold LMB - drag - release | R restart | ESC quit")
        self.screen.blit(self._text(hint, color=(30, 40, 50)),
                         (14, H - 32))
        if self.banner_t > 0:
            t = self._text(f"LEVEL {self.level_idx + 1}", 44)
            self.screen.blit(t, (W / 2 - t.get_width() / 2, 150))

    def _draw_inset(self):
        """160x120 webcam preview with skeleton overlay, top-right corner."""
        r = pygame.Rect(W - INSET[0] - 8, 8, INSET[0], INSET[1])
        if self.using_hand and self.tracker.preview_rgb is not None:
            buf = np.ascontiguousarray(self.tracker.preview_rgb)
            surf = pygame.image.frombuffer(buf.tobytes(), INSET, "RGB")
            self.screen.blit(surf, r)
            if self.hand_lost_t > 1.0:       # no hand for a while -> tell the player
                msg = self._text("SHOW YOUR HAND", 22, (255, 90, 70))
                self.screen.blit(msg, (r.centerx - msg.get_width() / 2,
                                       r.centery - msg.get_height() / 2))
        else:
            pygame.draw.rect(self.screen, (30, 40, 50), r)
            msg = self._text("MOUSE MODE", 22, (255, 255, 255))
            self.screen.blit(msg, (r.centerx - msg.get_width() / 2,
                                   r.centery - msg.get_height() / 2))
        pygame.draw.rect(self.screen, (255, 255, 255), r, 2)

    def draw(self):
        self.screen.blit(self.bg, (0, 0))
        self._draw_sling()

        for i, kind in enumerate(self.queue):    # waiting birds on the ground
            s = self._scaled(kind, 52 if kind != "finch" else 44)
            self.screen.blit(s, (96 - i * 58 - s.get_width() / 2,
                                 GROUND_Y - s.get_height() + 4))
        for b in self.blocks:                    # structures
            if b.hp > 0:
                self.screen.blit(self._block_surface(b), (b.x, b.y))
        for p in self.pigs:                      # pigs
            if p.alive:
                s = self._scaled("pig", 48)
                self.screen.blit(s, (p.x - s.get_width() / 2,
                                     p.y + p.r - s.get_height()))
        self._draw_bands(front=False)

        if self.state in ("AIMING", "CHARGING"):  # aiming preview
            self._draw_trajectory()
        s = self._scaled(self.bird.kind, 60 if self.bird.kind != "finch" else 50)
        self.screen.blit(s, (self.bird.pos[0] - s.get_width() / 2,
                             self.bird.pos[1] - s.get_height() / 2))
        if self.state != "FIRE":
            self._draw_bands(front=True)

        self._draw_hud()
        self._draw_inset()

        if self.phase == "win":
            self._overlay(f"LEVEL CLEAR!  +{self.bonus} bird bonus")
        elif self.phase == "lose":
            self._overlay("THE PIGS SURVIVED!")
        elif self.phase == "done":
            self._overlay(f"ALL LEVELS CLEAR - FINAL SCORE {self.score}")

    def _overlay(self, txt):
        t = self._text(txt, 44, (255, 255, 255))
        shadow = self._text(txt, 44, (20, 25, 30))
        c = (W / 2, H / 2)
        self.screen.blit(shadow, (c[0] - shadow.get_width() / 2 + 3,
                                  c[1] - shadow.get_height() / 2 + 3))
        self.screen.blit(t, (c[0] - t.get_width() / 2, c[1] - t.get_height() / 2))

    # ------------------------------------------------------------------ run
    def run(self):
        while self.running:
            dt = min(self.clock.tick(60) / 1000.0, 0.05)  # cap 60 FPS, clamp hiccups
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                elif ev.type == pygame.KEYDOWN:
                    if ev.key == pygame.K_ESCAPE:
                        self.running = False
                    elif ev.key == pygame.K_r and self.phase == "play":
                        self._load_level(self.level_idx)
            self.update(dt)
            self.draw()
            pygame.display.flip()
        self._shutdown()
        os._exit(0)  # MediaPipe's absl threads can error-noise at interpreter exit

    def _shutdown(self):
        if self.camera:
            self.camera.release()
        if self.tracker:
            self.tracker.close()
        pygame.quit()


if __name__ == "__main__":
    Game().run()
