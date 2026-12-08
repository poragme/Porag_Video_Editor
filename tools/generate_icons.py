#!/usr/bin/env python3
"""Generate the simple geometric PNG icons used by Porag Video Editor (Qt).

Icons are drawn with Pillow: light shapes on a transparent background.
No emojis, no third-party branding.
"""
import os

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons")
S = 96  # canvas size (2x for retina)
FG = (232, 234, 237, 255)
ACCENT = (46, 204, 143, 255)
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def canvas():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def save(img, name):
    img.save(os.path.join(OUT, name + ".png"))


def icon_play():
    img, d = canvas()
    d.polygon([(34, 24), (34, 72), (74, 48)], fill=FG)
    save(img, "play")


def icon_pause():
    img, d = canvas()
    d.rounded_rectangle([30, 24, 44, 72], 3, fill=FG)
    d.rounded_rectangle([54, 24, 68, 72], 3, fill=FG)
    save(img, "pause")


def icon_stop():
    img, d = canvas()
    d.rounded_rectangle([28, 28, 68, 68], 4, fill=FG)
    save(img, "stop")


def icon_plus():
    img, d = canvas()
    d.rectangle([44, 24, 52, 72], fill=FG)
    d.rectangle([24, 44, 72, 52], fill=FG)
    save(img, "plus")


def icon_trash():
    img, d = canvas()
    d.rectangle([26, 30, 70, 38], fill=FG)          # lid
    d.rectangle([42, 20, 54, 30], fill=FG)          # handle
    d.polygon([(30, 38), (66, 38), (62, 76), (34, 76)], outline=FG, width=5)
    for x in (40, 48, 56):
        d.line([x, 46, x - 1, 68], fill=FG, width=4)
    save(img, "trash")


def _arrow(img, d, flip=False):
    # curved undo/redo arrow
    box = [24, 26, 72, 74]
    start, end = (200, 340) if not flip else (-20, 160)
    d.arc(box, start=start, end=end, fill=FG, width=7)
    if not flip:  # undo: arrowhead at left/top
        d.polygon([(20, 30), (38, 22), (36, 44)], fill=FG)
    else:         # redo
        d.polygon([(76, 30), (58, 22), (60, 44)], fill=FG)


def icon_undo():
    img, d = canvas()
    _arrow(img, d, flip=False)
    save(img, "undo")


def icon_redo():
    img, d = canvas()
    _arrow(img, d, flip=True)
    save(img, "redo")


def icon_split():
    img, d = canvas()
    # two film blocks separated by a cut line
    d.rounded_rectangle([14, 30, 42, 66], 4, outline=FG, width=5)
    d.rounded_rectangle([54, 30, 82, 66], 4, outline=FG, width=5)
    d.line([48, 18, 48, 78], fill=ACCENT, width=5)
    save(img, "split")


def icon_export():
    img, d = canvas()
    # tray
    d.line([22, 62, 22, 78, 74, 78, 74, 62], fill=FG, width=6)
    # arrow up
    d.line([48, 66, 48, 26], fill=ACCENT, width=7)
    d.polygon([(48, 14), (34, 32), (62, 32)], fill=ACCENT)
    save(img, "export")


def icon_folder():
    img, d = canvas()
    d.polygon([(16, 30), (40, 30), (46, 40), (80, 40), (80, 74), (16, 74)], fill=FG)
    d.rectangle([16, 24, 44, 32], fill=FG)
    save(img, "folder")


def icon_text():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONT_BOLD, 64)
    d.text((48, 48), "T", font=font, fill=FG, anchor="mm")
    save(img, "text")


def icon_music():
    img, d = canvas()
    d.ellipse([22, 58, 42, 74], fill=FG)
    d.ellipse([58, 52, 78, 68], fill=FG)
    d.rectangle([39, 26, 45, 66], fill=FG)
    d.rectangle([75, 20, 81, 60], fill=FG)
    d.polygon([(39, 26), (81, 20), (81, 34), (39, 40)], fill=FG)
    save(img, "music")


def icon_film():
    img, d = canvas()
    d.rounded_rectangle([18, 20, 78, 76], 5, outline=FG, width=5)
    for y in (28, 42, 56):
        d.rectangle([24, y, 31, y + 7], fill=FG)
        d.rectangle([65, y, 72, y + 7], fill=FG)
    save(img, "film")


def icon_image():
    img, d = canvas()
    d.rounded_rectangle([16, 22, 80, 74], 5, outline=FG, width=5)
    d.ellipse([28, 32, 42, 46], fill=ACCENT)
    d.polygon([(22, 68), (46, 48), (58, 60), (68, 52), (74, 68)], fill=FG)
    save(img, "image")


def icon_audio():
    img, d = canvas()
    d.polygon([(22, 40), (34, 40), (50, 26), (50, 70), (34, 56), (22, 56)], fill=FG)
    d.arc([52, 32, 78, 64], start=-60, end=60, fill=ACCENT, width=5)
    d.arc([58, 24, 90, 72], start=-60, end=60, fill=FG, width=5)
    save(img, "audio")


def icon_effects():
    img, d = canvas()
    # wand / sparkle: a star and a small star
    d.polygon([(44, 14), (50, 34), (70, 40), (50, 46), (44, 66), (38, 46),
               (18, 40), (38, 34)], fill=ACCENT)
    d.polygon([(70, 56), (73, 64), (81, 67), (73, 70), (70, 78), (67, 70),
               (59, 67), (67, 64)], fill=FG)
    save(img, "effects")


def icon_logo():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 6, 90, 90], 18, fill=(11, 122, 85, 255))
    d.polygon([(38, 30), (38, 66), (68, 48)], fill=(255, 255, 255, 255))
    save(img, "logo")


def main():
    os.makedirs(OUT, exist_ok=True)
    for fn in (icon_play, icon_pause, icon_stop, icon_plus, icon_trash,
               icon_undo, icon_redo, icon_split, icon_export, icon_folder,
               icon_text, icon_music, icon_film, icon_image, icon_audio,
               icon_effects, icon_logo):
        fn()
    print("icons written to", OUT)


if __name__ == "__main__":
    main()
