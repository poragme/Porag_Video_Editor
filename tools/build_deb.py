#!/usr/bin/env python3
"""Build porag-video-editor_2.0.0_all.deb (standalone bundle).

Layout inside the package:
  /usr/lib/porag-video-editor/porag_video_editor_qt.py   the app
  /usr/lib/porag-video-editor/icons/                     UI icons
  /usr/lib/porag-video-editor/library/                   sample media + fonts
  /usr/lib/porag-video-editor/pyside6/                   bundled Qt runtime
  /usr/lib/porag-video-editor/ffmpeg-static/             bundled ffmpeg 7.0.2
  /usr/bin/porag-video-editor                            launcher
  /usr/share/applications/porag-video-editor.desktop
  /usr/share/icons/hicolor/512x512/apps/porag-video-editor.png

Run tools/prepare_bundle.py first.
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGE = os.path.join(ROOT, "deb-stage-v2")
APP_LIB = os.path.join(STAGE, "usr", "lib", "porag-video-editor")
DEB_OUT = os.path.join(ROOT, "porag-video-editor_2.0.0_all.deb")

CONTROL = """\
Package: porag-video-editor
Version: 2.0.0
Section: video
Priority: optional
Architecture: all
Depends: python3, python3-pil, libgl1, libegl1, libxkbcommon0, libxkbcommon-x11-0, libfontconfig1, libglib2.0-0, libdbus-1-3, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, libxcb-xkb1, libpulse0, libasound2
Maintainer: Porag Apps <poragme@users.noreply.github.com>
Description: Porag Video Editor 2.0 — free video editor by Porag Apps
 A free, full-featured video editor with a modern Qt interface:
 visual timeline with thumbnails, split, transitions, a text track,
 real playback preview, per-clip effects and fades, a background-music
 track, a built-in sample library, and HD export (720p, 1080p, 9:16
 Shorts with blurred-background fill, 1:1 square and GIF) powered by a
 bundled ffmpeg. Qt (PySide6) and ffmpeg are bundled — the listed
 system libraries are only the standard graphics/audio libraries Qt
 needs, and apt installs them automatically.
 Every feature is included — there is no premium version, nothing
 is locked and there are no ads.
"""

LAUNCHER = """\
#!/bin/sh
# Porag Video Editor 2.0 launcher — uses the bundled PySide6 runtime.
PVE_HOME=/usr/lib/porag-video-editor
PYTHONPATH="$PVE_HOME/pyside6${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONPATH
QT_PLUGIN_PATH="$PVE_HOME/pyside6/PySide6/Qt/plugins${QT_PLUGIN_PATH:+:$QT_PLUGIN_PATH}"
export QT_PLUGIN_PATH
exec python3 "$PVE_HOME/porag_video_editor_qt.py" "$@"
"""

DESKTOP = """\
[Desktop Entry]
Type=Application
Name=Porag Video Editor
Comment=Free video editor — visual timeline, transitions, text, effects, music and HD export
Exec=porag-video-editor
Icon=porag-video-editor
Categories=AudioVideo;Video;AudioVideoEditing;
Terminal=false
StartupNotify=true
"""


def copy_tree(src, dst):
    shutil.copytree(src, dst, symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def main():
    bundle = os.path.join(ROOT, "bundle")
    if not os.path.isdir(os.path.join(bundle, "pyside6")):
        print("bundle missing — run tools/prepare_bundle.py first")
        return 1
    shutil.rmtree(STAGE, ignore_errors=True)
    os.makedirs(APP_LIB)
    shutil.copy2(os.path.join(ROOT, "porag_video_editor_qt.py"), APP_LIB)
    copy_tree(os.path.join(ROOT, "icons"), os.path.join(APP_LIB, "icons"))
    copy_tree(os.path.join(ROOT, "library"),
              os.path.join(APP_LIB, "library"))
    copy_tree(os.path.join(bundle, "pyside6"),
              os.path.join(APP_LIB, "pyside6"))
    has_ff = os.path.isdir(os.path.join(bundle, "ffmpeg-static"))
    if has_ff:
        copy_tree(os.path.join(bundle, "ffmpeg-static"),
                  os.path.join(APP_LIB, "ffmpeg-static"))

    bin_dir = os.path.join(STAGE, "usr", "bin")
    os.makedirs(bin_dir)
    launcher = os.path.join(bin_dir, "porag-video-editor")
    with open(launcher, "w") as fh:
        fh.write(LAUNCHER)
    os.chmod(launcher, 0o755)

    apps_dir = os.path.join(STAGE, "usr", "share", "applications")
    os.makedirs(apps_dir)
    with open(os.path.join(apps_dir, "porag-video-editor.desktop"),
              "w") as fh:
        fh.write(DESKTOP)
    icon_dir = os.path.join(STAGE, "usr", "share", "icons", "hicolor",
                            "512x512", "apps")
    os.makedirs(icon_dir)
    shutil.copy2(os.path.join(ROOT, "porag-video-editor.png"),
                 os.path.join(icon_dir, "porag-video-editor.png"))

    debian = os.path.join(STAGE, "DEBIAN")
    os.makedirs(debian)
    control = CONTROL
    if not has_ff:
        control = control.replace(
            "libpulse0, libasound2",
            "libpulse0, libasound2, ffmpeg")
    with open(os.path.join(debian, "control"), "w") as fh:
        fh.write(control)

    # the workspace umask leaves setgid bits (2770) that dpkg-deb rejects
    for base, dirs, _files in os.walk(STAGE):
        os.chmod(base, 0o755)
    os.chmod(debian, 0o755)

    if os.path.exists(DEB_OUT):
        os.remove(DEB_OUT)
    subprocess.run(["dpkg-deb", "--build", "--root-owner-group", STAGE,
                    DEB_OUT], check=True)
    size = os.path.getsize(DEB_OUT)
    print(f"built {DEB_OUT}: {size} bytes ({size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
