"""
assetgen.py -- builds every sprite/texture the game needs, once, into assets/.

Priority order per asset:
  1. A real photo file the user dropped into assets/ (target look = photoreal).
  2. Auto-cut from the provided birds.webp (three real birds: Red Cardinal,
     Blue Jay, Yellow Finch) with feathered alpha masks.
  3. Procedural photo-style placeholder generated with numpy/cv2 (fallback).

Everything is cached on disk, so this runs once, not per game launch.
"""
import os
import numpy as np
import cv2

ROOT = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(ROOT, "assets")
SPRITES = os.path.join(ASSETS, "sprites")
TEXTURES = os.path.join(ASSETS, "textures")

# Crop boxes (x0, y0, x1, y1) for the three birds in birds.webp (1024x559).
BIRD_CROPS = {
    "cardinal": (70, 10, 436, 438),
    "bluejay":  (440, 108, 798, 472),
    "finch":    (752, 205, 968, 458),
}


def _find(name):
    """Look for a provided source image in assets/ first, then project root."""
    for d in (ASSETS, ROOT):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return None


def _read(path):
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if img is not None and img.ndim == 3 and img.shape[2] == 4:
        # Flatten any alpha onto white so downstream ops are consistent.
        a = img[:, :, 3:4].astype(np.float32) / 255.0
        img = (img[:, :, :3] * a + 255 * (1 - a)).astype(np.uint8)
    return img


def _save(path, img):
    cv2.imwrite(path, img)
    print(f"  made {os.path.relpath(path, ROOT)}")


def _trim(img):
    """Tight-crop a BGRA image to its opaque bounding box."""
    a = img[:, :, 3]
    ys, xs = np.where(a > 8)
    if len(xs) == 0:
        return img
    return img[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _ellipse_cutout(img, cx_f, cy_f, ax_f, ay_f, feather=25):
    """Cut an img out with a feathered ellipse (photo-sticker look).

    cx/cy/ax/ay are fractions of width/height. Returns BGRA, trimmed.
    """
    h, w = img.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    cv2.ellipse(mask, (int(w * cx_f), int(h * cy_f)),
                (int(w * ax_f), int(h * ay_f)), 0, 0, 360, 255, -1)
    mask = cv2.GaussianBlur(mask, (feather | 1, feather | 1), 0)
    bgra = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    bgra[:, :, 3] = mask
    return _trim(bgra)


def build_birds():
    """Crop the three real birds out of assets/birds.webp -> sprite PNGs."""
    src = _read(_find("birds.webp"))
    if src is None:
        return False
    # (ellipse center x, center y, axis x, axis y) tuned per bird pose.
    fits = {"cardinal": (0.50, 0.50, 0.46, 0.50),
            "bluejay":  (0.50, 0.47, 0.46, 0.49),
            "finch":    (0.50, 0.50, 0.47, 0.51)}
    for name, (x0, y0, x1, y1) in BIRD_CROPS.items():
        out = os.path.join(SPRITES, f"bird_{name}.png")
        if os.path.exists(out):
            continue
        crop = src[y0:y1, x0:x1]
        cx, cy, ax, ay = fits[name]
        # Nudge ellipses upward: the branch runs under the birds' feet.
        _save(out, _ellipse_cutout(crop, cx, cy, ax, ay))
    return True


def build_pig():
    """Procedural realistic-ish green pig (fallback until a photo cutout is added)."""
    out = os.path.join(SPRITES, "pig.png")
    if os.path.exists(out):
        return
    w = h = 112
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # Shaded body: radial gradient from a light top-left to dark rim + skin noise.
    d = np.sqrt(((xx - w * 0.48) / (w * 0.40)) ** 2 + ((yy - h * 0.58) / (h * 0.36)) ** 2)
    shade = np.clip(1.0 - 0.55 * d, 0, 1)
    rng = np.random.default_rng(7)
    noise = cv2.GaussianBlur(rng.normal(0, 9, (h, w)).astype(np.float32), (3, 3), 0)
    body_bgr = np.array([96.0, 168.0, 110.0])            # piggy green (BGR)
    img = np.clip(body_bgr[None, None, :] * (0.75 + 0.35 * shade)[:, :, None]
                  + noise[:, :, None], 0, 255).astype(np.uint8)
    alpha = np.zeros((h, w), np.uint8)
    cv2.ellipse(alpha, (w // 2, int(h * 0.58)), (w // 2 - 4, h // 2 - 6), 0, 0, 360, 255, -1)
    # Ears.
    for ex, ang in ((w // 2 - 28, 35), (w // 2 + 28, -35)):
        cv2.ellipse(alpha, (ex, int(h * 0.16)), (13, 9), ang, 0, 360, 255, -1)
        cv2.ellipse(img, (ex, int(h * 0.16)), (13, 9), ang, 0, 360, (70, 130, 85), -1)
    # Snout + nostrils.
    cv2.ellipse(img, (w // 2, int(h * 0.70)), (19, 13), 0, 0, 360, (150, 205, 130), -1)
    cv2.ellipse(img, (w // 2, int(h * 0.70)), (19, 13), 0, 0, 360, (60, 110, 75), 2)
    for dx in (-7, 7):
        cv2.ellipse(img, (w // 2 + dx, int(h * 0.70)), (4, 6), 0, 0, 360, (40, 70, 50), -1)
    # Eyes with highlights.
    for dx in (-18, 18):
        cv2.circle(img, (w // 2 + dx, int(h * 0.46)), 9, (245, 245, 245), -1)
        cv2.circle(img, (w // 2 + dx + 2, int(h * 0.46) + 2), 4, (30, 30, 30), -1)
        cv2.circle(img, (w // 2 + dx, int(h * 0.44)), 2, (255, 255, 255), -1)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    bgra = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    bgra[:, :, 3] = cv2.GaussianBlur(alpha, (3, 3), 0)
    _save(out, _trim(bgra))


def _noise_layers(h, w, seed, scales=(2, 5, 11)):
    """Multi-scale blurred random noise -> cheap fractal look."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    for s in scales:
        n = rng.normal(0, 1, (h // s + 2, w // s + 2)).astype(np.float32)
        out += cv2.resize(n, (w, h)) * (1.0 / len(scales))
    return out


def build_textures():
    """Photo-style wood / stone / glass block textures (procedural fallback)."""
    out = os.path.join(TEXTURES, "wood.png")
    if not os.path.exists(out):
        h = w = 160
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        # Warped horizontal grain rings.
        warp = 14 * _noise_layers(h, w, 3, (3, 7)) * 40
        grain = np.sin(yy * 0.55 + warp + 6 * np.sin(xx * 0.04))
        v = 118 + 42 * grain + 14 * _noise_layers(h, w, 4, (1, 3))
        img = np.stack([np.clip(v * 0.52, 0, 255),      # B
                        np.clip(v * 0.78, 0, 255),      # G
                        np.clip(v * 1.08, 0, 255)], 2).astype(np.uint8)  # R (warm brown)
        _save(out, cv2.GaussianBlur(img, (3, 3), 0))

    out = os.path.join(TEXTURES, "stone.png")
    if not os.path.exists(out):
        h = w = 160
        v = 112 + 38 * _noise_layers(h, w, 11) + 10 * _noise_layers(h, w, 12, (1, 2))
        img = np.stack([v + 6, v + 4, v], 2).astype(np.uint8)  # neutral grey
        # A few dark cracks.
        rng = np.random.default_rng(5)
        for _ in range(6):
            p = (rng.integers(0, w), rng.integers(0, h))
            pts = [(int(p[0] + rng.integers(-30, 30)), int(p[1] + rng.integers(-30, 30)))
                   for _ in range(4)]
            cv2.polylines(img, [np.array(pts)], False, (60, 60, 62), 1)
        _save(out, cv2.GaussianBlur(img, (3, 3), 0))

    out = os.path.join(TEXTURES, "glass.png")
    if not os.path.exists(out):
        h = w = 160
        img = np.zeros((h, w, 4), np.uint8)
        img[:, :, :3] = (185, 215, 230)                  # pale blue glass
        img[:, :, 3] = 130
        # Diagonal light streaks + bright frame.
        for k in range(-w, h + w, 48):
            cv2.line(img, (k, 0), (k + h, h), (255, 255, 255, 150), 3)
        cv2.rectangle(img, (0, 0), (w - 1, h - 1), (255, 255, 255, 190), 4)
        _save(out, img)


def build_background():
    """1280x720 backdrop: use the provided sky_background.png when present."""
    out = os.path.join(ASSETS, "background.png")
    if os.path.exists(out):
        return
    src = _read(_find("sky_background.png"))
    if src is not None:
        _save(out, cv2.resize(src, (1280, 720), interpolation=cv2.INTER_AREA))
        return
    # Fallback: gradient sky, soft clouds, sun, grassy ground.
    h, w = 720, 1280
    yy = np.linspace(0, 1, h)[:, None]
    top, bot = np.array([120, 190, 250]), np.array([190, 230, 255])  # BGR sky
    grad = (top * (1 - yy) + bot * yy).astype(np.uint8)             # (h, 3)
    img = np.repeat(grad[:, None, :], w, axis=1)                    # (h, w, 3)
    cv2.circle(img, (300, 130), 55, (90, 200, 255), -1)
    cv2.circle(img, (300, 130), 75, (120, 220, 255), 5)
    cloud = np.zeros((h, w), np.float32)
    rng = np.random.default_rng(2)
    for cx, cy, r in [(700, 120, 60), (780, 130, 45), (950, 90, 55), (1050, 200, 40),
                      (180, 240, 50), (480, 210, 38)]:
        cv2.circle(cloud, (cx, cy), r, 1.0, -1)
    cloud = cv2.GaussianBlur(cloud, (61, 61), 0)[:, :, None]
    img = (img * (1 - cloud) + np.array([250, 250, 250]) * cloud).astype(np.uint8)
    img[h // 2 + 60:, :] = np.linspace([80, 160, 90], [60, 130, 70], (h // 2 - 60))[:, None, :]
    _save(out, img)


def ensure_assets():
    """Generate everything that is missing. Cheap and idempotent."""
    for d in (SPRITES, TEXTURES):
        os.makedirs(d, exist_ok=True)
    if not build_birds():                       # webp missing -> simple photo-ish blobs
        for name in BIRD_CROPS:
            out = os.path.join(SPRITES, f"bird_{name}.png")
            if os.path.exists(out):
                continue
            img = np.full((80, 80, 3), (90, 90, 95), np.uint8)
            cv2.circle(img, (40, 40), 30, {"cardinal": (40, 40, 200),
                                           "bluejay": (200, 130, 60),
                                           "finch": (40, 200, 230)}[name], -1)
            bgra = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
            bgra[:, :, 3] = 255
            _save(out, bgra)
    build_pig()
    build_textures()
    build_background()


if __name__ == "__main__":
    ensure_assets()
    print("assets ready")
