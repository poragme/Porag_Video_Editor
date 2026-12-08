#!/usr/bin/env python3
"""Generate the built-in media library bundled with Porag Video Editor.

Creates, under <project>/library/:
  clips/   - 10 procedural 1080p sample clips (lavfi + Pillow art + zoompan)
  music/   - 8 synthesised chord-pad music loops (ffmpeg sine sources)
  images/  - the Pillow art stills used for the zoompan clips
  fonts/   - DejaVu + Liberation TTFs copied from the system

Everything is generated locally; no downloads, no third-party content.
"""
import math
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "library")
W, H = 1920, 1080


def run(cmd):
    print("+", " ".join(cmd[:6]), "...")
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)


# ---------------------------------------------------------------- stills
def art_sunset(path):
    img = Image.new("RGB", (W, H))
    px = img.load()
    top, mid, bot = (38, 24, 74), (214, 96, 77), (250, 178, 96)
    for y in range(H):
        t = y / H
        if t < 0.55:
            c = tuple(int(top[i] + (mid[i] - top[i]) * (t / 0.55)) for i in range(3))
        else:
            c = tuple(int(mid[i] + (bot[i] - mid[i]) * ((t - 0.55) / 0.45)) for i in range(3))
        for x in range(0, W, 4):
            for dx in range(4):
                px[x + dx, y] = c
    d = ImageDraw.Draw(img)
    d.ellipse([760, 330, 1160, 730], fill=(255, 214, 140))
    d.rectangle([0, 800, W, H], fill=(24, 18, 40))
    for bx, bh in [(120, 130), (340, 190), (1450, 150), (1680, 210), (900, 120)]:
        d.rectangle([bx, 800 - bh, bx + 130, 800], fill=(24, 18, 40))
    img.save(path)


def art_geo(path):
    img = Image.new("RGB", (W, H), (16, 20, 28))
    d = ImageDraw.Draw(img)
    cols = [(11, 122, 85), (46, 204, 143), (250, 178, 96), (90, 140, 250),
            (214, 96, 77)]
    for i in range(26):
        x = (i * 173) % (W - 200)
        y = (i * 291) % (H - 200)
        r = 40 + (i * 37) % 130
        c = cols[i % len(cols)]
        if i % 3 == 0:
            d.ellipse([x, y, x + r, y + r], outline=c, width=10)
        elif i % 3 == 1:
            d.rectangle([x, y, x + r, y + r * 0.7], outline=c, width=10)
        else:
            d.polygon([(x, y + r), (x + r / 2, y), (x + r, y + r)], outline=c, width=10)
    img.filter(ImageFilter.GaussianBlur(0.6)).save(path)


def art_waves(path):
    img = Image.new("RGB", (W, H), (10, 26, 44))
    d = ImageDraw.Draw(img)
    for k in range(9):
        base = 140 + k * 105
        pts = []
        for x in range(0, W + 40, 40):
            y = base + 58 * math.sin(x / 260.0 + k * 1.3)
            pts.append((x, y))
        col = (20 + k * 22, 90 + k * 14, 140 + k * 10)
        d.line(pts, fill=col, width=26)
    img.save(path)


def art_grid(path):
    img = Image.new("RGB", (W, H), (232, 234, 237))
    d = ImageDraw.Draw(img)
    for gx in range(0, W, 120):
        for gy in range(0, H, 120):
            if (gx // 120 + gy // 120) % 2 == 0:
                d.rectangle([gx, gy, gx + 120, gy + 120], fill=(205, 210, 218))
    d.ellipse([760, 300, 1160, 700], fill=(11, 122, 85))
    d.polygon([(920, 380), (920, 620), (1060, 500)], fill=(255, 255, 255))
    img.save(path)


def art_neon(path):
    img = Image.new("RGB", (W, H), (8, 8, 16))
    d = ImageDraw.Draw(img)
    for i in range(7):
        y = 120 + i * 130
        d.line([0, y, W, y - 200], fill=(30, 30, 60), width=3)
    for cx, cy, r, c in [(480, 340, 150, (255, 70, 160)), (980, 560, 190, (70, 220, 255)),
                         (1480, 320, 120, (140, 255, 170)), (760, 820, 100, (255, 200, 80))]:
        for wdt in (16, 8, 3):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=c, width=wdt)
    img.save(path)


def art_paper(path):
    img = Image.new("RGB", (W, H), (243, 238, 226))
    d = ImageDraw.Draw(img)
    for i in range(40):
        x = (i * 421) % W
        y = (i * 263) % H
        d.ellipse([x, y, x + 14, y + 14], fill=(214, 205, 180))
    d.rectangle([260, 240, 1660, 840], outline=(90, 80, 60), width=6)
    d.rectangle([300, 280, 1620, 800], outline=(160, 148, 120), width=2)
    img.save(path)


# ---------------------------------------------------------------- clips
def zoompan(src_png, out_mp4, mode):
    if mode == "in":
        z = "min(zoom+0.0012,1.28)"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif mode == "out":
        z = "if(eq(on,1),1.28,max(zoom-0.0012,1.0))"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif mode == "right":
        z = "1.18"
        x = "(iw-iw/zoom)*on/240"
        y = "ih/2-(ih/zoom/2)"
    else:  # up
        z = "1.18"
        x = "iw/2-(iw/zoom/2)"
        y = "(ih-ih/zoom)*(1-on/240)"
    vf = f"zoompan=z='{z}':x='{x}':y='{y}':d=240:s={W}x{H}:fps=30"
    run(["ffmpeg", "-y", "-loop", "1", "-i", src_png, "-vf", vf,
         "-t", "8", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p",
         "-an", out_mp4])


def lavfi_clip(expr, out_mp4, extra=None):
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", expr, "-t", "8",
           "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-an"]
    if extra:
        cmd += extra
    cmd.append(out_mp4)
    run(cmd)


def build_clips(imgdir, clipdir):
    stills = {
        "sunset-city.png": art_sunset,
        "geometric-pop.png": art_geo,
        "ocean-waves.png": art_waves,
        "studio-grid.png": art_grid,
        "neon-circles.png": art_neon,
        "paper-frame.png": art_paper,
    }
    for name, fn in stills.items():
        p = os.path.join(imgdir, name)
        if not os.path.exists(p):
            fn(p)
    plan = [
        ("01-sunset-zoom-in.mp4", "sunset-city.png", "in"),
        ("02-geo-pan-right.mp4", "geometric-pop.png", "right"),
        ("03-waves-rise.mp4", "ocean-waves.png", "up"),
        ("04-studio-zoom-out.mp4", "studio-grid.png", "out"),
        ("05-neon-zoom-in.mp4", "neon-circles.png", "in"),
        ("06-paper-pan.mp4", "paper-frame.png", "right"),
    ]
    for out, src, mode in plan:
        dst = os.path.join(clipdir, out)
        if not os.path.exists(dst):
            zoompan(os.path.join(imgdir, src), dst, mode)
    lavfi = [
        ("07-aurora-gradients.mp4",
         f"gradients=s={W}x{H}:c0=0x0B3D2E:c1=0x2ECC8F:c2=0x0A84FF:c3=0x10243E:r=30"),
        ("08-warm-gradients.mp4",
         f"gradients=s={W}x{H}:c0=0x3E1024:c1=0xD6604D:c2=0xFAB260:c3=0x241038:r=30"),
        ("09-colour-bars.mp4", f"testsrc2=s={W}x{H}:r=30"),
        ("10-fractal-zoom.mp4", "mandelbrot=size=960x540:r=30"),
    ]
    for out, expr in lavfi:
        dst = os.path.join(clipdir, out)
        if os.path.exists(dst):
            continue
        if "mandelbrot" in expr:
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", expr, "-t", "8",
                 "-vf", f"scale={W}:{H}:flags=lanczos", "-c:v", "libx264",
                 "-crf", "19", "-pix_fmt", "yuv420p", "-an", dst])
        else:
            lavfi_clip(expr, dst)


# ---------------------------------------------------------------- music
NOTE = {"C": 261.63, "D": 293.66, "E": 329.63, "F": 349.23, "G": 392.00,
        "A": 440.00, "B": 493.88, "C5": 523.25, "E5": 659.25, "G5": 783.99,
        "A3": 220.00, "F3": 174.61, "G3": 196.00, "E3": 164.81,
        "D3": 146.83, "B3": 246.94, "Bb3": 233.08}

LOOPS = [
    # name, chords (each 4 s), wave richness
    ("01-calm-morning.mp3", [["C", "E", "G"], ["A3", "C", "E"], ["F3", "A3", "C"], ["G3", "B3", "D"]]),
    ("02-bright-day.mp3", [["C", "E", "G"], ["G3", "B3", "D"], ["A3", "C", "E"], ["F3", "A3", "C"]]),
    ("03-dreamy-pad.mp3", [["A3", "C", "E"], ["F3", "A3", "C"], ["C", "E", "G"], ["G3", "B3", "D"]]),
    ("04-ocean-mood.mp3", [["E3", "G3", "B3"], ["C", "E", "G"], ["G3", "B3", "D"], ["D3", "F3", "A3"]]),
    ("05-sunset-chords.mp3", [["F3", "A3", "C"], ["C", "E", "G"], ["D3", "F3", "A3"], ["Bb3", "D3", "F3"]]),
    ("06-focus-flow.mp3", [["D3", "F3", "A3"], ["Bb3", "D3", "F3"], ["F3", "A3", "C"], ["C", "E", "G"]]),
    ("07-happy-steps.mp3", [["C", "E", "G"], ["F3", "A3", "C"], ["G3", "B3", "D"], ["C", "E", "G"]]),
    ("08-night-drive.mp3", [["A3", "C", "E"], ["E3", "G3", "B3"], ["F3", "A3", "C"], ["G3", "B3", "D"]]),
]


def build_music(musdir):
    for name, chords in LOOPS:
        dst = os.path.join(musdir, name)
        if os.path.exists(dst):
            continue
        cmd = ["ffmpeg", "-y"]
        for chord in chords:
            for note in chord:
                cmd += ["-f", "lavfi", "-i", f"sine=frequency={NOTE[note]}:duration=4"]
                cmd += ["-f", "lavfi", "-i", f"sine=frequency={NOTE[note] * 2}:duration=4"]
        n = len(chords) * 6
        # group each chord's 6 sines -> chord segments, then concat with fades
        parts = []
        for ci in range(len(chords)):
            idx = [ci * 6 + j for j in range(6)]
            labels = "".join(f"[{i}:a]" for i in idx)
            parts.append(
                f"{labels}amix=inputs=6:weights='1 1 1 0.25 0.25 0.25':normalize=0,"
                f"lowpass=f=2400,afade=t=in:st=0:d=0.4,afade=t=out:st=3.6:d=0.4[ch{ci}]")
        concat_in = "".join(f"[ch{ci}]" for ci in range(len(chords)))
        fc = ";".join(parts) + f";{concat_in}concat=n={len(chords)}:v=0:a=1," \
             "loudnorm=I=-18:TP=-2:LRA=11,alimiter=limit=0.8[out]"
        cmd += ["-filter_complex", fc, "-map", "[out]", "-t", "16",
                "-c:a", "libmp3lame", "-q:a", "3", dst]
        run(cmd)


def build_fonts(fontdir):
    srcs = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    ]
    for s in srcs:
        if os.path.exists(s):
            shutil.copy(s, os.path.join(fontdir, os.path.basename(s)))


def main():
    clipdir = os.path.join(LIB, "clips")
    musdir = os.path.join(LIB, "music")
    imgdir = os.path.join(LIB, "images")
    fontdir = os.path.join(LIB, "fonts")
    for d in (clipdir, musdir, imgdir, fontdir):
        os.makedirs(d, exist_ok=True)
    build_clips(imgdir, clipdir)
    build_music(musdir)
    build_fonts(fontdir)
    total = 0
    for base, _dirs, files in os.walk(LIB):
        for f in files:
            total += os.path.getsize(os.path.join(base, f))
    print(f"library done: {total/1e6:.1f} MB in {LIB}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
