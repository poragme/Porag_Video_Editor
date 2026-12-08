#!/usr/bin/env python3
"""Take screenshots of the running app (run with DISPLAY set to an Xvfb display)."""
import os
import subprocess
import sys
import tkinter as tk

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import porag_video_editor as pve  # noqa: E402

TEST = "/tmp/pve_test"
SHOTS = os.path.join(os.path.dirname(__file__), "..", "screenshots")
DISPLAY = os.environ.get("DISPLAY", ":99")


def grab(name):
    path = os.path.join(SHOTS, name)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "x11grab",
                    "-video_size", "1400x900", "-i", DISPLAY,
                    "-frames:v", "1", path], check=False)
    print("shot:", path, os.path.getsize(path) if os.path.exists(path) else "MISSING")


def main():
    root = tk.Tk()
    app = pve.App(root)
    app.add_media_files([os.path.join(TEST, "clip1.mp4"),
                         os.path.join(TEST, "clip2.mp4"),
                         os.path.join(TEST, "img.png")])
    app.add_to_timeline(0)
    app.add_to_timeline(1)
    app.add_to_timeline(2)
    app.clips[0]["text"] = "Hello Porag"
    app.clips[0]["trim_end"] = 4.0
    app.music["path"] = os.path.join(TEST, "music.wav")
    app.music_var.set("Music: music.wav")
    app.refresh_timeline(select=0)
    app.playhead = 0.0
    app.seek.set(0)
    app._update_time_label()
    app._grab_frame()
    root.update()

    def shot_a():
        grab("01-main-ui.png")
        # Select clip 1 and dial in some filter values for the properties shot.
        app.timeline_list.selection_clear(0, "end")
        app.timeline_list.selection_set(0)
        app._on_timeline_select()
        app.preset_var.set("Vintage")
        app.bright_var.set(10)
        app.contrast_var.set(15)
        app.sat_var.set(-10)
        app._commit_props()
        root.after(1200, shot_b)

    def shot_b():
        grab("02-properties-filters.png")
        # Kick off a real export; screenshot while progress / done dialog shows.
        app.start_export(os.path.join(TEST, "shots_export.mp4"))
        root.after(5000, shot_c)

    def shot_c():
        grab("03-export.png")
        root.after(600, lambda: os._exit(0))

    root.after(1600, shot_a)
    root.mainloop()


if __name__ == "__main__":
    main()
