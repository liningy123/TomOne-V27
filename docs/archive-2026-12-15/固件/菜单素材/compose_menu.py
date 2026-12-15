#!/usr/bin/env python3
"""Compose 256x128 dual-eye boot menu from transparent cutouts.

Left cell = 小智 (Chinese label), right cell = MUSE (latin label, the Muse
firmware itself is English-only, so its cell never shows CJK glyphs).

Exports, next to this script:
  boot_menu_left.bin   cursor on 小智   (256*128 RGB565 LE, 65536 B)
  boot_menu_right.bin  cursor on MUSE
"""
import struct

from PIL import Image, ImageDraw, ImageFont

CUT = {
    "xiaozhi": "menu_preview/clean_xiaozhi_v2.png",
    "muse":    "menu_preview/clean_muse_v2.png",
}
BG = (0x12, 0x18, 0x2B)
ACCENT = (0x5C, 0xE1, 0xFF)
DIM = (0x33, 0x3D, 0x56)
TXT_ON = (0xFF, 0xFF, 0xFF)
TXT_OFF = (0x7E, 0x8B, 0xAA)
W, H, HALF = 256, 128, 128

# CJK faces for 小智, latin faces for MUSE.
CJK_FONTS = [
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 1),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
    ("/System/Library/Fonts/PingFang.ttc", 1),
]
LATIN_FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/SFNS.ttf",
]


def load_cjk(size):
    for path, idx in CJK_FONTS:
        try:
            return ImageFont.truetype(path, size, index=idx)
        except Exception:
            continue
    raise RuntimeError("no CJK font")


def load_latin(size):
    for path in LATIN_FONTS:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    raise RuntimeError("no latin font")


def prep(path, box):
    img = Image.open(path).convert("RGBA")
    bbox = img.getbbox()          # trim fully transparent padding
    if bbox:
        img = img.crop(bbox)
    # keep aspect, fit inside box
    w, h = img.size
    s = min(box / w, box / h)
    img = img.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    return img


def draw_label(d, x0, text, font):
    tb = d.textbbox((0, 0), text, font=font)
    tx = x0 + (HALF - (tb[2] - tb[0])) // 2
    return tx - tb[0], 96 - tb[1]


def render(cursor, art_h):
    canvas = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(canvas)
    cells = [
        (0, "小智", load_cjk(21), prep(CUT["xiaozhi"], art_h)),
        (1, "Muse", load_latin(20), prep(CUT["muse"], art_h)),
    ]
    # Round cursor ring (matches the round 128x128 eye), drawn first so
    # the character art never covers it.
    for idx in (0, 1):
        x0 = idx * HALF
        sel = idx == cursor
        d.ellipse([x0 + 2, 2, x0 + HALF - 3, H - 3],
                  outline=ACCENT if sel else DIM,
                  width=3 if sel else 1)
    d.line([(HALF, 10), (HALF, H - 10)], fill=(0x24, 0x2C, 0x42), width=1)
    for idx, label, font, img in cells:
        x0 = idx * HALF
        sel = idx == cursor
        ax = x0 + (HALF - img.width) // 2
        canvas.paste(img, (ax, 2), img)
        tx, ty = draw_label(d, x0, label, font)
        d.text((tx, ty), label, font=font, fill=TXT_ON if sel else TXT_OFF)
    return canvas


def to565_bin(img, path):
    """256x128 RGB565 little-endian, row-major — what the Sonix expects."""
    rgb = img.convert("RGB")
    assert rgb.size == (W, H), rgb.size
    buf = bytearray()
    px = rgb.load()
    for y in range(H):
        for x in range(W):
            r, g, b = px[x, y]
            buf += struct.pack("<H", ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3))
    with open(path, "wb") as fh:
        fh.write(buf)
    return len(buf)


if __name__ == "__main__":
    k = 3
    left, right = render(0, 88), render(1, 88)
    left.save("menu_preview/menu_256x128_cursor_left.png")
    right.save("menu_preview/menu_256x128_cursor_right.png")
    l_n = to565_bin(left, "menu_preview/boot_menu_left.bin")
    r_n = to565_bin(right, "menu_preview/boot_menu_right.bin")
    sheet = Image.new("RGB", (W * k * 2 + 40, H * k), (0x07, 0x0A, 0x12))
    sheet.paste(left.resize((W * k, H * k), Image.NEAREST), (0, 0))
    sheet.paste(right.resize((W * k, H * k), Image.NEAREST), (W * k + 40, 0))
    sheet.save("menu_preview/menu_preview_3x.png")
    print(f"ok  left={l_n}B right={r_n}B")