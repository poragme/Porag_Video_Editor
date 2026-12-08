#!/usr/bin/env python3
"""Headless test for Porag Video Editor 2.0 (run under xvfb-run).

Drives the real Qt GUI classes: builds a project with 3 clips, splits one,
adds a transition and 2 text overlays, sets music with fade-out, renders a
proxy, exports 720p and a 9:16 blurred-fill version, and verifies the
outputs with ffprobe. Also probes QMediaPlayer playback and writes
screenshots of the GUI.
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

WORK = "/tmp/pve_test"
os.makedirs(WORK, exist_ok=True)
RESULTS = {}


def note(name, ok, detail=""):
    RESULTS[name] = (bool(ok), detail)
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")


def make_media():
    def run(cmd):
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    c1 = f"{WORK}/clip1.mp4"
    if not os.path.exists(c1):
        run(["ffmpeg", "-y", "-f", "lavfi", "-i",
             "testsrc2=s=640x360:r=30", "-f", "lavfi", "-i",
             "sine=frequency=440:duration=6", "-t", "6", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-c:a", "aac", c1])
    c2 = f"{WORK}/clip2.mp4"
    if not os.path.exists(c2):
        run(["ffmpeg", "-y", "-f", "lavfi", "-i",
             "smptebars=s=640x360:r=30", "-f", "lavfi", "-i",
             "sine=frequency=660:duration=6", "-t", "6", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-c:a", "aac", c2])
    img = f"{WORK}/still.png"
    if not os.path.exists(img):
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (640, 360), (30, 90, 60))
        d = ImageDraw.Draw(im)
        d.ellipse([220, 80, 420, 280], fill=(250, 200, 80))
        im.save(img)
    mus = f"{WORK}/music.mp3"
    if not os.path.exists(mus):
        run(["ffmpeg", "-y", "-f", "lavfi", "-i",
             "sine=frequency=220:duration=20", "-c:a", "libmp3lame", mus])
    return c1, c2, img, mus


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
         "-show_streams", path], capture_output=True, text=True)
    data = json.loads(out.stdout)
    dur = float(data["format"]["duration"])
    streams = [(s["codec_type"], s.get("width"), s.get("height"))
               for s in data["streams"]]
    return dur, streams


def main():
    c1, c2, img, mus = make_media()
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")

    import porag_video_editor_qt as app_mod
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QUrl

    app = QApplication(sys.argv)
    app.setStyleSheet(app_mod.QSS)
    win = app_mod.MainWindow()
    win.show()
    app.processEvents()

    # ---- build the project through the GUI's own methods
    for path in (c1, c2, img, mus):
        win._add_media(app_mod.probe_media(path))
    for path in (c1, c2, img):
        win._use_media(app_mod.probe_media(path))
    win.set_music(app_mod.probe_media(mus))
    clips = win.project["clips"]
    note("clips_added", len(clips) == 3, f"({len(clips)} clips)")

    # trim clip1 to 4s, speed clip2 to 2x (6s -> 3s), image stays 3s
    clips[0]["tout"] = 4.0
    clips[1]["speed"] = 2.0
    clips[1]["transition"] = "none"
    clips[0]["transition"] = "fade"
    clips[0]["transition_dur"] = 0.5
    music = win.project["music"]
    music["volume"] = 0.5
    music["fade_out"] = 2.0

    # Expected total from the probed sources: clip1 trimmed to 4s, a 0.5s
    # transition, clip2 (probed duration) at 2x speed, image 3s.
    expected = 4.0 - 0.5 + clips[1]["src_duration"] / 2.0 + 3.0
    # clip2 starts at 3.5; split it 1s into its timeline span.
    starts, total = app_mod.timeline_layout(win.project)
    note("layout_before_split", abs(total - expected) < 0.05,
         f"total={total} expected={expected}")
    win.timeline.set_playhead(4.5)
    win.split_at_playhead()
    note("split", len(win.project["clips"]) == 4,
         f"({len(win.project['clips'])} clips after split)")
    starts, total = app_mod.timeline_layout(win.project)
    note("layout_after_split", abs(total - expected) < 0.05, f"total={total}")

    # two text overlays
    win.add_text()
    t1 = win.project["texts"][-1]
    t1.update({"text": "Hello Porag", "start": 0.5, "duration": 3.0,
               "position": "bottom"})
    win.add_text()
    t2 = win.project["texts"][-1]
    t2.update({"text": "Second Title", "start": 5.0, "duration": 3.0,
               "position": "top", "color": "#FFD500"})
    win.refresh_all()
    note("texts_added", len(win.project["texts"]) == 2)

    # undo/redo smoke check
    n_clips = len(win.project["clips"])
    win.undo()
    undone = len(win.project["texts"]) == 1
    win.redo()
    note("undo_redo", undone and len(win.project["texts"]) == 2
         and len(win.project["clips"]) == n_clips)

    # ---- proxy render (through the same engine the GUI button uses)
    ok, msg = app_mod.render_project(win.project_snapshot(),
                                     f"{WORK}/proxy.mp4", size=(854, 480),
                                     crf=26)
    note("proxy_render", ok, msg if not ok else "")
    if ok:
        dur, streams = probe(f"{WORK}/proxy.mp4")
        note("proxy_duration", abs(dur - expected) <= 1.5, f"({dur:.2f}s)")

    # ---- QMediaPlayer playback probe
    if app_mod.HAS_MULTIMEDIA and win.player is not None:
        try:
            win.player.setSource(QUrl.fromLocalFile(f"{WORK}/proxy.mp4"))
            win.player.play()
            t0 = time.time()
            played_ms = 0
            while time.time() - t0 < 6:
                app.processEvents()
                played_ms = max(played_ms, win.player.position())
                if played_ms > 800:
                    break
                time.sleep(0.05)
            win.player.stop()
            note("mediaplayer_playback", played_ms > 800,
                 f"(position reached {played_ms} ms)")
        except Exception as exc:
            note("mediaplayer_playback", False, f"({exc})")
    else:
        note("mediaplayer_playback", False, "(no Qt Multimedia)")

    # ---- export 720p
    ok, msg = app_mod.render_project(win.project_snapshot(),
                                     f"{WORK}/out720.mp4", size=(1280, 720),
                                     crf=21)
    note("export_720p", ok, msg if not ok else "")
    if ok:
        dur, streams = probe(f"{WORK}/out720.mp4")
        kinds = [s[0] for s in streams]
        note("export_720p_duration", abs(dur - expected) <= 1.5,
             f"({dur:.2f}s)")
        note("export_720p_streams", "video" in kinds and "audio" in kinds,
             f"({kinds})")

    # ---- export 9:16 blurred fill
    ok, msg = app_mod.render_project(win.project_snapshot(),
                                     f"{WORK}/out916.mp4", size=(1080, 1920),
                                     crf=21, fit_override="blur")
    note("export_916", ok, msg if not ok else "")
    if ok:
        dur, streams = probe(f"{WORK}/out916.mp4")
        vids = [s for s in streams if s[0] == "video"]
        note("export_916_size", vids and vids[0][1] == 1080
             and vids[0][2] == 1920, f"({vids})")
        note("export_916_duration", abs(dur - expected) <= 1.5,
             f"({dur:.2f}s)")

    # ---- GIF export smoke check
    ok, msg = app_mod.render_project(win.project_snapshot(),
                                     f"{WORK}/out.gif", size=(640, 360),
                                     crf=23, gif=True)
    note("export_gif", ok and os.path.getsize(f"{WORK}/out.gif") > 10000,
         msg if not ok else "")

    # ---- screenshots of the real GUI
    shots = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "screenshots")
    os.makedirs(shots, exist_ok=True)
    win.resize(1440, 900)
    win.zoom_slider.setValue(26)
    win.timeline.selected = ("clip", win.project["clips"][0]["id"])
    win._refresh_props()
    win.props.setCurrentIndex(0)  # Clip tab
    win.timeline.set_playhead(2.0, emit=True)
    win.update_still()
    app.processEvents()
    time.sleep(0.4)
    app.processEvents()
    win.grab().save(os.path.join(shots, "01-main-ui.png"))
    win.props.setCurrentIndex(3)  # Effects
    app.processEvents()
    win.grab().save(os.path.join(shots, "02-properties-filters.png"))
    dlg = app_mod.ExportDialog(win, win)
    dlg.show()
    app.processEvents()
    time.sleep(0.3)
    app.processEvents()
    dlg.grab().save(os.path.join(shots, "03-export.png"))
    dlg.close()
    note("screenshots", all(
        os.path.getsize(os.path.join(shots, f)) > 20000
        for f in ("01-main-ui.png", "02-properties-filters.png",
                  "03-export.png")))

    failed = [k for k, (ok_, _d) in RESULTS.items() if not ok_]
    print("SUMMARY:", "ALL PASS" if not failed else f"FAILURES: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
