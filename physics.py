"""physics.py -- ballistic birds + hand-rolled circle/AABB collisions.

No external physics engine: birds fly under gravity, blocks are static and
take damage from impact speed, pigs pop when hit fast enough.
"""
import math

# Shared world constants (window + ground line).
W, H = 1280, 720
GROUND_Y = 650

GRAVITY = 1600.0        # px/s^2
PIG_KILL_SPEED = 230.0  # impact speed (px/s) needed to pop a pig
BLOCK_MIN_SPEED = 140.0 # below this a block hit just bounces the bird

MATERIALS = {
    "wood":  {"hp": 120, "tough": 1.0},   # tough: damage multiplier taken
    "stone": {"hp": 320, "tough": 0.55},
    "glass": {"hp": 45,  "tough": 1.8},
}


class Bird:
    __slots__ = ("kind", "pos", "vel", "radius", "launched", "done",
                 "age", "still")

    def __init__(self, kind, pos, radius=21):
        self.kind = kind
        self.pos = [float(pos[0]), float(pos[1])]
        self.vel = [0.0, 0.0]
        self.radius = radius
        self.launched = False
        self.done = False
        self.age = 0.0
        self.still = 0.0

    def launch(self, drag, power=6.2):
        """drag = (anchor - bird_pos); velocity grows with how far back you pulled."""
        self.vel = [drag[0] * power, drag[1] * power]
        self.launched = True

    def update(self, dt):
        """Semi-implicit Euler: velocity first, then position. Bounces on ground/walls."""
        if not self.launched or self.done:
            return
        self.age += dt
        self.vel[1] += GRAVITY * dt
        self.pos[0] += self.vel[0] * dt
        self.pos[1] += self.vel[1] * dt

        # Ground: restitution 0.35 + horizontal friction.
        if self.pos[1] > GROUND_Y - self.radius:
            self.pos[1] = GROUND_Y - self.radius
            self.vel[1] = -self.vel[1] * 0.35 if self.vel[1] > 60 else 0.0
            self.vel[0] *= 0.86
        # Left wall keeps early fumbles in view.
        if self.pos[0] < self.radius:
            self.pos[0] = self.radius
            self.vel[0] = abs(self.vel[0]) * 0.4
        # Done when far off-screen, lost to the sky, or resting.
        if self.pos[0] > W + 120 or self.pos[1] < -400 or self.age > 8.0:
            self.done = True
        speed = math.hypot(self.vel[0], self.vel[1])
        if speed < 40 and self.pos[1] >= GROUND_Y - self.radius - 1.0:
            self.still += dt
            if self.still > 0.6:
                self.done = True
        else:
            self.still = 0.0


class Block:
    __slots__ = ("x", "y", "w", "h", "material", "hp")

    def __init__(self, x, y, w, h, material):
        self.x, self.y, self.w, self.h = float(x), float(y), float(w), float(h)
        self.material = material
        self.hp = MATERIALS[material]["hp"]

    def rect(self):
        return self.x, self.y, self.w, self.h


class Pig:
    __slots__ = ("x", "y", "r", "alive")

    def __init__(self, x, y, r=20):
        self.x, self.y, self.r = float(x), float(y), float(r)
        self.alive = True


def circle_rect_hit(cx, cy, r, b):
    """Closest-point circle vs AABB test. Returns (hit, normal)."""
    nx = min(max(cx, b.x), b.x + b.w)
    ny = min(max(cy, b.y), b.y + b.h)
    dx, dy = cx - nx, cy - ny
    if dx * dx + dy * dy > r * r:
        return False, (0.0, 0.0)
    n = math.hypot(dx, dy)
    return True, (dx / n, dy / n) if n > 1e-5 else (0.0, -1.0)  # inside -> push up


def resolve_collisions(bird, pigs, blocks):
    """Move-responses for one flying bird. Returns event names for sounds/score."""
    events = []
    if not bird.launched or bird.done:
        return events
    speed = math.hypot(bird.vel[0], bird.vel[1])

    for pig in pigs:                                   # circle-circle
        if not pig.alive:
            continue
        dx, dy = bird.pos[0] - pig.x, bird.pos[1] - pig.y
        rr = bird.radius + pig.r
        if dx * dx + dy * dy <= rr * rr and speed > PIG_KILL_SPEED:
            pig.alive = False
            bird.vel[0] *= 0.82                        # bird plows through a bit
            bird.vel[1] *= 0.82
            events.append("pig")

    for block in blocks:                               # circle vs AABB
        if block.hp <= 0:
            continue
        hit, normal = circle_rect_hit(bird.pos[0], bird.pos[1], bird.radius, block)
        if not hit:
            continue
        dot = bird.vel[0] * normal[0] + bird.vel[1] * normal[1]
        if dot < 0:                                    # reflect if moving into it
            e = 0.45
            bird.vel[0] -= (1 + e) * dot * normal[0]
            bird.vel[1] -= (1 + e) * dot * normal[1]
        dmg = (speed - BLOCK_MIN_SPEED) * MATERIALS[block.material]["tough"]
        if dmg > 0:
            block.hp -= dmg
            events.append("break" if block.hp <= 0 else "block")
    return events
