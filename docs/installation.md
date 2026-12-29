# Installation Guide

## Prerequisites (Linux, or by hand)

On Windows and macOS you can skip this: go to [Windows](#windows-10-or-11) or [macOS](#macos-13-or-newer).

- **Python 3.10 or newer** — [python.org/downloads](https://www.python.org/downloads/)
- **pip** (bundled with Python 3.10+)
- **git** (to clone the repository)
- **ffmpeg and ffprobe** — VideoBuilder uses ffmpeg for all media processing (thumbnails, metadata, preview rendering, and export). Both must be on your `PATH`.

---

## Linux

### 1 — System dependencies

**Ubuntu / Debian:**
```bash
sudo apt update
sudo apt install ffmpeg python3-dev python3-venv libxcb-cursor0 libgl1
```

**Fedora / RHEL:**
```bash
sudo dnf install ffmpeg python3-devel xcb-util-cursor mesa-libGL
```

**Arch:**
```bash
sudo pacman -S ffmpeg xcb-util-cursor mesa
```

> If you see `qt.qpa.plugin: could not load the Qt platform plugin "xcb"` on launch, the `libxcb-cursor0` (or `xcb-util-cursor`) package is likely missing.

### 2 — Clone and run

```bash
git clone https://github.com/mnavas/videobuilder.git
cd videobuilder
./run.sh
```

`run.sh` creates the virtual environment and installs the dependencies (PySide6, Pillow) automatically on first use, then launches the app. Subsequent launches skip straight to starting the app.

### 3 — Manual setup (if you prefer)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m videobuilder.main
```

### 4 — Desktop launcher (optional)

Create `~/.local/share/applications/videobuilder.desktop` so the app appears in your application menu:

```ini
[Desktop Entry]
Type=Application
Name=VideoBuilder
Comment=Simple timeline video editor and slideshow maker
Exec=/bin/bash -c 'cd /path/to/videobuilder && ./run.sh'
Icon=video-x-generic
Terminal=false
Categories=AudioVideo;Video;
```

Replace `/path/to/videobuilder` with the actual clone location, then run `update-desktop-database ~/.local/share/applications` (or log out and back in).

---

## Windows 10 or 11

1. [Download the ZIP](https://github.com/mnavas/videobuilder/archive/refs/heads/main.zip), right-click it, choose **Extract All**, and put the folder where it can stay.
2. Double-click **install.bat**. If Windows says it protected your PC, click **More info**, then **Run anyway**.
3. Open **VideoBuilder** from the Start menu.


---

## macOS 13 or newer

In Terminal:

```bash
curl -fsSL https://github.com/mnavas/videobuilder/archive/main.tar.gz | tar xz && bash videobuilder-main/install.command
```

Then press ⌘ Space, type **VideoBuilder** and press Return.


---

## Good to know (Windows and macOS)

On Windows and Mac the installer brings its own Python and ffmpeg and keeps everything inside
this folder (`.tools` and `.venv`). To update, do the same steps again. To take the icon away,
run `install.bat --remove` or `bash install.command --remove`; then delete the folder.

To see what went wrong if the app doesn't open, look at `.tools/last-start.log`.

---

## Verifying the install

Launch the app. You should see one window with:

- a **media bin** on the left (drop files there, or click it to choose files),
- the **viewer** in the middle with play controls,
- the **inspector** on the right (edits whatever you select),
- a **three-track timeline** (Video / Music / Titles) at the bottom.

Quick smoke test: click **Slideshow…**, choose any folder of photos, accept the dialog — the photos appear on the Video track back-to-back. Press **Space** to watch them play in the viewer.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| *"ffmpeg was not found on PATH"* dialog | ffmpeg isn't installed or isn't on `PATH`. Install it (see your platform above) and restart the app. Verify with `ffmpeg -version` in a terminal. |
| `qt.qpa.plugin: could not load the Qt platform plugin "xcb"` (Linux) | Install `libxcb-cursor0` (Debian/Ubuntu) or `xcb-util-cursor` (Fedora/Arch). |
| Space doesn't play | The timeline is empty, or a text box has the keyboard (click the timeline first). If you clicked a file in the media bin, the viewer shows that file; press **Back to timeline**. |
| Crossfades look like cuts while playing | The live viewer shows crossfades as cuts to stay fast. **Render preview** (Ctrl+R) renders the exact export, crossfades included. |
| **Render preview** takes a while to start | It renders the whole timeline through ffmpeg before playing. A few seconds for a short slideshow is normal; longer projects take proportionally longer. You can cancel it. |
| Importing a huge photo folder | Thumbnails decode on a background thread — the window stays responsive and shows progress on the button. If it ever freezes, that's a bug: please [open an issue](https://github.com/mnavas/videobuilder/issues). |
| Exported file has black sections | There are gaps between clips on the Video track (gaps render as black). Click **Pack tight** in the timeline bar to close them, or drag clips together. |

---

## Updating

```bash
cd videobuilder
git pull origin main
./run.sh
```

If `requirements.txt` changed, `run.sh` installs the updates automatically.
