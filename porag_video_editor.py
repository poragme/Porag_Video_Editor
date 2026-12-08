#!/usr/bin/env python3
"""
Porag Video Editor — a free, full-featured video editor for Linux.

Developed by Porag Apps. Every feature is included and works:
there is no premium version and nothing is locked.

Requires: Python 3, Tkinter, Pillow, and ffmpeg/ffprobe on PATH.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

APP_NAME = "Porag Video Editor"
APP_VERSION = "1.0.0"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".mpg", ".mpeg"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}

RESOLUTIONS = {
    "Original": None,
    "720p (1280x720)": (1280, 720),
    "1080p (1920x1080)": (1920, 1080),
    "Shorts 9:16 (1080x1920)": (1080, 1920),
    "Square 1:1 (1080x1080)": (1080, 1080),
}

TEXT_COLORS = {
    "White": "0xFFFFFF",
    "Black": "0x000000",
    "Yellow": "0xFFD500",
    "Red": "0xFF3B30",
    "Green": "0x34C759",
    "Blue": "0x0A84FF",
    "Pink": "0xFF6BCE",
}

PRESET_FILTERS = {
    "None": "",
    "Grayscale": "hue=s=0",
    "Sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
    "Vintage": "eq=contrast=0.92:brightness=0.04:saturation=0.65,vignette=PI/5",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def run_quiet(args):
    """Run a command, return (returncode, stdout, stderr)."""
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, timeout=3600)
        return p.returncode, p.stdout, p.stderr
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def probe_media(path):
    """Return dict with duration (float|None), width, height, has_audio."""
    info = {"duration": None, "width": 0, "height": 0, "has_audio": False}
    rc, out, _ = run_quiet([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,width,height:format=duration",
        "-of", "json", path,
    ])
    if rc != 0:
        return info
    try:
        data = json.loads(out)
    except Exception:  # noqa: BLE001
        return info
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "audio":
            info["has_audio"] = True
        if stream.get("codec_type") == "video":
            info["width"] = int(stream.get("width") or 0)
            info["height"] = int(stream.get("height") or 0)
    dur = (data.get("format") or {}).get("duration")
    if dur is not None:
        try:
            info["duration"] = float(dur)
        except (TypeError, ValueError):
            pass
    return info


def media_kind(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in IMAGE_EXTS:
        return "image"
    return None


def fmt_time(seconds):
    seconds = max(0.0, float(seconds or 0))
    m = int(seconds // 60)
    s = seconds - m * 60
    return f"{m}:{s:04.1f}"


def new_clip(path):
    """Create a timeline clip dict with default properties."""
    kind = media_kind(path)
    info = probe_media(path) if kind in ("video", "audio") else {"duration": None}
    dur = info.get("duration") or 0.0
    return {
        "path": path,
        "name": os.path.basename(path),
        "kind": kind,
        "src_duration": dur,
        "trim_start": 0.0,
        "trim_end": dur,
        "image_duration": 3.0,
        "speed": 1.0,
        "volume": 1.0,
        "rotation": 0,
        "text": "",
        "text_size": 42,
        "text_pos": "bottom",
        "text_color": "White",
        "bright": 0,
        "contrast": 0,
        "sat": 0,
        "preset": "None",
    }


def clip_output_duration(clip):
    if clip["kind"] == "image":
        return max(0.1, float(clip.get("image_duration", 3.0)))
    start = float(clip.get("trim_start", 0.0))
    end = float(clip.get("trim_end", 0.0))
    if end <= start:
        end = start + 0.1
    speed = float(clip.get("speed", 1.0)) or 1.0
    return (end - start) / speed


def project_total_duration(project):
    return sum(clip_output_duration(c) for c in project.get("clips", []))


# ---------------------------------------------------------------------------
# Export engine (pure ffmpeg — no GUI dependency, so it is testable)
# ---------------------------------------------------------------------------

def escape_drawtext(text):
    text = text.replace("\\", "\\\\")
    text = text.replace(":", "\\:")
    text = text.replace("'", "\\'")
    text = text.replace("%", "\\%")
    text = text.replace("[", "\\[").replace("]", "\\]")
    text = text.replace("\n", " ")
    return text


def clip_vf(clip, width, height, include_speed=True):
    """Build the video filter chain for one clip."""
    parts = []
    if include_speed:
        speed = float(clip.get("speed", 1.0)) or 1.0
        if speed != 1.0:
            parts.append(f"setpts=PTS/{speed}")
    rot = int(clip.get("rotation", 0))
    if rot == 90:
        parts.append("transpose=1")
    elif rot == 180:
        parts.append("hflip,vflip")
    elif rot == 270:
        parts.append("transpose=2")
    b = float(clip.get("bright", 0)) / 100.0
    c = 1.0 + float(clip.get("contrast", 0)) / 100.0
    s = 1.0 + float(clip.get("sat", 0)) / 50.0
    parts.append(f"eq=brightness={b:.2f}:contrast={c:.2f}:saturation={s:.2f}")
    preset = PRESET_FILTERS.get(clip.get("preset", "None"), "")
    if preset:
        parts.append(preset)
    parts.append(
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
    )
    parts.append("fps=30")
    parts.append("format=yuv420p")
    text = (clip.get("text") or "").strip()
    if text and os.path.exists(FONT_PATH):
        pos = clip.get("text_pos", "bottom")
        if pos == "top":
            y = "24"
        elif pos == "centre":
            y = "(h-text_h)/2"
        else:
            y = "h-text_h-24"
        color = TEXT_COLORS.get(clip.get("text_color", "White"), "0xFFFFFF")
        size = int(clip.get("text_size", 42))
        parts.append(
            f"drawtext=fontfile={FONT_PATH}:text='{escape_drawtext(text)}':"
            f"fontsize={size}:fontcolor={color}:x=(w-text_w)/2:y={y}:"
            f"box=1:boxcolor=black@0.45:boxborderw=10"
        )
    return ",".join(parts)


def target_resolution(project):
    preset = RESOLUTIONS.get(project.get("resolution", "Original"))
    if preset:
        return preset
    # "Original": use the first visual clip's dimensions.
    for clip in project.get("clips", []):
        if clip["kind"] in ("video", "image"):
            info = probe_media(clip["path"])
            w, h = info["width"], info["height"]
            if w > 0 and h > 0:
                return (w - w % 2, h - h % 2)
    return (1280, 720)


def build_segment(clip, width, height, seg_path, log):
    """Render one normalised segment file. Returns True on success."""
    kind = clip["kind"]
    out_dur = clip_output_duration(clip)
    speed = float(clip.get("speed", 1.0)) or 1.0
    vol = float(clip.get("volume", 1.0))
    vf = clip_vf(clip, width, height, include_speed=(kind == "video"))
    af = f"atempo={speed},volume={vol:.2f},aresample=44100"
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2"]

    if kind == "video":
        info = probe_media(clip["path"])
        dur = clip_output_duration(clip) * speed  # input-side duration
        args = ["ffmpeg", "-y", "-ss", f"{float(clip['trim_start']):.3f}",
                "-t", f"{dur:.3f}", "-i", clip["path"]]
        if info["has_audio"]:
            args += ["-map", "0:v", "-map", "0:a"]
        else:
            args += ["-f", "lavfi", "-t", f"{out_dur:.3f}",
                     "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                     "-map", "0:v", "-map", "1:a"]
        args += ["-vf", vf, "-af", af] + enc + [seg_path]
    elif kind == "image":
        dur = out_dur
        args = ["ffmpeg", "-y", "-loop", "1", "-t", f"{dur:.3f}", "-i", clip["path"],
                "-f", "lavfi", "-t", f"{dur:.3f}",
                "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                "-map", "0:v", "-map", "1:a",
                "-vf", vf, "-af", "aresample=44100"] + enc + [seg_path]
    elif kind == "audio":
        dur_in = clip_output_duration(clip) * speed
        vf_audio = clip_vf(clip, width, height, include_speed=False)
        args = ["ffmpeg", "-y",
                "-f", "lavfi", "-t", f"{out_dur:.3f}",
                "-i", f"color=c=black:s={width}x{height}:r=30",
                "-ss", f"{float(clip['trim_start']):.3f}", "-t", f"{dur_in:.3f}",
                "-i", clip["path"],
                "-map", "0:v", "-map", "1:a",
                "-vf", vf_audio, "-af", af] + enc + [seg_path]
    else:
        log(f"Skipping unknown clip kind: {clip.get('name')}")
        return False

    rc, _, err = run_quiet(args)
    if rc != 0:
        log(f"ffmpeg failed on {clip.get('name')}: {err.strip().splitlines()[-1] if err.strip() else 'unknown error'}")
        return False
    return True


def export_video(project, output_path, progress=None, log=None):
    """
    Render the whole project to output_path (MP4).
    progress: callable(fraction 0..1) or None. log: callable(str) or None.
    Returns (True, "") on success, (False, message) on failure.
    """
    progress = progress or (lambda f: None)
    log = log or (lambda s: None)
    clips = project.get("clips", [])
    if not clips:
        return False, "The timeline is empty — add at least one clip."

    width, height = target_resolution(project)
    total = project_total_duration(project)
    if total <= 0:
        return False, "Total duration is zero."

    tmpdir = tempfile.mkdtemp(prefix="porag-ve-")
    segments = []
    done = 0.0
    try:
        for i, clip in enumerate(clips):
            seg = os.path.join(tmpdir, f"seg{i:03d}.mp4")
            log(f"Rendering clip {i + 1}/{len(clips)}: {clip['name']}")
            if not build_segment(clip, width, height, seg, log):
                return False, f"Could not render clip: {clip['name']}"
            segments.append(seg)
            done += clip_output_duration(clip)
            progress(min(0.9, done / total * 0.9))

        listfile = os.path.join(tmpdir, "list.txt")
        with open(listfile, "w", encoding="utf-8") as fh:
            for seg in segments:
                fh.write(f"file '{seg}'\n")
        joined = os.path.join(tmpdir, "joined.mp4")
        rc, _, err = run_quiet(["ffmpeg", "-y", "-f", "concat", "-safe", "0",
                                "-i", listfile, "-c", "copy", joined])
        if rc != 0:
            return False, f"Joining clips failed: {err.strip().splitlines()[-1] if err.strip() else 'unknown error'}"
        progress(0.95)

        music = project.get("music") or {}
        music_path = music.get("path")
        if music_path and os.path.exists(music_path):
            log("Mixing background music…")
            mvol = float(music.get("volume", 0.4))
            rc, _, err = run_quiet([
                "ffmpeg", "-y", "-i", joined,
                "-stream_loop", "-1", "-i", music_path,
                "-filter_complex",
                f"[1:a]volume={mvol:.2f}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
                output_path,
            ])
            if rc != 0:
                return False, f"Mixing music failed: {err.strip().splitlines()[-1] if err.strip() else 'unknown error'}"
        else:
            rc, _, err = run_quiet(["ffmpeg", "-y", "-i", joined, "-c", "copy", output_path])
            if rc != 0:
                return False, f"Writing output failed: {err.strip().splitlines()[-1] if err.strip() else 'unknown error'}"
        progress(1.0)
        log("Export complete.")
        return True, ""
    finally:
        # Best-effort cleanup of temp segments.
        try:
            for name in os.listdir(tmpdir):
                os.unlink(os.path.join(tmpdir, name))
            os.rmdir(tmpdir)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

BG = "#191a1e"
PANEL = "#222329"
PANEL2 = "#2a2b33"
FIELD = "#1d1e24"
FG = "#e8e9ec"
MUTED = "#9a9ba3"
ACCENT = "#00bfa6"
BTN = "#33343d"
FONT = ("DejaVu Sans", 10)
FONT_B = ("DejaVu Sans", 10, "bold")
FONT_S = ("DejaVu Sans", 9)


def dark_button(parent, text, command, width=None):
    return tk.Button(parent, text=text, command=command, width=width,
                     bg=BTN, fg=FG, activebackground=ACCENT,
                     activeforeground="#06251f", relief="flat",
                     font=FONT_S, padx=8, pady=4, cursor="hand2")


class App:
    def __init__(self, root):
        self.root = root
        root.title(f"{APP_NAME} — Developed by Porag Apps")
        root.geometry("1340x840")
        root.minsize(1100, 700)
        root.configure(bg=BG)

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TCombobox", fieldbackground=FIELD, background=BTN,
                        foreground=FG)
        style.map("TCombobox",
                  fieldbackground=[("readonly", FIELD)],
                  foreground=[("readonly", FG)],
                  background=[("readonly", BTN)],
                  selectbackground=[("readonly", FIELD)],
                  selectforeground=[("readonly", FG)])
        style.configure("Accent.Horizontal.TProgressbar",
                        background=ACCENT, troughcolor=FIELD)

        self.media = []            # list of file paths
        self.clips = []            # list of clip dicts (timeline)
        self.selected = None       # selected timeline index
        self.music = {"path": None, "volume": 0.4}
        self.playhead = 0.0
        self.playing = False
        self._photo = None
        self._loading = False      # True while populating property widgets
        self._seek_job = None
        self._frame_png = os.path.join(tempfile.gettempdir(), "porag-ve-frame.png")

        self.status = tk.StringVar(value="Ready. Add media to begin.")
        self.time_label_var = tk.StringVar(value="0:00.0 / 0:00.0")
        self.total_var = tk.StringVar(value="Total: 0:00.0 • 0 clips")
        self.music_var = tk.StringVar(value="Music: none")

        self._build_menu()
        self._build_layout()
        self._show_placeholder("Import media and add clips to the timeline")

    # -- construction ------------------------------------------------------

    def _build_menu(self):
        menubar = tk.Menu(self.root, bg=PANEL, fg=FG, tearoff=0)
        filem = tk.Menu(menubar, tearoff=0, bg=PANEL, fg=FG)
        filem.add_command(label="New Project", command=self.new_project)
        filem.add_command(label="Open Media…", command=self.add_media_dialog)
        filem.add_separator()
        filem.add_command(label="Open Project…", command=self.open_project)
        filem.add_command(label="Save Project…", command=self.save_project)
        filem.add_separator()
        filem.add_command(label="Export Video…", command=self.on_export)
        filem.add_separator()
        filem.add_command(label="Exit", command=self.root.destroy)
        menubar.add_cascade(label="File", menu=filem)

        editm = tk.Menu(menubar, tearoff=0, bg=PANEL, fg=FG)
        editm.add_command(label="Add Selected Media to Timeline",
                          command=lambda: self.add_to_timeline())
        editm.add_command(label="Move Clip Earlier", command=lambda: self.move_clip(-1))
        editm.add_command(label="Move Clip Later", command=lambda: self.move_clip(1))
        editm.add_command(label="Remove Clip", command=self.remove_clip)
        menubar.add_cascade(label="Edit", menu=editm)

        helpm = tk.Menu(menubar, tearoff=0, bg=PANEL, fg=FG)
        helpm.add_command(label="About", command=self.about)
        menubar.add_cascade(label="Help", menu=helpm)
        self.root.config(menu=menubar)

    def _build_layout(self):
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)

        # ---- left: media library
        left = tk.Frame(self.root, bg=PANEL, width=240)
        left.grid(row=0, column=0, sticky="nsew", padx=(8, 4), pady=8)
        left.grid_propagate(False)
        tk.Label(left, text="Media Library", bg=PANEL, fg=FG, font=FONT_B,
                 anchor="w").pack(fill="x", padx=10, pady=(10, 4))
        self.media_list = tk.Listbox(left, bg=FIELD, fg=FG, font=FONT_S,
                                     selectbackground=ACCENT,
                                     selectforeground="#06251f", relief="flat",
                                     activestyle="none")
        self.media_list.pack(fill="both", expand=True, padx=10, pady=4)
        self.media_list.bind("<Double-Button-1>", lambda e: self.add_to_timeline())
        dark_button(left, "＋ Add Media", self.add_media_dialog).pack(fill="x", padx=10, pady=3)
        dark_button(left, "Add to Timeline →", lambda: self.add_to_timeline()).pack(fill="x", padx=10, pady=(0, 10))

        # ---- centre: preview
        centre = tk.Frame(self.root, bg=PANEL)
        centre.grid(row=0, column=1, sticky="nsew", padx=4, pady=8)
        tk.Label(centre, text="Preview", bg=PANEL, fg=FG, font=FONT_B,
                 anchor="w").pack(fill="x", padx=10, pady=(10, 4))
        self.preview = tk.Label(centre, bg="#000000", fg=MUTED, font=FONT_S)
        self.preview.pack(fill="both", expand=True, padx=10, pady=4)
        controls = tk.Frame(centre, bg=PANEL)
        controls.pack(fill="x", padx=10, pady=4)
        self.play_btn = dark_button(controls, "▶  Play", self.toggle_play, width=10)
        self.play_btn.pack(side="left")
        tk.Label(controls, textvariable=self.time_label_var, bg=PANEL,
                 fg=FG, font=FONT_S).pack(side="left", padx=10)
        self.seek = tk.Scale(centre, from_=0, to=0, resolution=0.1,
                             orient="horizontal", bg=PANEL, fg=FG,
                             highlightthickness=0, troughcolor=FIELD,
                             activebackground=ACCENT, showvalue=False,
                             command=self._on_seek)
        self.seek.pack(fill="x", padx=10, pady=(0, 10))

        # ---- right: output + properties
        right = tk.Frame(self.root, bg=PANEL, width=300)
        right.grid(row=0, column=2, sticky="nsew", padx=(4, 8), pady=8)
        right.grid_propagate(False)
        self._build_properties(right)

        # ---- bottom: timeline
        bottom = tk.Frame(self.root, bg=PANEL)
        bottom.grid(row=1, column=0, columnspan=3, sticky="ew", padx=8, pady=(0, 4))
        head = tk.Frame(bottom, bg=PANEL)
        head.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(head, text="Timeline", bg=PANEL, fg=FG, font=FONT_B).pack(side="left")
        tk.Label(head, textvariable=self.total_var, bg=PANEL, fg=MUTED,
                 font=FONT_S).pack(side="left", padx=12)
        dark_button(head, "Remove", self.remove_clip).pack(side="right", padx=2)
        dark_button(head, "Later ↓", lambda: self.move_clip(1)).pack(side="right", padx=2)
        dark_button(head, "Earlier ↑", lambda: self.move_clip(-1)).pack(side="right", padx=2)
        self.timeline_list = tk.Listbox(bottom, height=5, bg=FIELD, fg=FG,
                                        font=FONT_S, selectbackground=ACCENT,
                                        selectforeground="#06251f", relief="flat",
                                        activestyle="none")
        self.timeline_list.pack(fill="x", padx=10, pady=2)
        self.timeline_list.bind("<<ListboxSelect>>", self._on_timeline_select)

        music_row = tk.Frame(bottom, bg=PANEL)
        music_row.pack(fill="x", padx=10, pady=(2, 8))
        tk.Label(music_row, text="Music track:", bg=PANEL, fg=FG,
                 font=FONT_S).pack(side="left")
        tk.Label(music_row, textvariable=self.music_var, bg=PANEL, fg=MUTED,
                 font=FONT_S).pack(side="left", padx=6)
        dark_button(music_row, "Clear", self.clear_music).pack(side="right", padx=2)
        dark_button(music_row, "Set Music…", self.set_music_dialog).pack(side="right", padx=2)
        tk.Label(music_row, text="Vol", bg=PANEL, fg=MUTED, font=FONT_S).pack(side="right", padx=(8, 2))
        self.music_vol = tk.Scale(music_row, from_=0, to=100, orient="horizontal",
                                  length=110, bg=PANEL, fg=FG, highlightthickness=0,
                                  troughcolor=FIELD, activebackground=ACCENT,
                                  showvalue=False, command=self._on_music_vol)
        self.music_vol.set(40)
        self.music_vol.pack(side="right")

        # ---- status bar
        tk.Label(self.root, textvariable=self.status, bg=PANEL2, fg=MUTED,
                 font=FONT_S, anchor="w").grid(row=2, column=0, columnspan=3,
                                               sticky="ew", padx=0, pady=0)

    def _build_properties(self, parent):
        pad = {"padx": 10}
        tk.Label(parent, text="Output", bg=PANEL, fg=FG, font=FONT_B,
                 anchor="w").pack(fill="x", pady=(10, 2), **pad)
        tk.Label(parent, text="Resolution", bg=PANEL, fg=MUTED, font=FONT_S,
                 anchor="w").pack(fill="x", **pad)
        self.resolution_var = tk.StringVar(value="720p (1280x720)")
        res = ttk.Combobox(parent, textvariable=self.resolution_var,
                           values=list(RESOLUTIONS.keys()), state="readonly")
        res.pack(fill="x", pady=2, **pad)
        self.export_btn = tk.Button(parent, text="EXPORT VIDEO",
                                    command=self.on_export, bg=ACCENT,
                                    fg="#06251f", activebackground="#00d9bb",
                                    relief="flat", font=FONT_B, pady=6,
                                    cursor="hand2")
        self.export_btn.pack(fill="x", pady=(6, 2), **pad)
        self.progress = ttk.Progressbar(parent, mode="determinate", maximum=100,
                                        style="Accent.Horizontal.TProgressbar")
        self.progress.pack(fill="x", pady=(0, 6), **pad)

        tk.Frame(parent, bg=PANEL2, height=1).pack(fill="x", pady=4, **pad)
        tk.Label(parent, text="Clip Properties", bg=PANEL, fg=FG, font=FONT_B,
                 anchor="w").pack(fill="x", **pad)
        self.prop_hint = tk.Label(parent, text="Select a clip in the timeline.",
                                  bg=PANEL, fg=MUTED, font=FONT_S, anchor="w")
        self.prop_hint.pack(fill="x", **pad)

        def row(label):
            f = tk.Frame(parent, bg=PANEL)
            f.pack(fill="x", pady=2, **pad)
            tk.Label(f, text=label, bg=PANEL, fg=MUTED, font=FONT_S,
                     width=13, anchor="w").pack(side="left")
            return f

        f = row("Trim start (s)")
        self.trim_start_var = tk.StringVar(value="0.0")
        tk.Entry(f, textvariable=self.trim_start_var, bg=FIELD, fg=FG,
                 relief="flat", width=9).pack(side="left")
        tk.Label(f, text="end (s)", bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left", padx=4)
        self.trim_end_var = tk.StringVar(value="0.0")
        tk.Entry(f, textvariable=self.trim_end_var, bg=FIELD, fg=FG,
                 relief="flat", width=9).pack(side="left")
        for var in (self.trim_start_var, self.trim_end_var):
            var.trace_add("write", lambda *a: self._commit_props())

        f = row("Image length (s)")
        self.img_dur_var = tk.StringVar(value="3.0")
        tk.Entry(f, textvariable=self.img_dur_var, bg=FIELD, fg=FG,
                 relief="flat", width=9).pack(side="left")
        self.img_dur_var.trace_add("write", lambda *a: self._commit_props())

        f = row("Speed")
        self.speed_var = tk.StringVar(value="1.0")
        cb = ttk.Combobox(f, textvariable=self.speed_var, width=8,
                          values=["0.5", "1.0", "2.0"], state="readonly")
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._commit_props())
        tk.Label(f, text="Rotate", bg=PANEL, fg=MUTED, font=FONT_S).pack(side="left", padx=4)
        self.rotation_var = tk.StringVar(value="0")
        cb2 = ttk.Combobox(f, textvariable=self.rotation_var, width=6,
                           values=["0", "90", "180", "270"], state="readonly")
        cb2.pack(side="left")
        cb2.bind("<<ComboboxSelected>>", lambda e: self._commit_props())

        f = row("Volume %")
        self.volume_var = tk.IntVar(value=100)
        sc = tk.Scale(f, from_=0, to=150, orient="horizontal", length=150,
                      variable=self.volume_var, bg=PANEL, fg=FG,
                      highlightthickness=0, troughcolor=FIELD,
                      activebackground=ACCENT, showvalue=True, font=FONT_S)
        sc.pack(side="left")
        sc.bind("<ButtonRelease-1>", lambda e: self._commit_props())

        tk.Frame(parent, bg=PANEL2, height=1).pack(fill="x", pady=4, **pad)
        tk.Label(parent, text="Text Overlay", bg=PANEL, fg=FG, font=FONT_B,
                 anchor="w").pack(fill="x", **pad)
        f = row("Text")
        self.text_var = tk.StringVar(value="")
        tk.Entry(f, textvariable=self.text_var, bg=FIELD, fg=FG,
                 relief="flat", width=22).pack(side="left")
        self.text_var.trace_add("write", lambda *a: self._commit_props())
        f = row("Size / Position")
        self.text_size_var = tk.IntVar(value=42)
        tk.Spinbox(f, from_=14, to=120, textvariable=self.text_size_var,
                   bg=FIELD, fg=FG, width=5, relief="flat",
                   command=lambda: self._commit_props()).pack(side="left")
        self.text_pos_var = tk.StringVar(value="bottom")
        cb3 = ttk.Combobox(f, textvariable=self.text_pos_var, width=8,
                           values=["top", "centre", "bottom"], state="readonly")
        cb3.pack(side="left", padx=4)
        cb3.bind("<<ComboboxSelected>>", lambda e: self._commit_props())
        f = row("Colour")
        self.text_color_var = tk.StringVar(value="White")
        cb4 = ttk.Combobox(f, textvariable=self.text_color_var, width=12,
                           values=list(TEXT_COLORS.keys()), state="readonly")
        cb4.pack(side="left")
        cb4.bind("<<ComboboxSelected>>", lambda e: self._commit_props())

        tk.Frame(parent, bg=PANEL2, height=1).pack(fill="x", pady=4, **pad)
        tk.Label(parent, text="Filters", bg=PANEL, fg=FG, font=FONT_B,
                 anchor="w").pack(fill="x", **pad)
        self.bright_var = tk.IntVar(value=0)
        self.contrast_var = tk.IntVar(value=0)
        self.sat_var = tk.IntVar(value=0)
        for label, var in (("Brightness", self.bright_var),
                           ("Contrast", self.contrast_var),
                           ("Saturation", self.sat_var)):
            f = row(label)
            sc = tk.Scale(f, from_=-50, to=50, orient="horizontal", length=150,
                          variable=var, bg=PANEL, fg=FG, highlightthickness=0,
                          troughcolor=FIELD, activebackground=ACCENT,
                          showvalue=True, font=FONT_S)
            sc.pack(side="left")
            sc.bind("<ButtonRelease-1>", lambda e: self._commit_props())
        f = row("Preset")
        self.preset_var = tk.StringVar(value="None")
        cb5 = ttk.Combobox(f, textvariable=self.preset_var, width=12,
                           values=list(PRESET_FILTERS.keys()), state="readonly")
        cb5.pack(side="left")
        cb5.bind("<<ComboboxSelected>>", lambda e: self._commit_props())

    # -- project data ------------------------------------------------------

    def project_data(self):
        return {
            "clips": [dict(c) for c in self.clips],
            "music": dict(self.music),
            "resolution": self.resolution_var.get(),
        }

    def new_project(self):
        if self.clips and not messagebox.askyesno(
                "New Project", "Start a new project? Unsaved changes will be lost."):
            return
        self.clips = []
        self.media = []
        self.selected = None
        self.music = {"path": None, "volume": 0.4}
        self.music_var.set("Music: none")
        self.media_list.delete(0, "end")
        self.playhead = 0.0
        self.refresh_timeline()
        self.status.set("New project started.")

    def save_project(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("Porag Video Editor project", "*.json")],
            initialfile="project.json")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self.project_data(), fh, indent=2)
            self.status.set(f"Project saved: {path}")
        except OSError as exc:
            messagebox.showerror("Save failed", str(exc))

    def open_project(self):
        path = filedialog.askopenfilename(
            filetypes=[("Porag Video Editor project", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Open failed", str(exc))
            return
        self.clips = []
        self.media = []
        self.media_list.delete(0, "end")
        for clip in data.get("clips", []):
            if os.path.exists(clip.get("path", "")):
                self.clips.append(clip)
                if clip["path"] not in self.media:
                    self.media.append(clip["path"])
                    self.media_list.insert("end", clip["name"])
            else:
                self.status.set(f"Missing file skipped: {clip.get('name')}")
        self.music = data.get("music") or {"path": None, "volume": 0.4}
        if self.music.get("path"):
            self.music_var.set(f"Music: {os.path.basename(self.music['path'])}")
            self.music_vol.set(int(self.music.get("volume", 0.4) * 100))
        if data.get("resolution") in RESOLUTIONS:
            self.resolution_var.set(data["resolution"])
        self.selected = None
        self.playhead = 0.0
        self.refresh_timeline()
        self.status.set(f"Project loaded: {path}")

    # -- media & timeline ---------------------------------------------------

    def add_media_dialog(self):
        paths = filedialog.askopenfilenames(
            title="Add Media",
            filetypes=[("Media files",
                        "*.mp4 *.mkv *.mov *.avi *.webm *.m4v *.mp3 *.wav *.m4a "
                        "*.aac *.ogg *.flac *.png *.jpg *.jpeg *.bmp *.gif *.webp"),
                       ("All files", "*.*")])
        if paths:
            self.add_media_files(list(paths))

    def add_media_files(self, paths):
        added = 0
        for path in paths:
            if media_kind(path) is None:
                self.status.set(f"Unsupported file skipped: {os.path.basename(path)}")
                continue
            if path not in self.media:
                self.media.append(path)
                self.media_list.insert("end", os.path.basename(path))
                added += 1
        if added:
            self.status.set(f"Added {added} file(s) to the media library.")

    def add_to_timeline(self, media_index=None):
        if media_index is None:
            sel = self.media_list.curselection()
            if not sel:
                self.status.set("Select a file in the media library first.")
                return
            media_index = sel[0]
        if media_index < 0 or media_index >= len(self.media):
            return
        clip = new_clip(self.media[media_index])
        self.clips.append(clip)
        self.refresh_timeline(select=len(self.clips) - 1)
        self.playhead = sum(clip_output_duration(c) for c in self.clips[:-1])
        self.seek.set(self.playhead)
        self._update_time_label()
        self._grab_frame()
        self.status.set(f"Added to timeline: {clip['name']}")

    def refresh_timeline(self, select=None):
        self.timeline_list.delete(0, "end")
        for i, clip in enumerate(self.clips):
            tag = {"video": "VID", "audio": "AUD", "image": "IMG"}.get(clip["kind"], "?")
            self.timeline_list.insert(
                "end", f"{i + 1}. [{tag}] {clip['name']}  —  {clip_output_duration(clip):.1f}s")
        if select is not None and 0 <= select < len(self.clips):
            self.timeline_list.selection_set(select)
            self.selected = select
            self._populate_props()
        total = project_total_duration(self.project_data())
        self.total_var.set(f"Total: {fmt_time(total)} • {len(self.clips)} clips")
        self.seek.configure(to=max(total, 0.1))
        self._update_time_label()

    def _on_timeline_select(self, _event=None):
        sel = self.timeline_list.curselection()
        if not sel:
            return
        self.selected = sel[0]
        self._populate_props()
        # Jump the playhead to the start of the selected clip.
        start = sum(clip_output_duration(c) for c in self.clips[:self.selected])
        self.playhead = start
        self.seek.set(start)
        self._update_time_label()
        self._grab_frame()

    def move_clip(self, delta):
        if self.selected is None:
            return
        j = self.selected + delta
        if j < 0 or j >= len(self.clips):
            return
        self.clips[self.selected], self.clips[j] = self.clips[j], self.clips[self.selected]
        self.refresh_timeline(select=j)

    def remove_clip(self):
        if self.selected is None:
            return
        removed = self.clips.pop(self.selected)
        self.selected = None
        self.refresh_timeline()
        self.status.set(f"Removed from timeline: {removed['name']}")

    # -- properties ----------------------------------------------------------

    def _populate_props(self):
        if self.selected is None or self.selected >= len(self.clips):
            self.prop_hint.config(text="Select a clip in the timeline.")
            return
        clip = self.clips[self.selected]
        self._loading = True
        try:
            self.prop_hint.config(text=f"Editing: {clip['name']}")
            self.trim_start_var.set(f"{clip['trim_start']:.1f}")
            self.trim_end_var.set(f"{clip['trim_end']:.1f}")
            self.img_dur_var.set(f"{clip['image_duration']:.1f}")
            self.speed_var.set(str(clip["speed"]))
            self.rotation_var.set(str(clip["rotation"]))
            self.volume_var.set(int(clip["volume"] * 100))
            self.text_var.set(clip["text"])
            self.text_size_var.set(clip["text_size"])
            self.text_pos_var.set(clip["text_pos"])
            self.text_color_var.set(clip["text_color"])
            self.bright_var.set(clip["bright"])
            self.contrast_var.set(clip["contrast"])
            self.sat_var.set(clip["sat"])
            self.preset_var.set(clip["preset"])
        finally:
            self._loading = False

    def _commit_props(self):
        if self._loading or self.selected is None or self.selected >= len(self.clips):
            return
        clip = self.clips[self.selected]

        def fnum(var, default):
            try:
                return float(var.get())
            except (ValueError, tk.TclError):
                return default

        clip["trim_start"] = max(0.0, fnum(self.trim_start_var, clip["trim_start"]))
        clip["trim_end"] = max(0.0, fnum(self.trim_end_var, clip["trim_end"]))
        if clip["src_duration"]:
            clip["trim_end"] = min(clip["trim_end"], clip["src_duration"])
        if clip["trim_end"] <= clip["trim_start"]:
            clip["trim_end"] = clip["trim_start"] + 0.1
        clip["image_duration"] = max(0.5, fnum(self.img_dur_var, clip["image_duration"]))
        try:
            clip["speed"] = float(self.speed_var.get())
        except ValueError:
            pass
        try:
            clip["rotation"] = int(self.rotation_var.get())
        except ValueError:
            pass
        clip["volume"] = max(0.0, min(1.5, self.volume_var.get() / 100.0))
        clip["text"] = self.text_var.get()
        try:
            clip["text_size"] = max(10, min(160, int(self.text_size_var.get())))
        except (ValueError, tk.TclError):
            pass
        clip["text_pos"] = self.text_pos_var.get()
        clip["text_color"] = self.text_color_var.get()
        clip["bright"] = int(self.bright_var.get())
        clip["contrast"] = int(self.contrast_var.get())
        clip["sat"] = int(self.sat_var.get())
        clip["preset"] = self.preset_var.get()
        self.refresh_timeline(select=self.selected)

    # -- music ---------------------------------------------------------------

    def set_music_dialog(self):
        path = filedialog.askopenfilename(
            title="Choose background music",
            filetypes=[("Audio files", "*.mp3 *.wav *.m4a *.aac *.ogg *.flac"),
                       ("All files", "*.*")])
        if path:
            self.music["path"] = path
            self.music_var.set(f"Music: {os.path.basename(path)}")
            self.status.set(f"Background music set: {os.path.basename(path)}")

    def clear_music(self):
        self.music["path"] = None
        self.music_var.set("Music: none")

    def _on_music_vol(self, value):
        self.music["volume"] = float(value) / 100.0

    # -- preview ---------------------------------------------------------------

    def _update_time_label(self):
        total = project_total_duration(self.project_data())
        self.time_label_var.set(f"{fmt_time(self.playhead)} / {fmt_time(total)}")

    def _on_seek(self, value):
        self.playhead = float(value)
        self._update_time_label()
        if self._seek_job:
            self.root.after_cancel(self._seek_job)
        self._seek_job = self.root.after(130, self._grab_frame)

    def toggle_play(self):
        if self.playing:
            self.playing = False
            self.play_btn.config(text="▶  Play")
            return
        total = project_total_duration(self.project_data())
        if total <= 0:
            self.status.set("Add clips to the timeline to preview.")
            return
        if self.playhead >= total:
            self.playhead = 0.0
        self.playing = True
        self.play_btn.config(text="⏸  Pause")
        self._play_tick()

    def _play_tick(self):
        if not self.playing:
            return
        total = project_total_duration(self.project_data())
        self.playhead += 0.15
        if self.playhead >= total:
            self.playhead = total
            self.playing = False
            self.play_btn.config(text="▶  Play")
        self.seek.set(self.playhead)
        self._update_time_label()
        self._grab_frame()
        if self.playing:
            self.root.after(150, self._play_tick)

    def _clip_at(self, t):
        """Return (clip, source_time) for a global timeline time t."""
        acc = 0.0
        for clip in self.clips:
            dur = clip_output_duration(clip)
            if t < acc + dur or clip is self.clips[-1]:
                local = max(0.0, t - acc)
                if clip["kind"] == "image":
                    return clip, 0.0
                src = clip["trim_start"] + local * float(clip["speed"])
                return clip, min(src, max(clip["trim_start"], clip["trim_end"] - 0.05))
            acc += dur
        return None, 0.0

    def _show_placeholder(self, text):
        img = Image.new("RGB", (520, 292), (16, 16, 20))
        draw = ImageDraw.Draw(img)
        draw.text((20, 130), text, fill=(150, 150, 160))
        self._photo = ImageTk.PhotoImage(img)
        self.preview.config(image=self._photo, text="")

    def _grab_frame(self):
        if not self.clips:
            self._show_placeholder("Import media and add clips to the timeline")
            return
        clip, src_t = self._clip_at(self.playhead)
        if clip is None:
            return
        img = None
        try:
            if clip["kind"] == "image":
                img = Image.open(clip["path"]).convert("RGB")
            elif clip["kind"] == "audio":
                img = Image.new("RGB", (520, 292), (16, 16, 20))
                draw = ImageDraw.Draw(img)
                draw.text((20, 130), f"Audio: {clip['name']}", fill=(150, 150, 160))
            else:
                rc, _, _ = run_quiet([
                    "ffmpeg", "-y", "-ss", f"{src_t:.2f}", "-i", clip["path"],
                    "-frames:v", "1", "-vf", "scale=520:-2", self._frame_png])
                if rc == 0 and os.path.exists(self._frame_png):
                    img = Image.open(self._frame_png).convert("RGB")
        except Exception:  # noqa: BLE001
            img = None
        if img is None:
            self._show_placeholder(clip["name"])
            return
        img.thumbnail((520, 292))
        self._photo = ImageTk.PhotoImage(img)
        self.preview.config(image=self._photo, text="")

    # -- export ----------------------------------------------------------------

    def on_export(self):
        if not self.clips:
            messagebox.showwarning("Nothing to export",
                                   "Add at least one clip to the timeline first.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".mp4", filetypes=[("MP4 video", "*.mp4")],
            initialfile="porag-video.mp4")
        if path:
            self.start_export(path)

    def start_export(self, output_path):
        project = self.project_data()
        self.export_btn.config(state="disabled")
        self.progress["value"] = 0
        self.status.set("Exporting…")

        def work():
            ok, msg = export_video(
                project, output_path,
                progress=lambda f: self.root.after(0, self._set_progress, f),
                log=lambda s: self.root.after(0, self.status.set, s))
            self.root.after(0, self._export_done, ok, msg, output_path)

        threading.Thread(target=work, daemon=True).start()

    def _set_progress(self, fraction):
        self.progress["value"] = int(fraction * 100)

    def _export_done(self, ok, msg, output_path):
        self.export_btn.config(state="normal")
        if ok:
            self.progress["value"] = 100
            self.status.set(f"Exported: {output_path}")
            messagebox.showinfo("Export complete",
                                f"Your video is ready:\n{output_path}")
        else:
            self.progress["value"] = 0
            self.status.set("Export failed.")
            messagebox.showerror("Export failed", msg)

    # -- misc --------------------------------------------------------------------

    def about(self):
        messagebox.showinfo(
            "About",
            f"{APP_NAME} v{APP_VERSION}\n\n"
            "A free video editor: trim, text overlays, filters, speed,\n"
            "background music and HD export — every feature included,\n"
            "nothing locked, no ads.\n\n"
            "Developed by Porag Apps.")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
