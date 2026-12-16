# assets/

The game auto-generates everything missing on first run (see `assetgen.py`),
so it works out of the box. To hit the full **photoreal** target, drop real
photo cutouts into these paths — they replace the generated ones automatically
(delete the generated file you want upgraded, then re-run).

## Sprites (`assets/sprites/`)

| File | Used for | Status | Good sources |
|---|---|---|---|
| `bird_cardinal.png` | Red bird | auto-cut from `birds.webp` (real cardinal photo) | Wikimedia Commons "Northern cardinal" PNG cutout, pngwing.com |
| `bird_bluejay.png` | Blue bird | auto-cut from `birds.webp` (real blue jay photo) | Wikimedia Commons "Blue jay" cutout |
| `bird_finch.png` | Yellow bird | auto-cut from `birds.webp` (real finch photo) | Wikimedia Commons "American goldfinch" cutout |
| `pig.png` | Pig | procedural placeholder | pngimg.com / freepik "real pig cutout" (green-tint a real pig photo, or a warthog photo) |

All sprites need transparent backgrounds (PNG with alpha), bird facing right.

## Textures (`assets/textures/`)

| File | Status | Good sources |
|---|---|---|
| `wood.png` | procedural grain placeholder | 3dtextures.me / ambientcg.com wood (Plank 01), textures.com |
| `stone.png` | procedural placeholder | ambientcg.com "Rock" / cobblestone photos |
| `glass.png` | procedural translucent placeholder | any window-glass photo at ~30% opacity |

Seamless tiles around 128–512 px look best; blocks tile/stretch the texture.

## Background

`assets/background.png` is generated from the provided `sky_background.png`
(1408x768 downscaled to 1280x720). Replace with any real sky + meadow photo
panorama at 1280x720 to go full photoreal (Unsplash: "blue sky cumulus
meadow").

## Sounds (optional, `assets/sounds/`)

`launch.wav`, `pig.wav`, `block.wav`, `break.wav`, `win.wav` — loaded only if
present, otherwise the game is silent. freesound.org (CC0) works well.
