"""Draw the D5.11 window and open book in a 1024-unit square. No asset downloads."""

import io
import math
import struct

from PIL import Image, ImageDraw

# PNG icon representations in an ICNS container, including Retina variants.
SLOTS = {
    b"icp4": 16,
    b"icp5": 32,
    b"icp6": 64,
    b"ic07": 128,
    b"ic08": 256,
    b"ic09": 512,
    b"ic10": 1024,
    b"ic11": 32,
    b"ic12": 64,
    b"ic13": 256,
    b"ic14": 512,
}


def dusk():
    image = Image.new("RGBA", (1024, 1024))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((100, 100, 923, 923), 185, "#111a31", outline="#37405c", width=6)
    pen.rounded_rectangle((127, 127, 896, 896), 160, outline="#836e59", width=3)
    gold, moon = "#ecc68e", "#fff2cc"
    pen.pieslice((249, 178, 775, 704), 180, 360, fill=gold)
    pen.rectangle((249, 440, 775, 644), fill=gold)
    # Arch ends just above the book.
    for y in range(200, 651):
        dx = round(math.sqrt(241**2 - min(441 - y, 241) ** 2)) if y < 441 else 241
        t = (y - 200) / 450
        color = tuple(
            round(a + (b - a) * t**1.6) for a, b in zip((26, 45, 84), (251, 178, 133), strict=True)
        )
        pen.line((512 - dx, y, 512 + dx, y), color)
    for y in range(274, 433):
        dx = round(math.sqrt(80**2 - (y - 353) ** 2))
        end = 568 - round(math.sqrt(75**2 - (y - 323) ** 2)) if y <= 398 else 700
        if 519 - dx < end:
            pen.line((519 - dx, y, min(end, 519 + dx), y), moon)
        if y <= 398 and 1136 - end < 519 + dx:
            pen.line((1136 - end, y, 519 + dx, y), moon)
    for x, y, r in [(388, 418, 29), (623, 459, 20), (620, 332, 14), (466, 510, 13)]:
        pen.polygon(
            [
                (x, y - r),
                (x + 4, y - 5),
                (x + r, y),
                (x + 4, y + 5),
                (x, y + r),
                (x - 4, y + 5),
                (x - r, y),
                (x - 4, y - 5),
            ],
            moon,
        )
    pen.polygon([(271, 522), (406, 581), (602, 529), (753, 581), (753, 665), (271, 665)], "#8b7080")
    pen.polygon([(271, 623), (473, 556), (660, 624), (753, 566), (753, 664), (271, 664)], "#4a4965")
    pen.polygon([(271, 603), (541, 686), (753, 596), (753, 703), (271, 703)], "#232d4b")
    for side in (-1, 1):

        def leaf(points, fill, side=side):
            pen.polygon([(512 + side * x, y) for x, y in points], fill)

        leaf(
            [
                (0, 720),
                (92, 662),
                (196, 634),
                (302, 622),
                (323, 738),
                (222, 743),
                (118, 761),
                (0, 821),
            ],
            gold,
        )
        leaf(
            [
                (0, 684),
                (98, 625),
                (183, 606),
                (276, 589),
                (289, 713),
                (175, 725),
                (83, 752),
                (0, 800),
            ],
            "#111a31",
        )
        leaf(
            [
                (12, 696),
                (97, 647),
                (182, 620),
                (261, 611),
                (273, 697),
                (157, 717),
                (73, 744),
                (12, 779),
            ],
            "#fff4d9",
        )
    return image


def chunk(tag, data):
    return tag + struct.pack(">I", len(data) + 8) + data


def icns():
    drawing = dusk()
    images = {}
    for size in set(SLOTS.values()):
        stream = io.BytesIO()
        drawing.resize((size, size), Image.Resampling.LANCZOS).save(stream, format="PNG")
        images[size] = stream.getvalue()
    return chunk(b"icns", b"".join(chunk(tag, images[size]) for tag, size in SLOTS.items()))
