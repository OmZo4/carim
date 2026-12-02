"""One shared, visible browser (Playwright) used for WhatsApp Web and the sites
that block simple downloads. Its profile is kept on disk so the WhatsApp login
(QR code) and any cookie consent are remembered between runs.

All calls must happen from the same thread (the scan worker thread).
"""
import os

from .settings import APP_DIR

PROFILE_DIR = os.path.join(APP_DIR, "browser-profile")


class Browser:
    def __init__(self, log=print):
        self.log = log
        self._pw = None
        self.ctx = None
        self.closed = False
        self.tabs = {}

    def _launch(self):
        from playwright.sync_api import sync_playwright
        if self._pw is None:
            self._pw = sync_playwright().start()
        os.makedirs(PROFILE_DIR, exist_ok=True)
        opts = dict(user_data_dir=PROFILE_DIR, headless=False, locale="fr-FR",
                    viewport={"width": 1200, "height": 850},
                    args=["--disable-blink-features=AutomationControlled"])
        if os.environ.get("CARIM_CHROME"):   # for testing with a specific browser binary
            opts["executable_path"] = os.environ["CARIM_CHROME"]
            return self._pw.chromium.launch_persistent_context(**opts)
        try:  # the real Google Chrome is less often blocked than the bundled Chromium
            return self._pw.chromium.launch_persistent_context(channel="chrome", **opts)
        except Exception:
            return self._pw.chromium.launch_persistent_context(**opts)

    def _on_close(self, *_):
        self.closed = True

    def start(self):
        """Opens the browser, or reopens it if someone closed its window."""
        if self.ctx and not self.closed:
            return self.ctx
        if self.ctx:
            self.log("Le navigateur avait été fermé : je le rouvre.")
            try:
                self.ctx.close()
            except Exception:
                pass
        self.ctx, self.closed, self.tabs = None, False, {}
        self.ctx = self._launch()
        self.ctx.on("close", self._on_close)
        return self.ctx

    def page(self, name):
        """A tab reserved for one purpose (e.g. 'whatsapp'), reused between scans."""
        for attempt in (1, 2):
            ctx = self.start()
            try:
                p = self.tabs.get(name)
                if p is None or p.is_closed():
                    blank = [x for x in ctx.pages if x.url == "about:blank" and x not in self.tabs.values()]
                    p = blank[0] if blank else ctx.new_page()
                    self.tabs[name] = p
                return p
            except Exception:
                if attempt == 2:
                    raise
                self.closed = True      # context died without telling us: relaunch once

    def stop(self):
        try:
            if self.ctx:
                self.ctx.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self.ctx, self._pw, self.closed, self.tabs = None, None, False, {}
