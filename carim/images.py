"""Car photos: downloaded in the background, kept on disk, shown in the window."""
import hashlib
import io
import os
import queue
import threading

import requests

from .settings import APP_DIR

CACHE = os.path.join(APP_DIR, "images")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
BIG = (340, 215)
THUMB = (96, 64)


def _fit(img, size, bg=(238, 243, 245)):
    """Resize keeping proportions, centred on a soft background."""
    from PIL import Image
    img = img.convert("RGB")
    img.thumbnail(size, Image.LANCZOS)
    out = Image.new("RGB", size, bg)
    out.paste(img, ((size[0] - img.width) // 2, (size[1] - img.height) // 2))
    return out


class Photos:
    """Call want(uid, url) from the window; poll() hands back ready Tk images."""

    def __init__(self, workers=3):
        os.makedirs(CACHE, exist_ok=True)
        self.todo = queue.Queue()
        self.done = queue.Queue()
        self.asked = set()
        self.thumbs, self.bigs = {}, {}
        self.session = requests.Session()
        self.session.headers["User-Agent"] = UA
        for _ in range(workers):
            threading.Thread(target=self._work, daemon=True).start()

    def want(self, uid, url):
        if uid in self.asked or not url:
            return
        self.asked.add(uid)
        self.todo.put((uid, url))

    def _work(self):
        from PIL import Image
        while True:
            uid, url = self.todo.get()
            path = os.path.join(CACHE, hashlib.sha1(url.encode()).hexdigest() + ".jpg")
            try:
                if not os.path.exists(path):
                    r = self.session.get(url, timeout=20)
                    r.raise_for_status()
                    _fit(Image.open(io.BytesIO(r.content)), BIG).save(path, "JPEG", quality=85)
                big = Image.open(path)
                big.load()
                self.done.put((uid, big, _fit(big, THUMB)))
            except Exception:
                pass   # no photo: the placeholder stays

    def poll(self):
        """Main thread only. Returns the uids whose photos just became available."""
        from PIL import ImageTk
        ready = []
        while True:
            try:
                uid, big, thumb = self.done.get_nowait()
            except queue.Empty:
                return ready
            self.bigs[uid] = ImageTk.PhotoImage(big)
            self.thumbs[uid] = ImageTk.PhotoImage(thumb)
            ready.append(uid)


def placeholder(size, icon_path):
    """Grey card with the CARim car, used until (or instead of) the real photo."""
    from PIL import Image, ImageTk
    img = Image.new("RGB", size, (238, 243, 245))
    try:
        icon = Image.open(icon_path).convert("RGBA")
        side = int(min(size) * 0.55)
        icon = icon.resize((side, side), Image.LANCZOS)
        alpha = icon.getchannel("A").point(lambda a: a * 0.35)
        icon.putalpha(alpha)
        img.paste(icon, ((size[0] - side) // 2, (size[1] - side) // 2), icon)
    except Exception:
        pass
    return ImageTk.PhotoImage(img)
