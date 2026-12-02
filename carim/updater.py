"""Automatic updates.

`update_url` points to a small JSON file: {"version": "1.4.0", "zip": "https://.../CARim.zip"}
If the version is newer, the zip is downloaded and the app files are replaced
(carim/, assets/, carim.pyw, requirements.txt, LISEZ-MOI.txt). Settings, the car
database and the WhatsApp login live in ~/.carim and are never touched.
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

import requests

from . import __version__

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ["carim", "assets", "carim.pyw", "requirements.txt", "LISEZ-MOI.txt"]


def _v(text):
    return tuple(int(x) for x in str(text).strip().lstrip("v").split(".") if x.isdigit())


def check(update_url):
    """Returns (version, zip_url) if a newer version exists, else None."""
    if not update_url:
        return None
    import re
    headers = {"Cache-Control": "no-cache"}
    m = re.match(r"https://raw\.githubusercontent\.com/([^/]+)/([^/]+)/([^/]+)/(.+)", update_url)
    if m:   # raw.githubusercontent.com can serve an old copy for minutes: ask the API instead
        owner, repo, ref, path = m.groups()
        update_url = f"https://api.github.com/repos/{owner}/{repo}/contents/{path}?ref={ref}"
        headers["Accept"] = "application/vnd.github.raw"
    r = requests.get(update_url, timeout=20, headers=headers)
    r.raise_for_status()
    info = r.json()
    if _v(info.get("version", "0")) > _v(__version__) and info.get("zip"):
        return info["version"], info["zip"]
    return None


def install(zip_url):
    """Downloads the zip and replaces the app files. Returns True if pip deps changed."""
    r = requests.get(zip_url, timeout=120)
    r.raise_for_status()
    tmp = tempfile.mkdtemp(prefix="carim-update-")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        z.extractall(tmp)
    root = None   # the folder that contains carim.pyw (zip may have a top folder)
    for dirpath, _dirs, files in os.walk(tmp):
        if "carim.pyw" in files and os.path.isdir(os.path.join(dirpath, "carim")):
            root = dirpath
            break
    if not root:
        raise RuntimeError("mise à jour invalide (carim.pyw introuvable)")
    old_req = _read(os.path.join(APP_DIR, "requirements.txt"))
    for name in FILES:
        src, dst = os.path.join(root, name), os.path.join(APP_DIR, name)
        if not os.path.exists(src):
            continue
        if os.path.isdir(src):
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
    shutil.rmtree(tmp, ignore_errors=True)
    if _read(os.path.join(APP_DIR, "requirements.txt")) != old_req:
        subprocess.run([sys.executable.replace("pythonw", "python"), "-m", "pip", "install", "-q",
                        "-r", os.path.join(APP_DIR, "requirements.txt")],
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return True


def restart():
    """Start a fresh CARim and let the caller exit."""
    exe = sys.executable
    subprocess.Popen([exe, os.path.join(APP_DIR, "carim.pyw"), "--after-update"], cwd=APP_DIR,
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""
