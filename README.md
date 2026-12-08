# Porag Video Editor

A free, full-featured video editor for Linux with a familiar modern
interface: a media library on the left, the preview in the centre,
clip properties on the right and the timeline along the bottom.
**Every feature is included and works — there is no premium version,
nothing is locked and there are no ads.**

Developed by **Porag Apps**.

![Porag Video Editor main window](screenshots/01-main-ui.png)
![Porag Video Editor properties and filters](screenshots/02-properties-filters.png)
![Porag Video Editor export complete](screenshots/03-export.png)

## Features

- **Media library** — import video, audio and image files; double-click
  to send them to the timeline
- **Preview** — play/pause and a seek bar showing the frame at the
  playhead
- **Timeline** — reorder clips (Earlier/Later), remove clips, total
  duration display, plus a separate background-music track with its
  own volume
- **Per-clip properties**
  - Trim start/end (seconds), image clip length
  - Speed 0.5x / 1x / 2x, clip volume, rotation 0/90/180/270
  - Text overlay with size, position (top/centre/bottom) and colour
  - Brightness / Contrast / Saturation sliders and filter presets
    (Grayscale, Sepia, Vintage)
- **Export** — real MP4 export powered by ffmpeg, with a progress bar:
  Original, 720p, 1080p, **9:16 Shorts (1080x1920)** and
  **1:1 Square (1080x1080)** presets; background music is mixed in
  automatically
- **Projects** — save and reopen your work as a JSON project file

## Install (Debian / Ubuntu / Zorin)

Download `porag-video-editor_1.0.0_all.deb` from the
[Releases page](https://github.com/poragme/Porag_Video_Editor/releases) and run:

```sh
sudo apt install ./porag-video-editor_1.0.0_all.deb
```

Then launch **Porag Video Editor** from your applications menu, or run:

```sh
porag-video-editor
```

## Run from source

```sh
sudo apt install python3 python3-tk python3-pil ffmpeg
python3 porag_video_editor.py
```

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Porag Apps.
