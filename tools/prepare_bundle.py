#!/usr/bin/env python3
"""Prepare the trimmed PySide6 + static ffmpeg bundle for the .deb.

Copies PySide6/shiboken6 from the pip user site into ./bundle/pyside6,
removing modules the editor never uses (WebEngine, Pdf, 3D, Charts, QML
tooling, translations...), and copies the static ffmpeg/ffprobe binaries
into ./bundle/ffmpeg-static when they have been downloaded to /tmp/ffstatic.
"""
import glob
import os
import shutil
import site
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLE = os.path.join(ROOT, "bundle")
SITE = site.getusersitepackages()

REMOVE_PYSIDE_PATTERNS = [
    # python binding modules we never import
    "QtWebEngine*", "QtPdf*", "QtCharts*", "QtDataVisualization*",
    "Qt3D*", "QtQuick3D*", "QtGraphs*", "QtDesigner*", "QtUiTools*",
    "QtTest*", "QtSql*", "QtHelp*", "QtRemoteObjects*", "QtScxml*",
    "QtSensors*", "QtSerialPort*", "QtTextToSpeech*", "QtVirtualKeyboard*",
    "QtWebSockets*", "QtWebChannel*", "QtPositioning*", "QtLocation*",
    "QtBluetooth*", "QtNfc*", "QtPrintSupport*", "QtQml*", "QtQuick*",
    "QtSpatialAudio*", "QtStateMachine*", "QtNetworkAuth*",
    # dev tools shipped in the wheel
    "qmlls", "qmlformat", "assistant", "designer", "linguist", "uic",
    "rcc", "qmake", "qt.conf.orig",
]
REMOVE_QT_LIB_PATTERNS = [
    "libQt6WebEngine*", "libQt6Pdf*", "libQt6Quick3D*", "libQt63D*",
    "libQt6Charts*", "libQt6DataVisualization*", "libQt6Graphs*",
    "libQt6Designer*", "libQt6Sql*",
    # NOTE: libQt6Qml/libQt6Quick core libs must stay — the QtMultimedia
    # FFmpeg backend plugin links them. Only the satellite modules go.
    "libQt6QmlCompiler*", "libQt6QmlCore*", "libQt6QmlLocalStorage*",
    "libQt6QmlXmlListModel*", "libQt6QuickControls2*",
    "libQt6QuickDialogs2*", "libQt6QuickLayouts*", "libQt6QuickParticles*",
    "libQt6QuickShapes*", "libQt6QuickTest*", "libQt6QuickTimeline*",
    "libQt6QuickVectorImage*", "libQt6QuickTemplates2*",
    "libQt6Test*", "libQt6Help*", "libQt6RemoteObjects*", "libQt6Scxml*",
    "libQt6Sensors*", "libQt6SerialPort*", "libQt6TextToSpeech*",
    "libQt6VirtualKeyboard*", "libQt6WebSockets*", "libQt6WebChannel*",
    "libQt6Positioning*", "libQt6Location*", "libQt6Bluetooth*",
    "libQt6Nfc*", "libQt6PrintSupport*", "libQt6UiTools*",
    "libQt6SpatialAudio*", "libQt6StateMachine*", "libQt6NetworkAuth*",
    "libQt6MultimediaQuick*",
]
REMOVE_PLUGIN_DIRS = ["tls", "networkinformation", "printsupport",
                      "designer", "platformthemes", "sqldrivers"]


def remove(pattern):
    for path in glob.glob(pattern):
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass


def main():
    src_pyside = os.path.join(SITE, "PySide6")
    src_shiboken = os.path.join(SITE, "shiboken6")
    if not os.path.isdir(src_pyside):
        print("PySide6 not found in", SITE)
        return 1
    dest_root = os.path.join(BUNDLE, "pyside6")
    shutil.rmtree(dest_root, ignore_errors=True)
    os.makedirs(dest_root)
    print("copying PySide6 (this is ~670 MB before trimming)…")
    shutil.copytree(src_pyside, os.path.join(dest_root, "PySide6"),
                    symlinks=True)
    shutil.copytree(src_shiboken, os.path.join(dest_root, "shiboken6"),
                    symlinks=True)
    pyside = os.path.join(dest_root, "PySide6")
    for pat in REMOVE_PYSIDE_PATTERNS:
        remove(os.path.join(pyside, pat))
    qt = os.path.join(pyside, "Qt")
    for pat in REMOVE_QT_LIB_PATTERNS:
        remove(os.path.join(qt, "lib", pat))
    for d in ("qml", "translations", "resources"):
        shutil.rmtree(os.path.join(qt, d), ignore_errors=True)
    for d in REMOVE_PLUGIN_DIRS:
        shutil.rmtree(os.path.join(qt, "plugins", d), ignore_errors=True)
    for name in ("QtWebEngineProcess",):
        remove(os.path.join(qt, "libexec", name))
        remove(os.path.join(qt, "bin", name))
    for extra in ("include", "typesystems", "glue", "scripts"):
        shutil.rmtree(os.path.join(pyside, extra), ignore_errors=True)
    for d in ("platforminputcontexts", "qmltooling", "vectorimageformats",
              "assetimporters", "canbus", "geometryloaders", "geoservices",
              "position", "renderers", "renderplugins", "sceneparsers"):
        shutil.rmtree(os.path.join(qt, "plugins", d), ignore_errors=True)
    for pat in ("libQt6Labs*", "libQt6Lottie*", "libQt6HttpServer*",
                "libQt6SerialBus*", "libqpdf.so"):
        remove(os.path.join(qt, "lib", pat))
        remove(os.path.join(qt, "plugins", "imageformats", pat))

    # Sweep: delete any bundled .so whose libQt* dependencies cannot be
    # resolved inside the bundle/system (leftovers for removed features).
    import subprocess as _sp
    for _ in range(6):
        broken = []
        for base, _dirs, files in os.walk(dest_root):
            for f in files:
                if ".so" not in f:
                    continue
                path = os.path.join(base, f)
                if os.path.islink(path) or not os.path.isfile(path):
                    continue
                out = _sp.run(["ldd", path], capture_output=True,
                              text=True).stdout
                if "libQt" in out and "not found" in out and \
                        any("libQt" in ln and "not found" in ln
                            for ln in out.splitlines()):
                    broken.append(path)
        if not broken:
            break
        for path in broken:
            try:
                os.remove(path)
            except OSError:
                pass
    print(f"sweep removed {len(broken) if broken else 0} broken libs "
          f"(final pass)")

    # static ffmpeg
    ff_src = None
    for cand in glob.glob("/tmp/ffstatic/ffmpeg-*-amd64-static"):
        if os.path.isfile(os.path.join(cand, "ffmpeg")):
            ff_src = cand
            break
    ff_dest = os.path.join(BUNDLE, "ffmpeg-static")
    shutil.rmtree(ff_dest, ignore_errors=True)
    if ff_src:
        os.makedirs(ff_dest)
        for name in ("ffmpeg", "ffprobe"):
            shutil.copy2(os.path.join(ff_src, name),
                         os.path.join(ff_dest, name))
            os.chmod(os.path.join(ff_dest, name), 0o755)
        print("static ffmpeg copied from", ff_src)
    else:
        print("WARNING: no static ffmpeg found in /tmp/ffstatic — "
              "the .deb will depend on system ffmpeg")

    total = 0
    for base, _dirs, files in os.walk(BUNDLE):
        for f in files:
            total += os.path.getsize(os.path.join(base, f))
    print(f"bundle ready: {total / 1e6:.0f} MB in {BUNDLE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
