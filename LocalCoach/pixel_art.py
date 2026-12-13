"""Seeded pixel art for Studio's live arena and replay images."""
import base64
import random

GOAL_CUE, WALL_CUE = 1, 2
PALETTES = (
    (0x182735, 0x203444, 0x30495A, 0x46576B, 0x8598A6),
    (0x242236, 0x302942, 0x47375A, 0x584962, 0x9B829C),
    (0x172D2B, 0x213A32, 0x315143, 0x4D6359, 0x91A291),
)
SIZE = 32


def generated_tiles(art):
    if not isinstance(art, dict):
        return None
    try:
        tiles = [base64.b64decode(art[name], validate=True) for name in ("patrol", "moss")]
    except (KeyError, TypeError, ValueError):
        return None
    return tiles if all(len(tile) == SIZE * SIZE * 4 for tile in tiles) else None


def cues(run):
    return (GOAL_CUE if run.get("nearMisses", 0) else 0) | (WALL_CUE if (run.get("blockedSeconds", 0) >= 0.6 or run.get("enemyHits", 0)) else 0)


def pixels(seed, style):
    floor, fleck, seam, wall, rim = PALETTES[seed % len(PALETTES)]
    sheets = [bytearray() for _ in range(6)]
    for row in range(SIZE):
        y = SIZE - 1 - row
        for x in range(SIZE):
            speckle = (x * 73 + y * 139 + (x ^ y) * 19 + seed) & 63 < 4
            edge = x <= 1 or x >= 30 or y <= 1 or y >= 30
            mortar = y in (10, 21) or x == (11 if y // 11 % 2 == 0 else 21)
            goal_edge = 0xFFF2AB if style & GOAL_CUE else 0x9F631C
            eye = 16 <= y <= 19 and (8 <= x <= 11 or 20 <= x <= 23)
            wing = 3 <= x <= 28 and 7 <= y <= 24 and (y <= 17 or 9 <= x <= 22)
            tuft = 4 <= y <= 24 and (13 <= x <= 18 or y <= 16 and (6 <= x <= 10 or 21 <= x <= 25))
            colors = (
                seam if x == 0 or y == 0 else fleck if speckle else floor,
                (0xDCE5E4 if style & WALL_CUE else rim) if edge
                else rim if y >= 26 else seam if y <= 5 or mortar else wall,
                goal_edge if edge else 0xFFE586 if y > 24 or x < 6
                else 0xD68B28 if y < 6 or x > 25 else 0xFFC647,
                0x133742 if edge or eye else 0xA0FFEE if y > 24 or x < 6
                else 0x278D99 if y < 6 or x > 25 else 0x54DFCE,
                (0xFFE9C2 if eye else 0xFF7464 if y >= 18 else 0xBF3B59 if y >= 10 else 0x681C3C)
                if wing else floor,
                (0x386251 if y < 10 else 0x56865D if y < 18 else 0x8BB774) if tuft else floor,
            )
            for sheet, rgb in zip(sheets, colors):
                sheet.extend(rgb.to_bytes(3, "big"))
    return sheets


def prepare_art(palette=None):
    seed = random.randrange(1, 2**31 - 3)
    if palette is not None:
        seed += (palette - seed) % len(PALETTES)
    return seed, [pixels(seed, style) for style in range(4)]
