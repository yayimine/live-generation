"""Render an arena-only PNG from replay data, including old and synthetic replays."""
import struct
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
WIDTH, HEIGHT = 480, 272


def render_arena(run):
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

    scale = 24
    cx, cy = WIDTH / 2, HEIGHT / 2
    for x in range(-9, 10):
        rect(cx + x * scale, cy - 5 * scale, cx + x * scale + 1, cy + 5 * scale, (61, 79, 98))
    for y in range(-5, 6):
        rect(cx - 9 * scale, cy + y * scale, cx + 9 * scale, cy + y * scale + 1, (61, 79, 98))

    def square(point, size, color):
        x, y, radius = cx + point["x"] * scale, cy - point["y"] * scale, size * scale / 2
        rect(x - radius, y - radius, x + radius, y + radius, color)

    for obstacle in run["level"].get("obstacles") or []:
        square(obstacle, 1.4, (114, 132, 151))
    hit_indices = {hit["goal"] for hit in run["hits"]}
    for index, goal in enumerate(run["level"]["goals"]):
        if index not in hit_indices:
            square(goal, 0.68, (255, 204, 66))
    final = run.get("finalPosition") or {"x": 0, "y": 0}
    square(final, 0.64, (81, 221, 208))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    row_size = WIDTH * 3
    rows = b"".join(b"\0" + canvas[i:i + row_size] for i in range(0, len(canvas), row_size))
    return (PNG_SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
