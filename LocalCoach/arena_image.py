"""Render an arena-only PNG from replay data, including old and synthetic replays."""
import random
import struct
import zlib

from maze import map_walls, patrol_positions
from pixel_art import SIZE, generated_tiles, pixels

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
WIDTH, HEIGHT = 480, 272
SCALE = 24


def map_preview(level):
    palette = (level.get("design") or {}).get("palette", 0)
    level = dict(level, visualSeed=level.get("visualSeed") or 120 + palette)
    return render_arena({"level": level, "hits": []}, pixel_style=True)


def encode_png(width, height, canvas, channels=3):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    row_size = width * channels
    rows = b"".join(b"\0" + canvas[i:i + row_size] for i in range(0, len(canvas), row_size))
    header = struct.pack(">2I5B", width, height, 8, 6 if channels == 4 else 2, 0, 0, 0)
    return PNG_SIGNATURE + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def render_arena(run, *, pixel_style=False):
    canvas = bytearray(bytes((16, 28, 43)) * WIDTH * HEIGHT)

    def rect(left, top, right, bottom, color):
        left, top = max(0, round(left)), max(0, round(top))
        right, bottom = min(WIDTH, round(right)), min(HEIGHT, round(bottom))
        if right <= left:
            return
        stripe = bytes(color) * (right - left)
        for y in range(top, bottom):
            offset = (y * WIDTH + left) * 3
            canvas[offset:offset + len(stripe)] = stripe

    scale = SCALE
    cx, cy = WIDTH / 2, HEIGHT / 2
    level = run["level"]
    sheets = pixels(level["visualSeed"], level.get("visualStyle", 0)) if (
        pixel_style and level.get("visualSeed")) else None
    generated = generated_tiles(level.get("art")) if sheets and level.get("mazeSeed") else None

    def stamp(x, y, size, sheet, channels=3):
        left, top = round(x - size / 2), round(y - size / 2)
        for dy in range(size):
            if not 0 <= top + dy < HEIGHT:
                continue
            sy = dy * SIZE // size
            for dx in range(size):
                if not 0 <= left + dx < WIDTH:
                    continue
                sx = dx * SIZE // size
                source = (sy * SIZE + sx) * channels
                if channels == 4 and not sheet[source + 3]:
                    continue
                target = ((top + dy) * WIDTH + left + dx) * 3
                canvas[target:target + 3] = sheet[source:source + 3]

    if sheets:
        for x in range(-9, 9):
            for y in range(-5, 5):
                stamp(cx + (x + 0.5) * scale, cy + (y + 0.5) * scale, scale, sheets[0])
    else:
        for x in range(-9, 10):
            rect(cx + x * scale, cy - 5 * scale, cx + x * scale + 1, cy + 5 * scale, (61, 79, 98))
        for y in range(-5, 6):
            rect(cx - 9 * scale, cy + y * scale, cx + 9 * scale, cy + y * scale + 1, (61, 79, 98))

    def square(point, size, color, sprite):
        x, y, radius = cx + point["x"] * scale, cy - point["y"] * scale, size * scale / 2
        if sheets:
            stamp(x, y, round(size * scale), sheets[sprite])
        else:
            rect(x - radius, y - radius, x + radius, y + radius, color)

    if level.get("mazeSeed"):
        if generated:
            rng = random.Random(level["visualSeed"])
            for _ in range(24):
                x, y = rng.randrange(-16, 17) / 2, rng.randrange(-8, 9) / 2
                stamp(cx + x * scale, cy - y * scale, round(0.42 * scale), generated[1], 4)
        for x, y, w, h in map_walls(level):
            if sheets:
                left, top = round(cx + x*scale), round(cy - (y+h)*scale)
                right, bottom = round(cx + (x+w)*scale), round(cy-y*scale)
                for row in range(max(0, top), min(HEIGHT, bottom)):
                    v = (row-top) % scale * SIZE // scale
                    for col in range(max(0, left), min(WIDTH, right)):
                        u = (col-left) % scale * SIZE // scale
                        source = (v * SIZE + u) * 3
                        target = (row * WIDTH + col) * 3
                        canvas[target:target+3] = sheets[1][source:source+3]
            else:
                rect(cx + x * scale, cy - (y + h) * scale, cx + (x + w) * scale, cy - y * scale, (121, 145, 159))
        for x, y in patrol_positions(level, run.get("duration", 0)):
            if generated:
                stamp(cx + x * scale, cy - y * scale, round(0.74 * scale), generated[0], 4)
            else:
                square({"x": x, "y": y}, 0.74, (226, 91, 87), 4)

    for obstacle in level.get("obstacles") or []:
        square(obstacle, 1.4, (114, 132, 151), 1)
    hit_indices = {hit["goal"] for hit in run["hits"]}
    for index, goal in enumerate(level["goals"]):
        if index not in hit_indices:
            square(goal, 0.68, (255, 204, 66), 2)
    final = run.get("finalPosition") or {"x": 0, "y": 0}
    square(final, 0.64, (81, 221, 208), 3)

    return encode_png(WIDTH, HEIGHT, canvas)
