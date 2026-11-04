import os
import tempfile

os.environ.pop("GEMINI_API_KEY", None)
os.environ["AUDIO_DIR"] = tempfile.mkdtemp(prefix="hd-audio-")
