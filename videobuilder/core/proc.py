"""Options every ffmpeg/ffprobe call shares, so it behaves the same on each system."""
import subprocess
import sys

# Without this, Windows flashes a black console window for each ffmpeg call.
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
# ffmpeg writes UTF-8; Windows would otherwise read it with its regional code page.
TEXT = {"text": True, "encoding": "utf-8", "errors": "replace", **QUIET}
