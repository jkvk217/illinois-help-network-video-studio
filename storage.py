"""Shared paths and small file helpers for the Illinois Help Network YouTube pipeline."""

import json
import os
import re
import shutil
import threading
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)

# Local use keeps data next to the code. On a hosted server, set
# STUDIO_DATA_DIR to a persistent disk folder (for example /var/data).
_DATA_ENV = os.environ.get("STUDIO_DATA_DIR", "").strip()
DATA = os.path.abspath(_DATA_ENV) if _DATA_ENV else BASE
if DATA != BASE:
    os.makedirs(DATA, exist_ok=True)


def _seed(name, rel):
    """Copy a starting file from the code folder into the data folder once."""
    dst = os.path.join(DATA, name)
    src = os.path.join(BASE, rel)
    if DATA != BASE and not os.path.exists(dst) and os.path.isfile(src):
        shutil.copy2(src, dst)
    return dst


PROJECTS = os.path.join(DATA, "projects")
CACHE = os.path.join(DATA, "cache")
MUSIC = os.path.join(DATA, "music")
PRESENTER = os.path.join(DATA, "presenter")
WATERMARKS = os.path.join(DATA, "watermarks")
WATERMARK_SHAPES = ("original", "square", "circle")
if DATA != BASE and not os.path.isdir(MUSIC) and os.path.isdir(os.path.join(BASE, "music")):
    shutil.copytree(os.path.join(BASE, "music"), MUSIC)

CONFIG_PATH = _seed("config.json", "config.json")
TOPICS_PATH = _seed("topics.json", "topics.json")
STATE_PATH = _seed("state.json", "state.json")
RESOURCES_PATH = os.path.join(BASE, "resources.json")

# One lock for every read-modify-write of the shared JSON files.
LOCK = threading.RLock()


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default


def save_json(path, data):
    """Write JSON through a temporary file so a crash never leaves half a file."""
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def slugify(text, fallback="topic"):
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)[:48].strip("-")
    return s or fallback


def tool_path(name):
    """Find a media tool: the bundled copy in youtube/bin first, then PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    local = os.path.join(BASE, "bin", exe)
    return local if os.path.exists(local) else name
