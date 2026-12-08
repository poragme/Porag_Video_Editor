#!/usr/bin/env python3
"""Test the INSTALLED copy of Porag Video Editor 2.0 (run under xvfb-run).

Imports the app from /usr/lib/porag-video-editor with only the bundled
PySide6 on the path, builds the demo project, verifies the bundled
ffmpeg is the one being used, plays the proxy with QMediaPlayer, and
writes the release screenshots from the installed app.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, "/usr/lib/porag-video-editor/pyside6")
sys.path.insert(0, "/usr/lib/porag-video-editor")

WORK = "/tmp/pve_test"
SHOTS = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "screenshots")


def main():
    import porag_video_editor_qt as app_mod
    print("app file:", app_mod.__file__)
    print("ffmpeg in use:", app_mod.FFMPEG)
    assert app_mod.__file__.startswith("/usr/lib/porag-video-editor/")
    assert "ffmpeg-static" in app_mod.FFMPEG, "bundled ffmpeg not used!"

    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QUrl
    app = QApplication(sys.argv)
    app.setStyleSheet(app_mod.QSS)
    win = app_mod.MainWindow()
    win.show()
    app.processEvents()
    print("library items found:", win.lib_list.count())
    assert win.lib_list.count() >= 20, "built-in library not populated"

    c1, c2, img, mus = (f"{WORK}/clip1.mp4", f"{WORK}/clip2.mp4",
                        f"{WORK}/still.png", f"{WORK}/music.mp3")
    for path in (c1, c2, img, mus):
        win._add_media(app_mod.probe_media(path))
    for path in (c1, c2, img):
        win._use_media(app_mod.probe_media(path))
    win.set_music(app_mod.probe_media(mus))
    clips = win.project["clips"]
    clips[0]["tout"] = 4.0
    clips[0]["transition"] = "fade"
    clips[0]["transition_dur"] = 0.5
    clips[1]["speed"] = 2.0
    win.project["music"]["fade_out"] = 2.0
    win.timeline.set_playhead(4.5)
    win.split_at_playhead()
    win.add_text()
    win.project["texts"][-1].update(
        {"text": "Hello Porag", "start": 0.5, "duration": 3.0})
    win.add_text()
    win.project["texts"][-1].update(
        {"text": "Second Title", "start": 5.0, "duration": 3.0,
         "position": "top", "color": "#FFD500"})
    win.refresh_all()

    # quick export through the installed (bundled) ffmpeg 7.0.2
    ok, msg = app_mod.render_project(win.project_snapshot(),
                                     f"{WORK}/installed_out.mp4",
                                     size=(1280, 720), crf=23)
    print("installed export:", ok, msg if not ok else "")
    assert ok
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", f"{WORK}/installed_out.mp4"],
        capture_output=True, text=True)
    print("installed export duration:", out.stdout.strip())

    # playback probe on the installed copy
    win.player.setSource(QUrl.fromLocalFile(f"{WORK}/installed_out.mp4"))
    win.player.play()
    t0 = time.time()
    pos = 0
    while time.time() - t0 < 6:
        app.processEvents()
        pos = max(pos, win.player.position())
        if pos > 800:
            break
        time.sleep(0.05)
    win.player.stop()
    print("installed playback position:", pos)
    assert pos > 800, "QMediaPlayer did not advance on installed copy"

    # screenshots from the installed app
    win.resize(1440, 900)
    win.zoom_slider.setValue(26)
    win.timeline.selected = ("clip", win.project["clips"][0]["id"])
    win._refresh_props()
    win.props.setCurrentIndex(0)
    win.timeline.set_playhead(2.0, emit=True)
    win.update_still()
    app.processEvents()
    time.sleep(0.4)
    app.processEvents()
    win.grab().save(os.path.join(SHOTS, "01-main-ui.png"))
    win.props.setCurrentIndex(3)
    app.processEvents()
    win.grab().save(os.path.join(SHOTS, "02-properties-filters.png"))
    dlg = app_mod.ExportDialog(win, win)
    dlg.show()
    app.processEvents()
    time.sleep(0.3)
    app.processEvents()
    dlg.grab().save(os.path.join(SHOTS, "03-export.png"))
    dlg.close()
    print("installed screenshots written to", SHOTS)
    print("INSTALLED TEST: ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
