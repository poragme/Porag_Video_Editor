#!/usr/bin/env python3
"""
Porag Video Editor 2.0 — a free, full-featured video editor for Linux.

Built with Qt (PySide6) and ffmpeg. Developed by Porag Apps.
Every feature is included and works: there is no premium version,
nothing is locked and there are no ads.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid

APP_NAME = "Porag Video Editor"
APP_VERSION = "2.0.0"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(APP_DIR, "icons")
LIBRARY_DIR = os.path.join(APP_DIR, "library")
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "porag-video-editor")
os.makedirs(CACHE_DIR, exist_ok=True)

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".mpg", ".mpeg"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS | IMAGE_EXTS


def find_binary(name):
    """Prefer a bundled static binary next to the app, else system PATH."""
    bundled = os.path.join(APP_DIR, "ffmpeg-static", name)
    if os.path.isfile(bundled) and os.access(bundled, os.X_OK):
        return bundled
    return shutil.which(name) or name


FFMPEG = find_binary("ffmpeg")
FFPROBE = find_binary("ffprobe")


def font_file():
    for cand in (os.path.join(LIBRARY_DIR, "fonts", "DejaVuSans-Bold.ttf"),
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.isfile(cand):
            return cand
    return None


def run_quiet(cmd, timeout=120):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=timeout)


def probe_media(path):
    """Return dict: kind, duration, width, height, has_audio."""
    info = {"path": path, "kind": "video", "duration": 0.0, "width": 0,
            "height": 0, "has_audio": False, "audio_channels": 0}
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTS:
        info["kind"] = "image"
        try:
            from PIL import Image
            with Image.open(path) as im:
                info["width"], info["height"] = im.size
        except Exception:
            pass
        info["duration"] = 3.0
        return info
    try:
        out = run_quiet([FFPROBE, "-v", "error", "-print_format", "json",
                         "-show_format", "-show_streams", path], timeout=30)
        data = json.loads(out.stdout.decode("utf-8", "replace") or "{}")
    except Exception:
        data = {}
    dur = 0.0
    try:
        dur = float(data.get("format", {}).get("duration", 0) or 0)
    except (TypeError, ValueError):
        dur = 0.0
    has_video = False
    for st in data.get("streams", []):
        if st.get("codec_type") == "video":
            has_video = True
            info["width"] = int(st.get("width", 0) or 0)
            info["height"] = int(st.get("height", 0) or 0)
            if dur <= 0:
                try:
                    dur = float(st.get("duration", 0) or 0)
                except (TypeError, ValueError):
                    pass
        elif st.get("codec_type") == "audio":
            info["has_audio"] = True
            if not info["audio_channels"]:
                info["audio_channels"] = int(st.get("channels", 0) or 0)
    info["duration"] = max(dur, 0.0)
    if ext in AUDIO_EXTS or not has_video:
        info["kind"] = "audio"
    else:
        info["kind"] = "video"
    return info


def _cache_key(*parts):
    h = hashlib.md5()
    for p in parts:
        h.update(str(p).encode())
        h.update(b"|")
    return h.hexdigest()


def grab_frame(path, t, width=320):
    """Extract one frame as a PNG in the cache; return its path or None."""
    key = _cache_key(path, os.path.getmtime(path) if os.path.exists(path) else 0,
                     round(t, 2), width)
    out = os.path.join(CACHE_DIR, f"frame_{key}.png")
    if os.path.isfile(out):
        return out
    try:
        r = run_quiet([FFMPEG, "-y", "-ss", f"{t:.2f}", "-i", path,
                       "-frames:v", "1", "-vf", f"scale={width}:-2", out],
                      timeout=60)
        if r.returncode == 0 and os.path.isfile(out):
            return out
    except Exception:
        pass
    return None


def waveform_png(path, width=1200, height=80):
    key = _cache_key("wave", path,
                     os.path.getmtime(path) if os.path.exists(path) else 0)
    out = os.path.join(CACHE_DIR, f"wave_{key}.png")
    if os.path.isfile(out):
        return out
    try:
        r = run_quiet([FFMPEG, "-y", "-i", path,
                       "-filter_complex",
                       f"showwavespic=s={width}x{height}:colors=0x2ECC8F",
                       "-frames:v", "1", out], timeout=120)
        if r.returncode == 0 and os.path.isfile(out):
            return out
    except Exception:
        pass
    return None


# --------------------------------------------------------------------------
# Project model (plain dicts so JSON save/load and undo snapshots are trivial)
# --------------------------------------------------------------------------

def new_clip(media):
    dur = media["duration"] if media["kind"] != "image" else 3.0
    return {
        "id": uuid.uuid4().hex[:10],
        "path": media["path"], "kind": media["kind"],
        "src_duration": media["duration"],
        "width": media.get("width", 0), "height": media.get("height", 0),
        "has_audio": media.get("has_audio", False),
        "audio_channels": media.get("audio_channels", 0),
        "tin": 0.0, "tout": round(dur, 3),
        "speed": 1.0, "volume": 1.0, "muted": False,
        "rotation": 0, "fit": "fit",
        "effect": "None", "bright": 0.0, "contrast": 1.0, "sat": 1.0,
        "hue": 0.0, "fade_in": 0.0, "fade_out": 0.0,
        "transition": "none", "transition_dur": 0.5,
    }


def new_text():
    return {
        "id": uuid.uuid4().hex[:10],
        "start": 0.0, "duration": 3.0, "text": "Text",
        "size": 54, "color": "#FFFFFF", "position": "bottom", "box": True,
    }


def new_project():
    return {"name": "Untitled Project", "clips": [], "texts": [],
            "music": None, "version": 2}


def clip_timeline_duration(clip):
    return max(0.05, (clip["tout"] - clip["tin"]) / clip["speed"])


def timeline_layout(project):
    """Return (starts, total): start time of each clip and total duration.

    The transition stored on clip i is the join between clip i and i+1 and
    overlaps the two clips by transition_dur seconds.
    """
    starts = []
    t = 0.0
    clips = project["clips"]
    for i, clip in enumerate(clips):
        starts.append(t)
        t += clip_timeline_duration(clip)
        if i < len(clips) - 1 and clip["transition"] != "none":
            t -= min(clip["transition_dur"],
                     clip_timeline_duration(clip) - 0.1,
                     clip_timeline_duration(clips[i + 1]) - 0.1)
    return starts, t


def fmt_time(sec):
    sec = max(0.0, float(sec))
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:05.2f}"


# --------------------------------------------------------------------------
# Render engine (ffmpeg)
# --------------------------------------------------------------------------

EFFECT_FILTERS = {
    "None": "",
    "Grayscale": "hue=s=0",
    "Sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131:0",
    "Vintage": "curves=r='0/0.11 0.5/0.49 1/0.93':g='0/0.08 0.5/0.52 1/0.9':b='0/0.16 0.5/0.45 1/0.85'",
    "Vivid": "eq=saturation=1.6:contrast=1.12",
    "Warm": "colortemperature=temperature=4200",
    "Cool": "colortemperature=temperature=8200",
    "Blur": "gblur=sigma=8",
    "Sharpen": "unsharp=5:5:1.2:5:5:0.0",
    "Vignette": "vignette=angle=PI/4",
    "Mirror": "hflip",
    "Invert": "negate",
}

XFADE_NAMES = {"fade": "fade", "dissolve": "dissolve"}


def _atempo_chain(speed):
    parts = []
    s = speed
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


def target_size(project, preset_size):
    if preset_size:
        return preset_size
    for clip in project["clips"]:
        if clip["kind"] == "video" and clip["width"] and clip["height"]:
            w, h = clip["width"], clip["height"]
            if clip["rotation"] in (90, 270):
                w, h = h, w
            return (w - w % 2, h - h % 2)
    return (1280, 720)


def build_filter_graph(project, size, tmpdir, fit_override=None):
    """Return (filter_complex_string, video_label, audio_label, total)."""
    W, H = size
    starts, total = timeline_layout(project)
    clips = project["clips"]
    fc = []
    vlabels, alabels, durs = [], [], []

    for i, clip in enumerate(clips):
        tl_dur = clip_timeline_duration(clip)
        durs.append(tl_dur)
        # ---- video chain
        chain = ["setpts=PTS-STARTPTS"]
        if clip["speed"] != 1.0:
            chain.append(f"setpts=PTS/{clip['speed']}")
        chain.append("fps=30")
        if clip["rotation"] == 90:
            chain.append("transpose=1")
        elif clip["rotation"] == 180:
            chain.append("hflip,vflip")
        elif clip["rotation"] == 270:
            chain.append("transpose=2")
        fit = fit_override or clip["fit"]
        src_label = f"[{i}:v]"
        if fit == "blur":
            fc.append(f"{src_label}{','.join(chain)},split[bgpre{i}][fgpre{i}]")
            fc.append(f"[bgpre{i}]scale={W}:{H}:force_original_aspect_ratio=increase,"
                      f"crop={W}:{H},gblur=sigma=40[bgs{i}]")
            fc.append(f"[fgpre{i}]scale={W}:{H}:force_original_aspect_ratio=decrease[fgs{i}]")
            cur = None
            fc.append(f"[bgs{i}][fgs{i}]overlay=(W-w)/2:(H-h)/2[sc{i}]")
            chain = []
            src_label = f"[sc{i}]"
        elif fit == "fill":
            chain.append(f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}")
        else:
            chain.append(f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
                         f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black")
        eff = EFFECT_FILTERS.get(clip["effect"], "")
        if eff:
            chain.append(eff)
        if (clip["bright"] != 0.0 or clip["contrast"] != 1.0 or clip["sat"] != 1.0):
            chain.append(f"eq=brightness={clip['bright']:.3f}:contrast={clip['contrast']:.3f}"
                         f":saturation={clip['sat']:.3f}")
        if clip["hue"] != 0.0:
            chain.append(f"hue=h={clip['hue']:.1f}")
        if clip["fade_in"] > 0:
            chain.append(f"fade=t=in:st=0:d={min(clip['fade_in'], tl_dur / 2):.3f}")
        if clip["fade_out"] > 0:
            fo = min(clip["fade_out"], tl_dur / 2)
            chain.append(f"fade=t=out:st={tl_dur - fo:.3f}:d={fo:.3f}")
        chain.append("format=yuv420p")
        chain.append("setsar=1")
        fc.append(f"{src_label}{','.join(chain)}[v{i}]")
        vlabels.append(f"[v{i}]")
        # ---- audio chain
        aidx = clip["_ainput"]
        achain = ["asetpts=PTS-STARTPTS"]
        if clip["speed"] != 1.0:
            achain.append(_atempo_chain(clip["speed"]))
        vol = 0.0 if clip["muted"] else clip["volume"]
        achain.append(f"volume={vol:.3f}")
        if clip.get("audio_channels") == 1:
            achain.append("pan=stereo|c0=c0|c1=c0")
        if clip["fade_in"] > 0:
            achain.append(f"afade=t=in:st=0:d={min(clip['fade_in'], tl_dur / 2):.3f}")
        if clip["fade_out"] > 0:
            fo = min(clip["fade_out"], tl_dur / 2)
            achain.append(f"afade=t=out:st={tl_dur - fo:.3f}:d={fo:.3f}")
        achain.append("aresample=44100")
        fc.append(f"[{aidx}:a]{','.join(achain)}[a{i}]")
        alabels.append(f"[a{i}]")

    # ---- combine
    if not clips:
        raise ValueError("Timeline is empty.")
    vcur, acur, cur_dur = vlabels[0], alabels[0], durs[0]
    for i in range(1, len(clips)):
        prev = clips[i - 1]
        d = 0.0
        if prev["transition"] != "none":
            d = max(0.05, min(prev["transition_dur"], cur_dur - 0.1,
                              durs[i] - 0.1))
        if d > 0:
            tr = XFADE_NAMES.get(prev["transition"], "fade")
            fc.append(f"{vcur}{vlabels[i]}xfade=transition={tr}:duration={d:.3f}"
                      f":offset={cur_dur - d:.3f}[vx{i}]")
            fc.append(f"{acur}{alabels[i]}acrossfade=d={d:.3f}[ax{i}]")
        else:
            fc.append(f"{vcur}{vlabels[i]}concat=n=2:v=1:a=0[vx{i}]")
            fc.append(f"{acur}{alabels[i]}concat=n=2:v=0:a=1[ax{i}]")
        vcur, acur = f"[vx{i}]", f"[ax{i}]"
        cur_dur = cur_dur + durs[i] - d

    # ---- text overlays (Pillow-rendered PNGs — works with any ffmpeg,
    # including static builds that lack the drawtext filter)
    vfinal = vcur
    text_pngs = project.get("_text_pngs") or []
    text_inputs = project.get("_text_inputs") or {}
    for j, txt in enumerate(project["texts"]):
        if not txt["text"].strip():
            continue
        if j >= len(text_pngs) or not text_pngs[j] or j not in text_inputs:
            continue
        fc.append(f"{vfinal}[{text_inputs[j]}:v]overlay=0:0:"
                  f"enable='between(t,{txt['start']:.3f},"
                  f"{txt['start'] + txt['duration']:.3f})'[vt{j}]")
        vfinal = f"[vt{j}]"

    # ---- music
    afinal = acur
    music = project.get("music")
    if music and os.path.isfile(music["path"]):
        midx = len(clips) + sum(1 for c in clips if not c["has_audio"])
        mchain = [f"atrim=0:{total:.3f}", "asetpts=PTS-STARTPTS",
                  f"volume={music['volume']:.3f}"]
        if music.get("audio_channels") == 1:
            mchain.append("pan=stereo|c0=c0|c1=c0")
        if music["fade_out"] > 0:
            fo = min(music["fade_out"], total / 2)
            mchain.append(f"afade=t=out:st={total - fo:.3f}:d={fo:.3f}")
        mchain.append("aresample=44100")
        fc.append(f"[{midx}:a]{','.join(mchain)}[amus]")
        fc.append(f"{acur}[amus]amix=inputs=2:duration=first:dropout_transition=0[amix]")
        afinal = "[amix]"
    return ";".join(fc), vfinal, afinal, total


def build_input_args(project):
    """Return ffmpeg input arguments; sets clip['_ainput'] as a side effect."""
    args = []
    # video inputs get indices 0..n-1 in order; silent sources and music
    # are appended afterwards.
    for i, clip in enumerate(project["clips"]):
        raw = clip["tout"] - clip["tin"]
        if clip["kind"] == "image":
            args += ["-loop", "1", "-t", f"{raw:.3f}", "-i", clip["path"]]
        else:
            args += ["-ss", f"{clip['tin']:.3f}", "-t", f"{raw:.3f}",
                     "-i", clip["path"]]
        if clip["has_audio"]:
            clip["_ainput"] = i
    idx = len(project["clips"])
    for clip in project["clips"]:
        if not clip["has_audio"]:
            raw = clip["tout"] - clip["tin"]
            args += ["-f", "lavfi", "-t", f"{raw:.3f}", "-i",
                     "anullsrc=r=44100:cl=stereo"]
            clip["_ainput"] = idx
            idx += 1
    music = project.get("music")
    if music and os.path.isfile(music["path"]):
        args += ["-stream_loop", "-1", "-i", music["path"]]
        idx += 1
    # text overlay PNGs come last
    _starts, total = timeline_layout(project)
    text_inputs = {}
    for j, png in enumerate(project.get("_text_pngs") or []):
        if png:
            args += ["-loop", "1", "-t", f"{total:.3f}", "-i", png]
            text_inputs[j] = idx
            idx += 1
    project["_text_inputs"] = text_inputs
    return args


def make_text_png(txt, width, height, out_path):
    """Render one text overlay to a transparent full-frame PNG (Pillow)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        font_path = font_file()
        size = max(10, int(txt["size"]))
        lines = txt["text"].split("\n")

        def load(sz):
            try:
                return ImageFont.truetype(font_path, sz)
            except Exception:
                return ImageFont.load_default()

        font = load(size)
        while size > 10:
            wmax = max(draw.textlength(ln, font=font) for ln in lines)
            if wmax <= width * 0.92:
                break
            size = int(size * 0.9)
            font = load(size)
        line_h = int(size * 1.25)
        text_h = line_h * len(lines)
        if txt["position"] == "top":
            y = int(height * 0.05)
        elif txt["position"] == "center":
            y = (height - text_h) // 2
        else:
            y = height - text_h - int(height * 0.05)
        hexv = txt["color"].lstrip("#")
        color = tuple(int(hexv[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
        for k, ln in enumerate(lines):
            tw = draw.textlength(ln, font=font)
            x = (width - tw) / 2
            ly = y + k * line_h
            if txt["box"]:
                draw.rounded_rectangle(
                    [x - 14, ly - 6, x + tw + 14, ly + line_h - 2],
                    radius=10, fill=(0, 0, 0, 140))
            draw.text((x, ly), ln, font=font, fill=color)
        img.save(out_path)
        return out_path
    except Exception:
        return None


def render_project(project, out_path, size=None, crf=20, fit_override=None,
                   progress_cb=None, proc_holder=None, gif=False):
    """Render the timeline with ffmpeg. Returns (ok, message)."""
    if not project["clips"]:
        return False, "The timeline is empty — add a clip first."
    size = target_size(project, size)
    tmpdir = tempfile.mkdtemp(prefix="porag_render_")
    try:
        # pre-render text overlays as PNGs (works on every ffmpeg build)
        project = dict(project)
        pngs = []
        for j, txt in enumerate(project["texts"]):
            if txt["text"].strip():
                pngs.append(make_text_png(
                    txt, size[0], size[1],
                    os.path.join(tmpdir, f"text_{j}.png")))
            else:
                pngs.append(None)
        project["_text_pngs"] = pngs
        inputs = build_input_args(project)  # assigns clip['_ainput'] first
        graph, vlabel, alabel, total = build_filter_graph(
            project, size, tmpdir, fit_override=fit_override)
        work_out = out_path
        if gif:
            work_out = os.path.join(tmpdir, "render.mp4")
        cmd = [FFMPEG, "-y"] + inputs + [
            "-filter_complex", graph,
            "-map", vlabel, "-map", alabel,
            "-c:v", "libx264", "-crf", str(crf), "-preset", "medium",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
            "-progress", "pipe:1", "-nostats", work_out]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        if proc_holder is not None:
            proc_holder.append(proc)
        total_us = max(1, int(total * 1_000_000))
        while True:
            line = proc.stdout.readline()
            if not line:
                break
            if progress_cb and line.startswith("out_time_us="):
                try:
                    done = int(line.split("=", 1)[1].strip())
                    progress_cb(min(100, int(done * 100 / total_us)))
                except ValueError:
                    pass
        err = proc.stderr.read() if proc.stderr else ""
        if proc.wait() != 0:
            tail = "\n".join((err or "").splitlines()[-6:])
            return False, f"ffmpeg failed:\n{tail}"
        if gif:
            pal = os.path.join(tmpdir, "pal.png")
            r1 = run_quiet([FFMPEG, "-y", "-i", work_out, "-vf",
                            "fps=15,scale=480:-1:flags=lanczos,palettegen",
                            pal], timeout=600)
            if r1.returncode != 0:
                return False, "GIF palette generation failed."
            r2 = run_quiet([FFMPEG, "-y", "-i", work_out, "-i", pal,
                            "-lavfi", "fps=15,scale=480:-1:flags=lanczos[x];"
                            "[x][1:v]paletteuse", out_path], timeout=600)
            if r2.returncode != 0:
                return False, "GIF encoding failed."
        if progress_cb:
            progress_cb(100)
        return True, out_path
    except Exception as exc:  # friendly failure, never a crash
        return False, f"Export failed: {exc}"
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# --------------------------------------------------------------------------
# Qt GUI
# --------------------------------------------------------------------------

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QSize, QRectF, QPointF
from PySide6.QtGui import (QAction, QColor, QFont, QIcon, QPainter, QPen,
                           QPixmap, QBrush)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFileDialog, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow,
                               QMenu, QMessageBox, QProgressBar, QPushButton,
                               QScrollArea, QSlider, QSpinBox, QSplitter,
                               QStackedWidget, QTabWidget, QVBoxLayout,
                               QWidget)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget
    HAS_MULTIMEDIA = True
except Exception:
    HAS_MULTIMEDIA = False

ACCENT = "#0B7A55"
ACCENT_LIGHT = "#2ECC8F"

QSS = """
* { font-family: "Liberation Sans", "DejaVu Sans", sans-serif; font-size: 13px; color: #E8EAED; }
QMainWindow, QDialog { background: #1B1D21; }
QWidget { background: transparent; }
QLabel { color: #E8EAED; }
QLabel#muted { color: #9AA0A6; }
QLabel#logoText { font-size: 16px; font-weight: bold; color: #FFFFFF; }
QFrame#panel, QWidget#panel { background: #232529; border: 1px solid #101114; border-radius: 8px; }
QPushButton { background: #2C2F36; border: 1px solid #3A3E46; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover { background: #363A42; }
QPushButton:pressed { background: #2A2D33; }
QPushButton:disabled { color: #6B7078; background: #26282D; }
QPushButton#accent { background: #0B7A55; border: 1px solid #0B7A55; color: white; font-weight: bold; padding: 8px 20px; }
QPushButton#accent:hover { background: #0E8F66; }
QPushButton#toolBtn { padding: 5px 7px; }
QToolTip { background: #2C2F36; color: #E8EAED; border: 1px solid #3A3E46; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background: #17181B; border: 1px solid #3A3E46; border-radius: 6px; padding: 5px 8px; selection-background-color: #0B7A55;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid #0B7A55; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView { background: #232529; border: 1px solid #3A3E46; selection-background-color: #0B7A55; }
QSlider::groove:horizontal { height: 5px; background: #3A3E46; border-radius: 2px; }
QSlider::handle:horizontal { background: #2ECC8F; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
QSlider::sub-page:horizontal { background: #0B7A55; border-radius: 2px; }
QListWidget { background: #17181B; border: 1px solid #2C2F36; border-radius: 8px; padding: 4px; outline: none; }
QListWidget::item { border-radius: 6px; padding: 4px; }
QListWidget::item:selected { background: rgba(11,122,85,0.45); }
QListWidget::item:hover { background: #26282D; }
QTabWidget::pane { border: 1px solid #101114; background: #232529; border-radius: 8px; }
QTabBar::tab { background: #1B1D21; padding: 7px 14px; border-top-left-radius: 8px; border-top-right-radius: 8px; color: #9AA0A6; }
QTabBar::tab:selected { background: #232529; color: #FFFFFF; font-weight: bold; }
QTabBar::tab:hover { color: #E8EAED; }
QScrollArea { border: none; background: #17181B; }
QScrollBar:horizontal { background: #1B1D21; height: 12px; border-radius: 6px; }
QScrollBar::handle:horizontal { background: #3A3E46; border-radius: 6px; min-width: 30px; }
QScrollBar:vertical { background: #1B1D21; width: 12px; border-radius: 6px; }
QScrollBar::handle:vertical { background: #3A3E46; border-radius: 6px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QSplitter::handle { background: #101114; }
QSplitter::handle:horizontal { width: 3px; }
QSplitter::handle:vertical { height: 3px; }
QProgressBar { background: #17181B; border: 1px solid #3A3E46; border-radius: 6px; height: 16px; text-align: center; }
QProgressBar::chunk { background: #0B7A55; border-radius: 5px; }
QGroupBox { border: 1px solid #2C2F36; border-radius: 8px; margin-top: 10px; padding-top: 8px; font-weight: bold; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #9AA0A6; }
QCheckBox { spacing: 7px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #3A3E46; background: #17181B; }
QCheckBox::indicator:checked { background: #0B7A55; border: 1px solid #0B7A55; }
QMenuBar { background: #232529; border-bottom: 1px solid #101114; }
QMenuBar::item:selected { background: #0B7A55; }
QMenu { background: #232529; border: 1px solid #3A3E46; }
QMenu::item:selected { background: #0B7A55; }
QStatusBar { background: #232529; color: #9AA0A6; }
"""


def app_icon(name):
    p = os.path.join(ICON_DIR, name + ".png")
    return QIcon(p) if os.path.isfile(p) else QIcon()


# --------------------------------------------------------------------------
# Timeline widget
# --------------------------------------------------------------------------

HEADER_W = 72
RULER_H = 24
VIDEO_H = 66
TEXT_H = 30
AUDIO_H = 44
TRACK_GAP = 4
VIDEO_Y = RULER_H + TRACK_GAP
TEXT_Y = VIDEO_Y + VIDEO_H + TRACK_GAP
AUDIO_Y = TEXT_Y + TEXT_H + TRACK_GAP
TOTAL_H = AUDIO_Y + AUDIO_H + 8


class TimelineWidget(QWidget):
    playhead_changed = Signal(float)
    selection_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.project = new_project()
        self.pps = 14.0
        self.playhead = 0.0
        self.selected = None          # ("clip"|"text"|"music", id)
        self.thumbs = {}              # clip id -> [QPixmap]
        self.wave = None              # QPixmap for music
        self._dragging = False
        self.setMinimumHeight(TOTAL_H)
        self.setMouseTracking(True)
        self._update_width()

    # -- data
    def set_project(self, project):
        self.project = project
        self._update_width()
        self.update()

    def _update_width(self):
        _s, total = timeline_layout(self.project)
        w = HEADER_W + int(total * self.pps) + 240
        self.setMinimumWidth(max(w, 900))
        self.resize(max(w, 900), TOTAL_H)

    def set_playhead(self, t, emit=False):
        _s, total = timeline_layout(self.project)
        self.playhead = max(0.0, min(t, max(total, 0.0)))
        self.update()
        if emit:
            self.playhead_changed.emit(self.playhead)

    def x_to_time(self, x):
        return max(0.0, (x - HEADER_W) / self.pps)

    def time_to_x(self, t):
        return HEADER_W + t * self.pps

    # -- painting
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W = self.width()
        p.fillRect(0, 0, W, TOTAL_H, QColor("#17181B"))
        starts, total = timeline_layout(self.project)
        font = QFont("Liberation Sans", 9)
        p.setFont(font)

        # track backgrounds + headers
        tracks = [(VIDEO_Y, VIDEO_H, "Video"), (TEXT_Y, TEXT_H, "Text"),
                  (AUDIO_Y, AUDIO_H, "Audio")]
        for y, h, label in tracks:
            p.fillRect(HEADER_W, y, W - HEADER_W, h, QColor("#1E2025"))
            p.fillRect(0, y, HEADER_W, h, QColor("#232529"))
            p.setPen(QColor("#9AA0A6"))
            p.drawText(10, y + h // 2 + 3, label)
        # ruler
        p.fillRect(0, 0, W, RULER_H, QColor("#232529"))
        step = next(s for s in (1, 2, 5, 10, 15, 30, 60, 120)
                    if s * self.pps >= 58)
        t = 0.0
        while t <= total + step:
            x = self.time_to_x(t)
            if x > W:
                break
            p.setPen(QColor("#3A3E46"))
            p.drawLine(int(x), RULER_H - 7, int(x), RULER_H)
            p.setPen(QColor("#9AA0A6"))
            p.drawText(int(x) + 3, RULER_H - 9, fmt_time(t)[:5])
            t += step
        p.setPen(QColor("#3A3E46"))
        p.drawText(10, RULER_H - 8, "Timeline")

        # clips
        for i, clip in enumerate(self.project["clips"]):
            x = self.time_to_x(starts[i])
            w = max(6, clip_timeline_duration(clip) * self.pps)
            rect = QRectF(x, VIDEO_Y + 3, w, VIDEO_H - 6)
            sel = self.selected == ("clip", clip["id"])
            p.setPen(QPen(QColor(ACCENT_LIGHT if sel else "#3A3E46"),
                          2 if sel else 1))
            p.setBrush(QBrush(QColor("#23405A")))
            p.drawRoundedRect(rect, 5, 5)
            thumbs = self.thumbs.get(clip["id"]) or []
            if thumbs:
                n = len(thumbs)
                tw = w / max(1, min(n, max(1, int(w // 46))))
                for k, pm in enumerate(thumbs):
                    if k * tw >= w - 4:
                        break
                    p.drawPixmap(QRectF(x + 2 + k * tw, VIDEO_Y + 5,
                                        min(tw - 2, w - 4), VIDEO_H - 24).toRect(),
                                 pm, pm.rect())
            p.setPen(QColor("#FFFFFF"))
            name = os.path.basename(clip["path"])
            label = p.fontMetrics().elidedText(
                f"{name}  ·  {clip_timeline_duration(clip):.1f}s",
                Qt.ElideRight, max(10, int(w) - 8))
            p.drawText(int(x) + 5, VIDEO_Y + VIDEO_H - 8, label)
            if clip["transition"] != "none" and i < len(self.project["clips"]) - 1:
                tw2 = clip["transition_dur"] * self.pps
                p.setBrush(QBrush(QColor(ACCENT)))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(QRectF(x + w - tw2 / 2, VIDEO_Y + 8, tw2, 14), 4, 4)
                p.setPen(QColor("#FFFFFF"))
                p.drawText(int(x + w - tw2 / 2) + 3, VIDEO_Y + 19, "fx")

        # texts
        for txt in self.project["texts"]:
            x = self.time_to_x(txt["start"])
            w = max(8, txt["duration"] * self.pps)
            rect = QRectF(x, TEXT_Y + 3, w, TEXT_H - 6)
            sel = self.selected == ("text", txt["id"])
            p.setPen(QPen(QColor(ACCENT_LIGHT if sel else "#3A3E46"),
                          2 if sel else 1))
            p.setBrush(QBrush(QColor("#3D3D5C")))
            p.drawRoundedRect(rect, 5, 5)
            p.setPen(QColor("#FFFFFF"))
            label = p.fontMetrics().elidedText(txt["text"], Qt.ElideRight,
                                               max(10, int(w) - 8))
            p.drawText(int(x) + 5, TEXT_Y + TEXT_H // 2 + 3, label)

        # music
        music = self.project.get("music")
        if music:
            x = self.time_to_x(0)
            w = max(10, min(music.get("duration", total), total) * self.pps) \
                if total > 0 else 10
            rect = QRectF(x, AUDIO_Y + 3, w, AUDIO_H - 6)
            sel = self.selected == ("music", "music")
            p.setPen(QPen(QColor(ACCENT_LIGHT if sel else "#3A3E46"),
                          2 if sel else 1))
            p.setBrush(QBrush(QColor("#22392E")))
            p.drawRoundedRect(rect, 5, 5)
            if self.wave is not None:
                p.drawPixmap(QRectF(x + 3, AUDIO_Y + 6, w - 6, AUDIO_H - 20).toRect(),
                             self.wave, self.wave.rect())
            p.setPen(QColor("#FFFFFF"))
            p.drawText(int(x) + 5, AUDIO_Y + AUDIO_H - 7,
                       os.path.basename(music["path"]))

        # playhead
        x = self.time_to_x(self.playhead)
        p.setPen(QPen(QColor(ACCENT_LIGHT), 2))
        p.drawLine(int(x), 0, int(x), TOTAL_H - 4)
        p.setBrush(QBrush(QColor(ACCENT_LIGHT)))
        p.setPen(Qt.NoPen)
        p.drawPolygon([QPointF(x - 6, 0), QPointF(x + 6, 0), QPointF(x, 10)])
        p.end()

    # -- mouse
    def mousePressEvent(self, event):
        x, y = event.position().x(), event.position().y()
        if x < HEADER_W:
            return
        if y <= RULER_H:
            self._dragging = True
            self.set_playhead(self.x_to_time(x), emit=True)
            return
        starts, _total = timeline_layout(self.project)
        if VIDEO_Y <= y <= VIDEO_Y + VIDEO_H:
            for i, clip in enumerate(self.project["clips"]):
                cx = self.time_to_x(starts[i])
                cw = clip_timeline_duration(clip) * self.pps
                if cx <= x <= cx + cw:
                    self.selected = ("clip", clip["id"])
                    self.selection_changed.emit()
                    self.update()
                    return
            self.selected = None
        elif TEXT_Y <= y <= TEXT_Y + TEXT_H:
            for txt in self.project["texts"]:
                cx = self.time_to_x(txt["start"])
                cw = txt["duration"] * self.pps
                if cx <= x <= cx + cw:
                    self.selected = ("text", txt["id"])
                    self.selection_changed.emit()
                    self.update()
                    return
            self.selected = None
        elif AUDIO_Y <= y <= AUDIO_Y + AUDIO_H and self.project.get("music"):
            self.selected = ("music", "music")
            self.selection_changed.emit()
            self.update()
            return
        self.selection_changed.emit()
        self.update()

    def mouseMoveEvent(self, event):
        if self._dragging:
            self.set_playhead(self.x_to_time(event.position().x()), emit=True)

    def mouseReleaseEvent(self, event):
        self._dragging = False


class RenderThread(QThread):
    progress = Signal(int)
    done = Signal(bool, str)

    def __init__(self, project, out_path, size=None, crf=20, fit_override=None,
                 gif=False, parent=None):
        super().__init__(parent)
        self.project = project
        self.out_path = out_path
        self.size = size
        self.crf = crf
        self.fit_override = fit_override
        self.gif = gif
        self.holder = []

    def run(self):
        ok, msg = render_project(self.project, self.out_path, size=self.size,
                                 crf=self.crf, fit_override=self.fit_override,
                                 progress_cb=self.progress.emit,
                                 proc_holder=self.holder, gif=self.gif)
        self.done.emit(ok, msg)

    def cancel(self):
        for proc in self.holder:
            try:
                proc.terminate()
            except Exception:
                pass


EXPORT_PRESETS = {
    "Original": None,
    "720p HD (1280x720)": (1280, 720),
    "1080p Full HD (1920x1080)": (1920, 1080),
    "Shorts 9:16 (1080x1920)": (1080, 1920),
    "Square 1:1 (1080x1080)": (1080, 1080),
    "GIF (480p)": "gif",
}
QUALITY_CRF = {"High": 18, "Balanced": 21, "Fast": 26}


class ExportDialog(QDialog):
    def __init__(self, window, parent=None):
        super().__init__(parent or window)
        self.window = window
        self.thread = None
        self.setWindowTitle("Export Video")
        self.setMinimumWidth(480)
        self.setStyleSheet(QSS)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.preset = QComboBox()
        self.preset.addItems(EXPORT_PRESETS.keys())
        self.preset.setCurrentText("1080p Full HD (1920x1080)")
        self.preset.currentTextChanged.connect(self._preset_changed)
        form.addRow("Preset:", self.preset)
        self.blur = QCheckBox("Blurred background fill (for vertical / square)")
        self.blur.setEnabled(False)
        form.addRow("", self.blur)
        self.quality = QComboBox()
        self.quality.addItems(QUALITY_CRF.keys())
        self.quality.setCurrentText("Balanced")
        form.addRow("Quality:", self.quality)
        self.path_edit = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        prow = QHBoxLayout()
        prow.addWidget(self.path_edit)
        prow.addWidget(browse)
        form.addRow("Save to:", prow)
        lay.addLayout(form)
        self.bar = QProgressBar()
        self.bar.setValue(0)
        lay.addWidget(self.bar)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        btns = QHBoxLayout()
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self._cancel)
        self.export_btn = QPushButton("Export")
        self.export_btn.setObjectName("accent")
        self.export_btn.clicked.connect(self._start)
        btns.addWidget(self.cancel_btn)
        btns.addStretch(1)
        btns.addWidget(self.export_btn)
        lay.addLayout(btns)
        self._default_path()

    def _preset_changed(self, name):
        self.blur.setEnabled(name in ("Shorts 9:16 (1080x1920)",
                                       "Square 1:1 (1080x1080)"))
        if not self.blur.isEnabled():
            self.blur.setChecked(False)
        self._default_path()

    def _default_path(self):
        name = self.window.project["name"] or "porag-video"
        safe = "".join(c if c.isalnum() or c in " -_" else "_"
                       for c in name).strip() or "porag-video"
        ext = ".gif" if self.preset.currentText() == "GIF (480p)" else ".mp4"
        base = os.path.join(os.path.expanduser("~"), "Videos")
        self.path_edit.setText(os.path.join(base, safe + ext))

    def _browse(self):
        ext_filter = "GIF (*.gif)" if self.preset.currentText() == "GIF (480p)" \
            else "MP4 Video (*.mp4)"
        path, _ = QFileDialog.getSaveFileName(self, "Export Video",
                                              self.path_edit.text(), ext_filter)
        if path:
            self.path_edit.setText(path)

    def _start(self):
        out = self.path_edit.text().strip()
        if not out:
            QMessageBox.warning(self, "Export", "Choose an output file first.")
            return
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        preset = EXPORT_PRESETS[self.preset.currentText()]
        gif = preset == "gif"
        size = None if gif else preset
        fit_override = "blur" if self.blur.isChecked() else None
        self.export_btn.setEnabled(False)
        self.status.setText("Exporting…")
        self.thread = RenderThread(self.window.project_snapshot(), out,
                                   size=size,
                                   crf=QUALITY_CRF[self.quality.currentText()],
                                   fit_override=fit_override, gif=gif,
                                   parent=self)
        self.thread.progress.connect(self.bar.setValue)
        self.thread.done.connect(self._done)
        self.thread.start()

    def _done(self, ok, msg):
        self.export_btn.setEnabled(True)
        if ok:
            self.bar.setValue(100)
            self.status.setText("Done.")
            QMessageBox.information(
                self, "Export complete",
                f"Your video was exported to:\n{msg}")
            self.accept()
        else:
            self.status.setText("Export failed.")
            QMessageBox.critical(self, "Export failed", msg)

    def _cancel(self):
        if self.thread and self.thread.isRunning():
            self.thread.cancel()
            self.status.setText("Cancelling…")
        else:
            self.reject()


TEXT_COLOR_CHOICES = [
    ("White", "#FFFFFF"), ("Black", "#000000"), ("Yellow", "#FFD500"),
    ("Red", "#FF3B30"), ("Green", "#34C759"), ("Blue", "#0A84FF"),
    ("Pink", "#FF6BCE"), ("Orange", "#FF9500"),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.setWindowIcon(app_icon("logo"))
        self.resize(1440, 900)
        self.project = new_project()
        self.media = []               # probed media dicts
        self.undo_stack = []
        self.redo_stack = []
        self.proxy_path = None
        self.proxy_fresh = False
        self.play_mode = None         # 'proxy' | 'source' | None
        self.play_clip_idx = None
        self._pending_seek = None
        self.project_path = None

        self._build_ui()
        self._build_player()
        self._build_menus()
        self._populate_library()
        self.refresh_all()
        self.statusBar().showMessage(
            f"ffmpeg: {FFMPEG}  ·  Ready")

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # top bar
        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(app_icon("logo").pixmap(30, 30))
        top.addWidget(logo)
        title = QLabel(APP_NAME)
        title.setObjectName("logoText")
        top.addWidget(title)
        self.name_edit = QLineEdit(self.project["name"])
        self.name_edit.setMaximumWidth(280)
        self.name_edit.editingFinished.connect(self._name_changed)
        top.addWidget(self.name_edit)
        top.addStretch(1)
        self.proxy_btn = QPushButton("Render Preview")
        self.proxy_btn.setToolTip("Render a smooth 480p preview of the timeline")
        self.proxy_btn.clicked.connect(self.render_proxy)
        top.addWidget(self.proxy_btn)
        export_btn = QPushButton(app_icon("export"), "Export")
        export_btn.setObjectName("accent")
        export_btn.clicked.connect(self.open_export)
        top.addWidget(export_btn)
        root.addLayout(top)

        # main splitter: panels row + timeline
        vsplit = QSplitter(Qt.Vertical)
        root.addWidget(vsplit, 1)
        hsplit = QSplitter(Qt.Horizontal)
        vsplit.addWidget(hsplit)

        # --- left: media + library
        left = QWidget()
        left.setObjectName("panel")
        llay = QVBoxLayout(left)
        self.media_tabs = QTabWidget()
        media_page = QWidget()
        mlay = QVBoxLayout(media_page)
        self.media_list = QListWidget()
        self.media_list.setIconSize(QSize(84, 48))
        self.media_list.itemDoubleClicked.connect(self._media_double)
        mlay.addWidget(self.media_list)
        mrow = QHBoxLayout()
        imp = QPushButton(app_icon("folder"), "Import")
        imp.clicked.connect(self.import_media)
        add = QPushButton(app_icon("plus"), "Add to Timeline")
        add.clicked.connect(self.add_selected_media)
        mrow.addWidget(imp)
        mrow.addWidget(add)
        mlay.addLayout(mrow)
        hint = QLabel("Tip: double-click a video or image to add it to the "
                      "timeline. Double-click an audio file to set it as "
                      "background music.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        mlay.addWidget(hint)
        self.media_tabs.addTab(media_page, "Media")
        lib_page = QWidget()
        lilay = QVBoxLayout(lib_page)
        self.lib_list = QListWidget()
        self.lib_list.setIconSize(QSize(84, 48))
        self.lib_list.itemDoubleClicked.connect(self._library_double)
        lilay.addWidget(self.lib_list)
        lhint = QLabel("Built-in library — free sample clips, music and "
                       "images bundled with the app. Double-click to use.")
        lhint.setObjectName("muted")
        lhint.setWordWrap(True)
        lilay.addWidget(lhint)
        self.media_tabs.addTab(lib_page, "Library")
        llay.addWidget(self.media_tabs)
        hsplit.addWidget(left)

        # --- centre: preview
        centre = QWidget()
        centre.setObjectName("panel")
        clay = QVBoxLayout(centre)
        self.preview_stack = QStackedWidget()
        self.still_label = QLabel("Import media and add clips to the timeline")
        self.still_label.setAlignment(Qt.AlignCenter)
        self.still_label.setStyleSheet("background:#101114;border-radius:8px;")
        self.preview_stack.addWidget(self.still_label)
        if HAS_MULTIMEDIA:
            self.video_widget = QVideoWidget()
            self.video_widget.setStyleSheet("background:#101114;")
            self.preview_stack.addWidget(self.video_widget)
        else:
            self.video_widget = None
        clay.addWidget(self.preview_stack, 1)
        trow = QHBoxLayout()
        self.play_btn = QPushButton(app_icon("play"), "")
        self.play_btn.setObjectName("toolBtn")
        self.play_btn.clicked.connect(self.toggle_play)
        trow.addWidget(self.play_btn)
        self.stop_btn = QPushButton(app_icon("stop"), "")
        self.stop_btn.setObjectName("toolBtn")
        self.stop_btn.clicked.connect(self.stop_playback)
        trow.addWidget(self.stop_btn)
        self.time_label = QLabel("00:00.00 / 00:00.00")
        trow.addWidget(self.time_label)
        self.seek_slider = QSlider(Qt.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderMoved.connect(self._seek_moved)
        trow.addWidget(self.seek_slider, 1)
        clay.addLayout(trow)
        self.preview_note = QLabel("Preview shows the frame at the playhead. "
                                   "Render Preview for smooth playback.")
        self.preview_note.setObjectName("muted")
        self.preview_note.setWordWrap(True)
        clay.addWidget(self.preview_note)
        hsplit.addWidget(centre)

        # --- right: properties tabs
        self.props = QTabWidget()
        self.props.setObjectName("panel")
        self.props.addTab(self._build_clip_tab(), "Clip")
        self.props.addTab(self._build_text_tab(), "Text")
        self.props.addTab(self._build_audio_tab(), "Audio")
        self.props.addTab(self._build_effects_tab(), "Effects")
        hsplit.addWidget(self.props)
        hsplit.setSizes([300, 640, 340])

        # --- bottom: timeline
        tl_panel = QWidget()
        tl_panel.setObjectName("panel")
        tlay = QVBoxLayout(tl_panel)
        tbar = QHBoxLayout()
        add_text = QPushButton(app_icon("text"), "Add Text")
        add_text.clicked.connect(self.add_text)
        tbar.addWidget(add_text)
        split_btn = QPushButton(app_icon("split"), "Split")
        split_btn.clicked.connect(self.split_at_playhead)
        tbar.addWidget(split_btn)
        del_btn = QPushButton(app_icon("trash"), "Delete")
        del_btn.clicked.connect(self.delete_selected)
        tbar.addWidget(del_btn)
        earlier_btn = QPushButton("◀ Earlier")
        earlier_btn.clicked.connect(lambda: self.move_selected(-1))
        tbar.addWidget(earlier_btn)
        later_btn = QPushButton("Later ▶")
        later_btn.clicked.connect(lambda: self.move_selected(1))
        tbar.addWidget(later_btn)
        self.undo_btn = QPushButton(app_icon("undo"), "")
        self.undo_btn.setObjectName("toolBtn")
        self.undo_btn.clicked.connect(self.undo)
        tbar.addWidget(self.undo_btn)
        self.redo_btn = QPushButton(app_icon("redo"), "")
        self.redo_btn.setObjectName("toolBtn")
        self.redo_btn.clicked.connect(self.redo)
        tbar.addWidget(self.redo_btn)
        tbar.addStretch(1)
        tbar.addWidget(QLabel("Zoom"))
        self.zoom_slider = QSlider(Qt.Horizontal)
        self.zoom_slider.setRange(3, 60)
        self.zoom_slider.setValue(14)
        self.zoom_slider.setMaximumWidth(150)
        self.zoom_slider.valueChanged.connect(self._zoom_changed)
        tbar.addWidget(self.zoom_slider)
        self.total_label = QLabel("Total: 00:00.00")
        tbar.addWidget(self.total_label)
        tlay.addLayout(tbar)
        self.timeline = TimelineWidget()
        self.timeline.playhead_changed.connect(self._playhead_moved)
        self.timeline.selection_changed.connect(self._selection_changed)
        self.tl_scroll = QScrollArea()
        self.tl_scroll.setWidget(self.timeline)
        self.tl_scroll.setWidgetResizable(False)
        self.tl_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tl_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tl_scroll.setMinimumHeight(TOTAL_H + 16)
        tlay.addWidget(self.tl_scroll)
        vsplit.addWidget(tl_panel)
        vsplit.setSizes([600, 240])

    def _spin(self, lo, hi, val, step=0.1, decimals=2):
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setValue(val)
        s.setSingleStep(step)
        s.setDecimals(decimals)
        return s

    def _build_clip_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.clip_info = QLabel("Select a clip on the timeline.")
        self.clip_info.setObjectName("muted")
        self.clip_info.setWordWrap(True)
        lay.addWidget(self.clip_info)
        form = QFormLayout()
        self.c_in = self._spin(0, 99999, 0)
        self.c_out = self._spin(0, 99999, 0)
        self.c_in.editingFinished.connect(self._clip_props_apply)
        self.c_out.editingFinished.connect(self._clip_props_apply)
        form.addRow("Trim in (s):", self.c_in)
        form.addRow("Trim out (s):", self.c_out)
        self.c_speed = QComboBox()
        for s in ("0.5", "0.75", "1.0", "1.25", "1.5", "2.0"):
            self.c_speed.addItem(s + "x", float(s))
        self.c_speed.currentIndexChanged.connect(self._clip_props_apply)
        form.addRow("Speed:", self.c_speed)
        self.c_rot = QComboBox()
        for r in (0, 90, 180, 270):
            self.c_rot.addItem(f"{r}°", r)
        self.c_rot.currentIndexChanged.connect(self._clip_props_apply)
        form.addRow("Rotation:", self.c_rot)
        self.c_fit = QComboBox()
        self.c_fit.addItem("Fit (black bars)", "fit")
        self.c_fit.addItem("Fill (crop)", "fill")
        self.c_fit.addItem("Blurred background", "blur")
        self.c_fit.currentIndexChanged.connect(self._clip_props_apply)
        form.addRow("Fit mode:", self.c_fit)
        self.c_fadein = self._spin(0, 30, 0)
        self.c_fadeout = self._spin(0, 30, 0)
        self.c_fadein.editingFinished.connect(self._clip_props_apply)
        self.c_fadeout.editingFinished.connect(self._clip_props_apply)
        form.addRow("Fade in (s):", self.c_fadein)
        form.addRow("Fade out (s):", self.c_fadeout)
        self.c_trans = QComboBox()
        self.c_trans.addItem("None", "none")
        self.c_trans.addItem("Fade", "fade")
        self.c_trans.addItem("Dissolve", "dissolve")
        self.c_trans.currentIndexChanged.connect(self._clip_props_apply)
        form.addRow("Transition to next:", self.c_trans)
        self.c_transdur = self._spin(0.1, 3.0, 0.5)
        self.c_transdur.editingFinished.connect(self._clip_props_apply)
        form.addRow("Transition length (s):", self.c_transdur)
        lay.addLayout(form)
        vrow = QHBoxLayout()
        vrow.addWidget(QLabel("Volume"))
        self.c_vol = QSlider(Qt.Horizontal)
        self.c_vol.setRange(0, 200)
        self.c_vol.setValue(100)
        self.c_vol.sliderReleased.connect(self._clip_props_apply)
        self.c_vol.valueChanged.connect(
            lambda v: self.c_vol_label.setText(f"{v}%"))
        vrow.addWidget(self.c_vol)
        self.c_vol_label = QLabel("100%")
        vrow.addWidget(self.c_vol_label)
        lay.addLayout(vrow)
        self.c_mute = QCheckBox("Mute clip audio")
        self.c_mute.stateChanged.connect(self._clip_props_apply)
        lay.addWidget(self.c_mute)
        lay.addStretch(1)
        return w

    def _build_text_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.text_list = QListWidget()
        self.text_list.currentRowChanged.connect(self._text_selected)
        lay.addWidget(self.text_list)
        add = QPushButton(app_icon("plus"), "Add Text")
        add.clicked.connect(self.add_text)
        lay.addWidget(add)
        form = QFormLayout()
        self.t_content = QLineEdit()
        self.t_content.editingFinished.connect(self._text_apply)
        form.addRow("Text:", self.t_content)
        self.t_start = self._spin(0, 99999, 0)
        self.t_dur = self._spin(0.1, 99999, 3)
        self.t_start.editingFinished.connect(self._text_apply)
        self.t_dur.editingFinished.connect(self._text_apply)
        form.addRow("Start (s):", self.t_start)
        form.addRow("Duration (s):", self.t_dur)
        self.t_size = QSpinBox()
        self.t_size.setRange(12, 240)
        self.t_size.setValue(54)
        self.t_size.editingFinished.connect(self._text_apply)
        form.addRow("Font size:", self.t_size)
        self.t_color = QComboBox()
        for name, hexv in TEXT_COLOR_CHOICES:
            self.t_color.addItem(name, hexv)
        self.t_color.currentIndexChanged.connect(self._text_apply)
        form.addRow("Colour:", self.t_color)
        self.t_pos = QComboBox()
        for p in ("bottom", "center", "top"):
            self.t_pos.addItem(p.capitalize(), p)
        self.t_pos.currentIndexChanged.connect(self._text_apply)
        form.addRow("Position:", self.t_pos)
        self.t_box = QCheckBox("Background box")
        self.t_box.stateChanged.connect(self._text_apply)
        form.addRow("", self.t_box)
        lay.addLayout(form)
        return w

    def _build_audio_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.music_label = QLabel("No background music.")
        self.music_label.setObjectName("muted")
        self.music_label.setWordWrap(True)
        lay.addWidget(self.music_label)
        choose = QPushButton(app_icon("music"), "Choose Music File")
        choose.clicked.connect(self.choose_music)
        lay.addWidget(choose)
        remove = QPushButton(app_icon("trash"), "Remove Music")
        remove.clicked.connect(self.remove_music)
        lay.addWidget(remove)
        form = QFormLayout()
        self.m_fadeout = self._spin(0, 60, 0)
        self.m_fadeout.editingFinished.connect(self._music_apply)
        form.addRow("Fade out at end (s):", self.m_fadeout)
        lay.addLayout(form)
        vrow = QHBoxLayout()
        vrow.addWidget(QLabel("Music volume"))
        self.m_vol = QSlider(Qt.Horizontal)
        self.m_vol.setRange(0, 100)
        self.m_vol.setValue(70)
        self.m_vol.sliderReleased.connect(self._music_apply)
        self.m_vol.valueChanged.connect(
            lambda v: self.m_vol_label.setText(f"{v}%"))
        vrow.addWidget(self.m_vol)
        self.m_vol_label = QLabel("70%")
        vrow.addWidget(self.m_vol_label)
        lay.addLayout(vrow)
        note = QLabel("Per-clip volume, mute, speed and fades live on the "
                      "Clip and Effects tabs.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)
        return w

    def _build_effects_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()
        self.e_effect = QComboBox()
        self.e_effect.addItems(EFFECT_FILTERS.keys())
        self.e_effect.currentIndexChanged.connect(self._effects_apply)
        form.addRow("Effect:", self.e_effect)
        lay.addLayout(form)

        def slider_row(label, lo, hi, val):
            row = QHBoxLayout()
            row.addWidget(QLabel(label))
            s = QSlider(Qt.Horizontal)
            s.setRange(lo, hi)
            s.setValue(val)
            lab = QLabel(str(val))
            s.valueChanged.connect(lambda v, l=lab: l.setText(str(v)))
            s.sliderReleased.connect(self._effects_apply)
            row.addWidget(s)
            row.addWidget(lab)
            lay.addLayout(row)
            return s

        self.e_bright = slider_row("Brightness", -50, 50, 0)
        self.e_contrast = slider_row("Contrast", 0, 200, 100)
        self.e_sat = slider_row("Saturation", 0, 300, 100)
        self.e_hue = slider_row("Hue shift", -180, 180, 0)
        note = QLabel("Effects apply to the selected clip. Sliders take "
                      "effect when released.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addStretch(1)
        return w

    def _build_player(self):
        self.player = None
        if not HAS_MULTIMEDIA:
            self.preview_note.setText(
                "Qt Multimedia is not available in this environment, so the "
                "preview uses frame grabs. Export works normally.")
            return
        try:
            self.player = QMediaPlayer(self)
            self.audio_out = QAudioOutput(self)
            self.audio_out.setVolume(0.8)
            self.player.setAudioOutput(self.audio_out)
            self.player.setVideoOutput(self.video_widget)
            self.player.positionChanged.connect(self._player_position)
            self.player.playbackStateChanged.connect(self._player_state)
            self.player.errorOccurred.connect(
                lambda err, msg: self.statusBar().showMessage(
                    f"Preview playback error: {msg}"))
        except Exception as exc:
            self.player = None
            self.preview_note.setText(
                f"Qt Multimedia could not start ({exc}); preview uses "
                "frame grabs. Export works normally.")

    def _build_menus(self):
        mb = self.menuBar()
        filem = mb.addMenu("File")
        for label, fn, shortcut in (
                ("New Project", self.new_project_action, "Ctrl+N"),
                ("Open Project…", self.open_project, "Ctrl+O"),
                ("Save Project…", self.save_project, "Ctrl+S"),
                ("Import Media…", self.import_media, "Ctrl+I"),
                ("Render Preview", self.render_proxy, None),
                ("Export…", self.open_export, "Ctrl+E"),
                ("Quit", self.close, "Ctrl+Q")):
            act = QAction(label, self)
            if shortcut:
                act.setShortcut(shortcut)
            act.triggered.connect(fn)
            filem.addAction(act)
        editm = mb.addMenu("Edit")
        for label, fn, shortcut in (("Undo", self.undo, "Ctrl+Z"),
                                     ("Redo", self.redo, "Ctrl+Y")):
            act = QAction(label, self)
            act.setShortcut(shortcut)
            act.triggered.connect(fn)
            editm.addAction(act)
        helpm = mb.addMenu("Help")
        about = QAction("About Porag Video Editor", self)
        about.triggered.connect(self.show_about)
        helpm.addAction(about)

    # -------------------------------------------------------------- state
    def project_snapshot(self):
        snap = json.loads(json.dumps(self.project))
        for clip in snap["clips"]:
            clip.pop("_ainput", None)
        return snap

    def push_undo(self):
        self.undo_stack.append(json.dumps(self.project_snapshot()))
        if len(self.undo_stack) > 60:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._update_undo_buttons()

    def undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(json.dumps(self.project_snapshot()))
        self.project = json.loads(self.undo_stack.pop())
        self._update_undo_buttons()
        self.refresh_all()

    def redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(json.dumps(self.project_snapshot()))
        self.project = json.loads(self.redo_stack.pop())
        self._update_undo_buttons()
        self.refresh_all()

    def _update_undo_buttons(self):
        self.undo_btn.setEnabled(bool(self.undo_stack))
        self.redo_btn.setEnabled(bool(self.redo_stack))

    def refresh_all(self, stale=True):
        if stale:
            self.proxy_fresh = False
        self.name_edit.setText(self.project["name"])
        for clip in self.project["clips"]:
            self._ensure_thumbs(clip)
        music = self.project.get("music")
        if music:
            wave_path = waveform_png(music["path"])
            self.timeline.wave = QPixmap(wave_path) if wave_path else None
        else:
            self.timeline.wave = None
        self.timeline.set_project(self.project)
        self._refresh_text_list()
        self._refresh_props()
        self._refresh_totals()
        self._update_undo_buttons()
        self.update_still()

    def _refresh_totals(self):
        _s, total = timeline_layout(self.project)
        self.total_label.setText(f"Total: {fmt_time(total)}")
        self.time_label.setText(
            f"{fmt_time(self.timeline.playhead)} / {fmt_time(total)}")

    def _ensure_thumbs(self, clip):
        if clip["kind"] == "image":
            pm = QPixmap(clip["path"])
            if not pm.isNull():
                self.timeline.thumbs[clip["id"]] = [
                    pm.scaled(120, 56, Qt.KeepAspectRatioByExpanding)]
            return
        dur = clip["tout"] - clip["tin"]
        n = max(1, min(6, int(dur // 2) + 1))
        existing = self.timeline.thumbs.get(clip["id"])
        if existing and len(existing) == n:
            return
        frames = []
        for k in range(n):
            t = clip["tin"] + (k + 0.5) * dur / n
            fp = grab_frame(clip["path"], t, 160)
            if fp:
                frames.append(QPixmap(fp))
        if frames:
            self.timeline.thumbs[clip["id"]] = frames

    # -------------------------------------------------------------- media
    def import_media(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Import Media", os.path.expanduser("~"),
            "Media Files (*.mp4 *.mkv *.mov *.avi *.webm *.mp3 *.wav *.m4a "
            "*.png *.jpg *.jpeg *.bmp *.gif *.webp);;All Files (*)")
        for path in paths:
            self._add_media(probe_media(path))

    def _add_media(self, media):
        if any(m["path"] == media["path"] for m in self.media):
            return
        self.media.append(media)
        item = QListWidgetItem(os.path.basename(media["path"]) +
                               f"   ·   {fmt_time(media['duration'])}")
        item.setData(Qt.UserRole, media["path"])
        thumb = None
        if media["kind"] == "image":
            thumb = media["path"]
        elif media["kind"] == "video":
            thumb = grab_frame(media["path"], media["duration"] * 0.25, 168)
        if thumb:
            item.setIcon(QIcon(thumb))
        else:
            item.setIcon(app_icon("film" if media["kind"] == "video"
                                  else "audio"))
        self.media_list.addItem(item)

    def _selected_media(self, list_widget):
        item = list_widget.currentItem()
        if item is None:
            return None
        path = item.data(Qt.UserRole)
        for m in self.media:
            if m["path"] == path:
                return m
        return probe_media(path)

    def _use_media(self, media):
        if media is None:
            return
        if media["kind"] == "audio":
            self.set_music(media)
        else:
            self.push_undo()
            self.project["clips"].append(new_clip(media))
            self.refresh_all()
            self.statusBar().showMessage(
                f"Added {os.path.basename(media['path'])} to the timeline")

    def add_selected_media(self):
        self._use_media(self._selected_media(self.media_list))

    def _media_double(self, _item):
        self.add_selected_media()

    def _populate_library(self):
        self.lib_items = []
        if not os.path.isdir(LIBRARY_DIR):
            return
        for sub, kind in (("clips", "video"), ("music", "audio"),
                          ("images", "image")):
            folder = os.path.join(LIBRARY_DIR, sub)
            if not os.path.isdir(folder):
                continue
            for name in sorted(os.listdir(folder)):
                path = os.path.join(folder, name)
                if os.path.splitext(name)[1].lower() not in MEDIA_EXTS:
                    continue
                item = QListWidgetItem(name)
                item.setData(Qt.UserRole, path)
                item.setIcon(app_icon("film" if kind == "video" else
                                      "audio" if kind == "audio" else "image"))
                self.lib_list.addItem(item)
                self.lib_items.append(path)

    def _library_double(self, item):
        self._use_media(probe_media(item.data(Qt.UserRole)))

    def set_music(self, media):
        self.push_undo()
        self.project["music"] = {
            "path": media["path"], "volume": 0.7, "fade_out": 3.0,
            "duration": media["duration"],
            "audio_channels": media.get("audio_channels", 0),
        }
        self.refresh_all()
        self.statusBar().showMessage(
            f"Background music: {os.path.basename(media['path'])}")

    def choose_music(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose Music", os.path.expanduser("~"),
            "Audio Files (*.mp3 *.wav *.m4a *.aac *.ogg *.flac);;All Files (*)")
        if path:
            self.set_music(probe_media(path))

    def remove_music(self):
        if self.project.get("music"):
            self.push_undo()
            self.project["music"] = None
            self.refresh_all()

    def _music_apply(self):
        music = self.project.get("music")
        if not music:
            return
        music["volume"] = self.m_vol.value() / 100.0
        music["fade_out"] = self.m_fadeout.value()
        self.proxy_fresh = False

    # -------------------------------------------------------------- props
    def _selected_clip(self):
        sel = self.timeline.selected
        if sel and sel[0] == "clip":
            for clip in self.project["clips"]:
                if clip["id"] == sel[1]:
                    return clip
        return None

    def _selected_text(self):
        sel = self.timeline.selected
        if sel and sel[0] == "text":
            for txt in self.project["texts"]:
                if txt["id"] == sel[1]:
                    return txt
        return None

    def _refresh_props(self):
        self._props_loading = True
        try:
            clip = self._selected_clip()
            if clip:
                self.clip_info.setText(
                    f"{os.path.basename(clip['path'])}\n"
                    f"Source: {fmt_time(clip['src_duration'])} · "
                    f"Timeline length: {fmt_time(clip_timeline_duration(clip))}")
                self.c_in.setValue(clip["tin"])
                self.c_out.setValue(clip["tout"])
                idx = self.c_speed.findData(clip["speed"])
                self.c_speed.setCurrentIndex(max(0, idx))
                idx = self.c_rot.findData(clip["rotation"])
                self.c_rot.setCurrentIndex(max(0, idx))
                idx = self.c_fit.findData(clip["fit"])
                self.c_fit.setCurrentIndex(max(0, idx))
                self.c_fadein.setValue(clip["fade_in"])
                self.c_fadeout.setValue(clip["fade_out"])
                idx = self.c_trans.findData(clip["transition"])
                self.c_trans.setCurrentIndex(max(0, idx))
                self.c_transdur.setValue(clip["transition_dur"])
                self.c_vol.setValue(int(clip["volume"] * 100))
                self.c_vol_label.setText(f"{int(clip['volume'] * 100)}%")
                self.c_mute.setChecked(clip["muted"])
                self.e_effect.setCurrentText(clip["effect"])
                self.e_bright.setValue(int(clip["bright"] * 100))
                self.e_contrast.setValue(int(clip["contrast"] * 100))
                self.e_sat.setValue(int(clip["sat"] * 100))
                self.e_hue.setValue(int(clip["hue"]))
            music = self.project.get("music")
            if music:
                self.music_label.setText(
                    "Music: " + os.path.basename(music["path"]))
                self.m_vol.setValue(int(music["volume"] * 100))
                self.m_vol_label.setText(f"{int(music['volume'] * 100)}%")
                self.m_fadeout.setValue(music["fade_out"])
            else:
                self.music_label.setText("No background music.")
            txt = self._selected_text()
            if txt:
                row = self.project["texts"].index(txt)
                self.text_list.setCurrentRow(row)
                self._load_text_form(txt)
        finally:
            self._props_loading = False

    def _clip_props_apply(self):
        if getattr(self, "_props_loading", False):
            return
        clip = self._selected_clip()
        if not clip:
            return
        self.push_undo()
        clip["tin"] = min(self.c_in.value(), self.c_out.value() - 0.1)
        clip["tout"] = max(self.c_out.value(), clip["tin"] + 0.1)
        if clip["kind"] != "image":
            clip["tout"] = min(clip["tout"], clip["src_duration"])
        clip["speed"] = self.c_speed.currentData()
        clip["rotation"] = self.c_rot.currentData()
        clip["fit"] = self.c_fit.currentData()
        clip["fade_in"] = self.c_fadein.value()
        clip["fade_out"] = self.c_fadeout.value()
        clip["transition"] = self.c_trans.currentData()
        clip["transition_dur"] = self.c_transdur.value()
        clip["volume"] = self.c_vol.value() / 100.0
        clip["muted"] = self.c_mute.isChecked()
        self.refresh_all()

    def _effects_apply(self):
        if getattr(self, "_props_loading", False):
            return
        clip = self._selected_clip()
        if not clip:
            return
        self.push_undo()
        clip["effect"] = self.e_effect.currentText()
        clip["bright"] = self.e_bright.value() / 100.0
        clip["contrast"] = self.e_contrast.value() / 100.0
        clip["sat"] = self.e_sat.value() / 100.0
        clip["hue"] = float(self.e_hue.value())
        self.refresh_all()

    # -------------------------------------------------------------- texts
    def _refresh_text_list(self):
        self.text_list.blockSignals(True)
        self.text_list.clear()
        for txt in self.project["texts"]:
            self.text_list.addItem(
                f"{txt['text'][:28]}  ·  @{txt['start']:.1f}s")
        self.text_list.blockSignals(False)

    def _load_text_form(self, txt):
        self.t_content.setText(txt["text"])
        self.t_start.setValue(txt["start"])
        self.t_dur.setValue(txt["duration"])
        self.t_size.setValue(int(txt["size"]))
        idx = self.t_color.findData(txt["color"])
        self.t_color.setCurrentIndex(max(0, idx))
        idx = self.t_pos.findData(txt["position"])
        self.t_pos.setCurrentIndex(max(0, idx))
        self.t_box.setChecked(txt["box"])

    def _text_selected(self, row):
        if 0 <= row < len(self.project["texts"]):
            txt = self.project["texts"][row]
            self.timeline.selected = ("text", txt["id"])
            self.timeline.update()
            self._props_loading = True
            try:
                self._load_text_form(txt)
            finally:
                self._props_loading = False

    def add_text(self):
        self.push_undo()
        txt = new_text()
        txt["start"] = round(self.timeline.playhead, 2)
        self.project["texts"].append(txt)
        self.timeline.selected = ("text", txt["id"])
        self.props.setCurrentIndex(1)
        self.refresh_all()

    def _text_apply(self):
        if getattr(self, "_props_loading", False):
            return
        txt = self._selected_text()
        if not txt:
            return
        self.push_undo()
        txt["text"] = self.t_content.text()
        txt["start"] = self.t_start.value()
        txt["duration"] = self.t_dur.value()
        txt["size"] = self.t_size.value()
        txt["color"] = self.t_color.currentData()
        txt["position"] = self.t_pos.currentData()
        txt["box"] = self.t_box.isChecked()
        self.refresh_all()

    # ---------------------------------------------------------- timeline ops
    def _selection_changed(self):
        self._refresh_props()
        self.update_still()

    def _playhead_moved(self, t):
        self._refresh_totals()
        if not (self.player and self.player.playbackState() ==
                QMediaPlayer.PlayingState):
            self.update_still()

    def _zoom_changed(self, value):
        self.timeline.pps = float(value)
        self.timeline._update_width()
        self.timeline.update()

    def _name_changed(self):
        self.project["name"] = self.name_edit.text().strip() or "Untitled Project"

    def split_at_playhead(self):
        t = self.timeline.playhead
        starts, _total = timeline_layout(self.project)
        for i, clip in enumerate(self.project["clips"]):
            start = starts[i]
            dur = clip_timeline_duration(clip)
            if start + 0.05 < t < start + dur - 0.05:
                self.push_undo()
                cut_src = clip["tin"] + (t - start) * clip["speed"]
                second = json.loads(json.dumps(clip))
                second["id"] = uuid.uuid4().hex[:10]
                second["tin"] = round(cut_src, 3)
                clip["tout"] = round(cut_src, 3)
                clip["transition"] = "none"
                self.project["clips"].insert(i + 1, second)
                self.timeline.selected = ("clip", second["id"])
                self.refresh_all()
                self.statusBar().showMessage(
                    f"Split {os.path.basename(clip['path'])} at {fmt_time(t)}")
                return
        self.statusBar().showMessage(
            "Place the playhead inside a clip to split it.")

    def delete_selected(self):
        sel = self.timeline.selected
        if not sel:
            return
        self.push_undo()
        if sel[0] == "clip":
            self.project["clips"] = [c for c in self.project["clips"]
                                     if c["id"] != sel[1]]
        elif sel[0] == "text":
            self.project["texts"] = [t for t in self.project["texts"]
                                     if t["id"] != sel[1]]
        elif sel[0] == "music":
            self.project["music"] = None
        self.timeline.selected = None
        self.refresh_all()

    def move_selected(self, direction):
        clip = self._selected_clip()
        if not clip:
            return
        clips = self.project["clips"]
        i = clips.index(clip)
        j = i + direction
        if 0 <= j < len(clips):
            self.push_undo()
            clips[i], clips[j] = clips[j], clips[i]
            self.refresh_all()

    # ------------------------------------------------------------- preview
    def clip_at_time(self, t):
        starts, _total = timeline_layout(self.project)
        for i, clip in enumerate(self.project["clips"]):
            if starts[i] <= t < starts[i] + clip_timeline_duration(clip):
                return i, clip, starts[i]
        if self.project["clips"]:
            i = len(self.project["clips"]) - 1
            return i, self.project["clips"][i], starts[i]
        return None

    def update_still(self):
        if self.player and self.player.playbackState() == \
                QMediaPlayer.PlayingState:
            return
        found = self.clip_at_time(self.timeline.playhead)
        if not found:
            self.still_label.setText(
                "Import media and add clips to the timeline")
            self.preview_stack.setCurrentWidget(self.still_label)
            return
        _i, clip, start = found
        local = clip["tin"] + (self.timeline.playhead - start) * clip["speed"]
        local = min(local, clip["tout"] - 0.05)
        pm = None
        if clip["kind"] == "image":
            pm = QPixmap(clip["path"])
        else:
            fp = grab_frame(clip["path"], max(clip["tin"], local), 768)
            if fp:
                pm = QPixmap(fp)
        if pm and not pm.isNull():
            self.still_label.setPixmap(pm.scaled(
                880, 495, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.still_label.setText(os.path.basename(clip["path"]))
        self.preview_stack.setCurrentWidget(self.still_label)

    def toggle_play(self):
        if not self.player:
            QMessageBox.information(
                self, "Preview",
                "Video playback is not available in this environment; "
                "the preview shows still frames. Export works normally.")
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            return
        if self.proxy_fresh and self.proxy_path and \
                os.path.isfile(self.proxy_path):
            self.play_mode = "proxy"
            if self.player.source().toLocalFile() != self.proxy_path:
                self.player.setSource(QUrl.fromLocalFile(self.proxy_path))
            self.player.setPosition(int(self.timeline.playhead * 1000))
            self.preview_stack.setCurrentWidget(self.video_widget)
            self.player.play()
            return
        found = self.clip_at_time(self.timeline.playhead)
        if not found:
            return
        idx, clip, _start = found
        if clip["kind"] == "image":
            self.statusBar().showMessage(
                "Still image selected — nothing to play.")
            return
        self.play_mode = "source"
        self.play_clip_idx = idx
        src = self.player.source().toLocalFile()
        if src != clip["path"]:
            self._pending_seek = int(clip["tin"] * 1000)
            try:
                self.player.mediaStatusChanged.connect(
                    self._on_media_status)
            except Exception:
                pass
            self.player.setSource(QUrl.fromLocalFile(clip["path"]))
        else:
            local = clip["tin"] + (self.timeline.playhead - _start) \
                * clip["speed"]
            self.player.setPosition(int(local * 1000))
        self.preview_stack.setCurrentWidget(self.video_widget)
        self.player.play()

    def _on_media_status(self, status):
        if self._pending_seek is not None and \
                status == QMediaPlayer.LoadedMedia:
            self.player.setPosition(self._pending_seek)
            self._pending_seek = None

    def stop_playback(self):
        if self.player:
            self.player.stop()
        self.play_mode = None
        self.update_still()

    def _player_position(self, ms):
        if not self.play_mode:
            return
        if self.play_mode == "proxy":
            self.timeline.set_playhead(ms / 1000.0)
            dur = max(1, self.player.duration())
            self.seek_slider.setValue(int(ms * 1000 / dur))
        elif self.play_mode == "source" and self.play_clip_idx is not None:
            clip = self.project["clips"][self.play_clip_idx]
            starts, _t = timeline_layout(self.project)
            t = starts[self.play_clip_idx] + \
                (ms / 1000.0 - clip["tin"]) / clip["speed"]
            self.timeline.set_playhead(max(0.0, t))
            span = max(0.1, clip["tout"] - clip["tin"])
            rel = (ms / 1000.0 - clip["tin"]) / span
            self.seek_slider.setValue(int(max(0.0, min(1.0, rel)) * 1000))
            if ms / 1000.0 >= clip["tout"]:
                self.player.pause()
                self.update_still()
        self._refresh_totals()

    def _player_state(self, state):
        if state == QMediaPlayer.PlayingState:
            self.play_btn.setIcon(app_icon("pause"))
        else:
            self.play_btn.setIcon(app_icon("play"))
            if state == QMediaPlayer.StoppedState:
                self.play_mode = None
                self.update_still()

    def _seek_moved(self, value):
        if not self.player or not self.play_mode:
            return
        if self.play_mode == "proxy":
            self.player.setPosition(int(value / 1000.0 *
                                        max(1, self.player.duration())))
        elif self.play_mode == "source" and self.play_clip_idx is not None:
            clip = self.project["clips"][self.play_clip_idx]
            pos = clip["tin"] + value / 1000.0 * (clip["tout"] - clip["tin"])
            self.player.setPosition(int(pos * 1000))

    # -------------------------------------------------------------- export
    def render_proxy(self):
        if not self.project["clips"]:
            QMessageBox.information(self, "Render Preview",
                                    "Add a clip to the timeline first.")
            return
        base_w, base_h = target_size(self.project, None)
        scale = 480 / max(1, base_h)
        w = int(base_w * scale)
        h = 480
        if w > 854:
            w = 854
            h = int(base_h * 854 / base_w)
        w -= w % 2
        h -= h % 2
        out = os.path.join(CACHE_DIR, "proxy.mp4")
        self._proxy_thread = RenderThread(self.project_snapshot(), out,
                                          size=(w, h), crf=26, parent=self)
        dlg = QProgressDialogProxy(self, self._proxy_thread)
        self._proxy_thread.done.connect(
            lambda ok, msg: self._proxy_done(ok, out))
        self._proxy_thread.start()
        dlg.exec()

    def _proxy_done(self, ok, out):
        if ok and os.path.isfile(out):
            self.proxy_path = out
            self.proxy_fresh = True
            self.preview_note.setText(
                "Preview rendered — press Play for smooth timeline playback.")
            self.statusBar().showMessage("Preview rendered.")
            if self.player:
                self.player.setSource(QUrl.fromLocalFile(out))
        else:
            self.statusBar().showMessage("Preview render failed.")

    def open_export(self):
        if not self.project["clips"]:
            QMessageBox.information(self, "Export",
                                    "Add a clip to the timeline first.")
            return
        ExportDialog(self, self).exec()

    # ------------------------------------------------------------- project
    def new_project_action(self):
        if self.project["clips"]:
            ans = QMessageBox.question(
                self, "New Project",
                "Start a new project? Unsaved changes will be lost.")
            if ans != QMessageBox.Yes:
                return
        self.project = new_project()
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.timeline.selected = None
        self.timeline.set_playhead(0)
        self.project_path = None
        self.refresh_all()

    def save_project(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Project", os.path.expanduser("~"),
            "Porag Video Project (*.json)")
        if not path:
            return
        if not path.endswith(".json"):
            path += ".json"
        self._name_changed()
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.project_snapshot(), fh, indent=2)
        self.project_path = path
        self.statusBar().showMessage(f"Project saved to {path}")

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Project", os.path.expanduser("~"),
            "Porag Video Project (*.json);;All Files (*)")
        if path:
            self.load_project_file(path)

    def load_project_file(self, path):
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:
            QMessageBox.critical(self, "Open Project",
                                 f"Could not read the project file:\n{exc}")
            return
        clips, missing = [], []
        for clip in data.get("clips", []):
            if os.path.isfile(clip["path"]):
                clip.setdefault("audio_channels", 0)
                clips.append(clip)
            else:
                missing.append(clip["path"])
        data["clips"] = clips
        data.setdefault("texts", [])
        data.setdefault("name", "Untitled Project")
        music = data.get("music")
        if music and not os.path.isfile(music["path"]):
            missing.append(music["path"])
            data["music"] = None
        elif music and "duration" not in music:
            info = probe_media(music["path"])
            music["duration"] = info["duration"]
            music["audio_channels"] = info.get("audio_channels", 0)
        self.project = data
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.timeline.selected = None
        self.timeline.set_playhead(0)
        self.project_path = path
        self.refresh_all()
        if missing:
            QMessageBox.warning(
                self, "Open Project",
                "Some files were not found and were skipped:\n" +
                "\n".join(missing[:6]))

    def show_about(self):
        QMessageBox.about(
            self, f"About {APP_NAME}",
            f"<b>{APP_NAME} {APP_VERSION}</b><br>"
            "A free, full-featured video editor for Linux.<br><br>"
            "Every feature is included and works — there is no premium "
            "version, nothing is locked and there are no ads.<br><br>"
            "Developed by <b>Porag Apps</b>.")


class QProgressDialogProxy(QDialog):
    """Small modal progress dialog used while rendering the preview proxy."""

    def __init__(self, parent, thread):
        super().__init__(parent)
        self.setWindowTitle("Rendering Preview")
        self.setStyleSheet(QSS)
        self.thread = thread
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Rendering a smooth preview of your timeline…"))
        self.bar = QProgressBar()
        lay.addWidget(self.bar)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self._cancel)
        lay.addWidget(cancel)
        thread.progress.connect(self.bar.setValue)
        thread.done.connect(lambda _ok, _msg: self.accept())

    def _cancel(self):
        self.thread.cancel()
        self.reject()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Porag Apps")
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        win.load_project_file(sys.argv[1])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
