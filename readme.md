# VideoBuilder

A desktop video editor (Windows-Movie-Maker-style timeline editing): video/audio/image clips,
trimming, crossfades, titles, and batch-adding photos as a stop-motion-style sequence, all in one
timeline, exporting via ffmpeg.

![VideoBuilder](docs/main.jpg)

## Using it

- **Media bin (left):** drop photos, videos, music or whole folders, or click it to
  choose files. Tiles show the type and length. Click one to preview the file in the
  viewer; double-click (or Enter) to add it to the end of the timeline; or drag it to
  a spot on the timeline. **Slideshow…** adds a folder of photos back to back.
- **Viewer (middle):** plays the timeline live (Space), photos, video, titles and
  music together. Crossfades show as cuts here; **Render preview** (Ctrl+R) renders
  the exact result.
- **Inspector (right):** edits what's selected:
  - one clip: length, where it starts in the file, volume and crossfade with the clip
    before;
  - a title: its text, size and position;
  - several clips: one length for all of them;
  - nothing selected: the project's name and format.
- **Timeline (bottom):** Video, Music and Titles tracks. Drag clips to move them and
  their edges to trim. Dragging a clip over the one before makes a crossfade (marked
  with ✕). The bar has Split, Delete, Title, Pack tight, Snap, zoom and Fit.
- **Export video** (Ctrl+E):
  - **Format:** landscape 720p or 1080p, vertical 1080×1920 or square.
  - **Quality:** smaller file, standard or high.
  - **Before saving** you see the length and an estimated size, and you can cancel
    while it renders.

**Shortcuts:**

| Key | Action |
|---|---|
| Space | Play or pause |
| ← / → | Step 1 second (Shift: 5 seconds) |
| Home / End | Jump to the start or end |
| S | Split at the playhead |
| T | Add a title at the playhead |
| Del | Delete the selected clips |
| Ctrl+A | Select all clips |
| Ctrl+Z / Ctrl+Shift+Z | Undo / redo |
| Ctrl+scroll | Zoom the timeline |
| Ctrl+0 | Fit the whole timeline |
| Ctrl+I | Import media |
| Ctrl+E | Export |
| Ctrl+S | Save |
| F1 or ? | Show all shortcuts |

See [analysis.md](analysis.md) for scope/rationale and [plan.md](plan.md) for the
implementation phases. Progress is tracked in [changelog.md](changelog.md).

## Requirements

- Python 3.10+
- `ffmpeg` and `ffprobe` available on `PATH`

## Setup

```bash
cd VideoBuilder
python3 -m venv .venv
source .venv/bin/activate   # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Install

**Windows 10 or 11**

1. [Download the ZIP](https://github.com/mnavas/videobuilder/archive/refs/heads/main.zip), right-click it, choose **Extract All**, and put the folder where it can stay.
2. Double-click **install.bat**. If Windows says it protected your PC, click **More info**, then **Run anyway**.
3. Open **VideoBuilder** from the Start menu.

**Mac**

In Terminal:

```bash
curl -fsSL https://github.com/mnavas/videobuilder/archive/main.tar.gz | tar xz && bash videobuilder-main/install.command
```

Then press ⌘ Space, type **VideoBuilder** and press Return.

**Linux**

```bash
git clone https://github.com/mnavas/videobuilder.git
cd videobuilder
sudo apt install ffmpeg
./install-desktop.sh
```

On Windows and Mac the installer brings its own Python and ffmpeg and keeps everything inside
this folder (`.tools` and `.venv`). To update, do the same steps again. To take the icon away,
run `install.bat --remove` or `bash install.command --remove`; then delete the folder.

`./install-desktop.sh --remove` removes it on Linux.

`run.sh` checks the Python environment on every start and rebuilds it with
`./setup-venv.sh` if it is missing or broken (for example after a system Python
upgrade), so the app keeps working from the app grid.

## Run

```bash
./run.sh
```

`run.sh` creates the venv on first use (or rebuilds it if it broke, e.g. after a
system Python upgrade), updates it when `requirements.txt` changes, then launches the app.
Equivalent manual steps:

```bash
source .venv/bin/activate
python -m videobuilder.main
```

## Tests

```bash
.venv/bin/python -m pytest -q    # export engine with real ffmpeg + the window driven offscreen
```
