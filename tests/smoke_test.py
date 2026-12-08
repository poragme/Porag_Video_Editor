#!/usr/bin/env python3
"""Headless smoke test for Porag Video Editor (run under xvfb-run)."""
import json
import os
import subprocess
import sys
import tkinter as tk

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import porag_video_editor as pve  # noqa: E402

TEST = "/tmp/pve_test"
OUT = os.path.join(TEST, "export_out.mp4")


def main():
    for name in ("clip1.mp4", "clip2.mp4", "img.png", "music.wav"):
        assert os.path.exists(os.path.join(TEST, name)), f"missing test media {name}"

    root = tk.Tk()
    app = pve.App(root)
    root.update_idletasks()

    app.add_media_files([os.path.join(TEST, "clip1.mp4"),
                         os.path.join(TEST, "clip2.mp4"),
                         os.path.join(TEST, "img.png")])
    assert len(app.media) == 3, app.media
    app.add_to_timeline(0)
    app.add_to_timeline(1)
    app.add_to_timeline(2)
    assert len(app.clips) == 3

    # Clip 1: trim to 4 s, add a text overlay.
    app.clips[0]["trim_start"] = 0.0
    app.clips[0]["trim_end"] = 4.0
    app.clips[0]["text"] = "Hello Porag"
    app.clips[0]["text_pos"] = "top"
    # Clip 2: double speed -> 2.5 s.
    app.clips[1]["speed"] = 2.0
    # Clip 3 (image): default 3 s.
    app.resolution_var.set("720p (1280x720)")
    app.music["path"] = os.path.join(TEST, "music.wav")
    app.music["volume"] = 0.4

    project = app.project_data()
    total = pve.project_total_duration(project)
    print(f"expected total duration: {total:.2f}s")
    assert abs(total - 9.5) < 0.2, total

    if os.path.exists(OUT):
        os.unlink(OUT)
    ok, msg = pve.export_video(project, OUT,
                               progress=lambda f: print(f"progress {f:.2f}"),
                               log=lambda s: print("log:", s))
    print("export ok:", ok, msg)
    assert ok, msg
    assert os.path.exists(OUT) and os.path.getsize(OUT) > 100_000

    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type:format=duration",
                          "-of", "json", OUT],
                         capture_output=True, text=True).stdout
    data = json.loads(out)
    dur = float(data["format"]["duration"])
    types = sorted(s["codec_type"] for s in data["streams"])
    print(f"output duration: {dur:.2f}s, streams: {types}")
    assert abs(dur - 9.5) <= 1.5, dur
    assert "video" in types and "audio" in types, types

    # Project save/load round-trip.
    proj_file = os.path.join(TEST, "proj.json")
    with open(proj_file, "w", encoding="utf-8") as fh:
        json.dump(project, fh)
    with open(proj_file, encoding="utf-8") as fh:
        loaded = json.load(fh)
    assert len(loaded["clips"]) == 3 and loaded["music"]["path"].endswith("music.wav")

    root.destroy()
    print("SMOKE OK")


if __name__ == "__main__":
    main()
