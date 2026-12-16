"""levels.py -- 3 level layouts (birds, pigs, blocks).

Authored with center-x / bottom-y helpers so structures sit on surfaces.
Coordinates are in the 1280x720 window; ground line = physics.GROUND_Y.
"""
from physics import GROUND_Y, Block, Pig

SLING = (200, 468)     # slingshot pouch anchor (fork tips)
PIG_R = 20


def box(cx, bottom, w, h, material):
    """Block placed by center-x + bottom-y (what it stands on)."""
    return Block(cx - w / 2, bottom - h, w, h, material)


def pig(cx, bottom):
    """Pig standing on `bottom`."""
    return Pig(cx, bottom - PIG_R, PIG_R)


def level1():
    g = GROUND_Y
    return {
        "birds": ["cardinal", "bluejay", "finch"],
        "blocks": [
            box(830, g, 26, 120, "wood"), box(950, g, 26, 120, "wood"),
            box(890, g - 120, 170, 24, "wood"),      # lintel
            box(890, g - 144, 56, 24, "glass"),      # glass roof
        ],
        "pigs": [pig(890, g), pig(890, g - 168)],
    }


def level2():
    g = GROUND_Y
    return {
        "birds": ["bluejay", "cardinal", "finch"],
        "blocks": [
            box(840, g, 26, 150, "stone"), box(970, g, 26, 150, "stone"),
            box(905, g - 150, 190, 26, "stone"),     # stone floor
            box(870, g - 176, 26, 84, "glass"), box(940, g - 176, 26, 84, "glass"),
            box(905, g - 260, 140, 24, "wood"),      # roof
            box(1085, g, 24, 100, "wood"),           # side tower
            box(1085, g - 100, 96, 22, "stone"),
        ],
        "pigs": [pig(905, g - 176), pig(905, g - 284), pig(1085, g - 122)],
    }


def level3():
    g = GROUND_Y
    return {
        "birds": ["finch", "cardinal", "bluejay"],
        "blocks": [
            box(760, g, 26, 170, "stone"),           # front wall
            box(900, g, 26, 140, "stone"), box(1010, g, 26, 140, "stone"),
            box(955, g - 140, 170, 26, "stone"),     # keep floor
            box(920, g - 166, 24, 70, "glass"), box(990, g - 166, 24, 70, "glass"),
            box(955, g - 236, 150, 24, "stone"),     # keep roof
            box(1120, g, 26, 190, "wood"), box(1180, g, 26, 190, "wood"),
            box(1150, g - 190, 110, 24, "wood"),     # tower platform
        ],
        "pigs": [pig(955, g - 166), pig(1150, g - 214),
                 pig(835, g), pig(955, g - 260)],
    }


LEVELS = [level1, level2, level3]
