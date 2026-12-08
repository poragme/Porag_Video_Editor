# Porag Video Editor

A free, full-featured video editor for Linux with a modern Qt
interface: a media library and built-in sample library on the left,
a real playback preview in the centre, clip / text / audio / effects
panels on the right and a visual timeline along the bottom.
**Every feature is included and works — there is no premium version,
nothing is locked and there are no ads.**

Developed by **Porag Apps**.

![Porag Video Editor main window](screenshots/01-main-ui.png)
![Porag Video Editor properties and effects](screenshots/02-properties-filters.png)
![Porag Video Editor export](screenshots/03-export.png)

## What's new in 2.0

Version 2.0 is a complete rebuild with a Qt (PySide6) interface:

- **Modern Qt interface** — dark pro-editor theme, resizable panels,
  tabbed properties (Clip / Text / Audio / Effects)
- **Visual timeline** — clip blocks with real thumbnail strips, a text
  track, an audio track with a real waveform (rendered by ffmpeg's
  `showwavespic`), a draggable playhead and zoom
- **Split at playhead**, delete, reorder, undo/redo (Ctrl+Z / Ctrl+Y)
- **Real playback preview** — Qt Multimedia plays your clips, and
  *Render Preview* renders a smooth 480p proxy of the whole timeline
  (falls back to frame grabs where Qt Multimedia is unavailable)
- **Transitions** — Fade and Dissolve (xfade) between clips, plus
  per-clip video/audio fade in and out
- **Text track** — multiple text overlays, each with its own start,
  duration, size, colour, position and optional background box
- **Effects** — Grayscale, Sepia, Vintage, Vivid, Warm, Cool, Blur,
  Sharpen, Vignette, Mirror and Invert, plus Brightness / Contrast /
  Saturation / Hue sliders per clip
- **Export upgrades** — Original, 720p, 1080p, **9:16 Shorts
  (1080x1920)** and **1:1 Square** presets, an optional
  blurred-background fill for vertical/square exports, quality
  (CRF) choice, GIF export, progress bar and cancel
- **Built-in library** — free sample clips, music loops, images and
  fonts bundled with the app, browsable in the Library tab
- **Standalone package** — the .deb bundles Qt (PySide6) and a static
  ffmpeg, so there is nothing else to install except the standard
  system graphics/audio libraries listed below

## Features

- **Media library** — import video, audio and image files;
  double-click to add to the timeline or set as background music
- **Per-clip editing** — trim in/out, speed (0.5x–2x), volume, mute,
  rotation, fit mode (fit / fill / blurred background), fades
- **Background music** — one music track with its own volume and
  fade-out at the end
- **Projects** — save and reopen your work as a JSON project file

## Install (Debian / Ubuntu / Zorin)

Download `porag-video-editor_2.0.0_all.deb` from the
[Releases page](https://github.com/poragme/Porag_Video_Editor/releases)
and run:

```sh
sudo apt install ./porag-video-editor_2.0.0_all.deb
```

Installing with `apt` (as above) is recommended: the package bundles
Qt and ffmpeg, and apt automatically installs the standard system
libraries Qt needs (libgl1, libegl1, libxkbcommon, libfontconfig1,
libglib2.0-0, libdbus-1-3, the libxcb helper libraries, libpulse0
and libasound2 — all declared in the package's Depends).

Then launch **Porag Video Editor** from your applications menu, or run:

```sh
porag-video-editor
```

## Run from source

```sh
sudo apt install python3 python3-pil ffmpeg
pip install PySide6   # plus the Qt system libraries listed above
python3 porag_video_editor_qt.py
```

(The older 1.0 Tkinter version is still in the git history as
`porag_video_editor.py`.)

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Porag Apps.
