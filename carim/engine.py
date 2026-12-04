"""The scan loop. Runs in one background thread (Playwright needs that)."""
import queue
import threading
import time
import traceback

from . import filters
from .browser import Browser
from .db import Store
from .sources import aramisauto, autoscout24, leboncoin, mobilede
from .whatsapp import WhatsApp, clean_phone, format_message


class Engine:
    def __init__(self, settings, log, on_change=lambda: None):
        self.settings = settings
        self.log = log
        self.on_change = on_change
        self.store = Store()
        if not settings.auto_send:
            self.store.stop_auto_queue()   # nothing left waiting for an automatic send
        self.commands = queue.Queue()
        self.thread = None
        self.running = False
        self.next_scan = None
        self.last_scan = None
        self.whatsapp_ok = None   # None = unknown, True/False after a check
        self.errors = []          # problems to report on WhatsApp after the scan
        self.error_sent_at = {}   # same problem is reported at most every 6 hours
        self.last_update_check = 0
        self.last_matches = None
        self.new_arrived = 0      # read (and reset) by the window to ring and blink
        self.restart_requested = False

    # ---- called from the window ----
    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        self.commands.put("stop")

    def scan_now(self, deep=False):
        self.commands.put("deepscan" if deep else "scan")

    def send_test(self):
        self.commands.put("test")

    def relink_whatsapp(self):
        self.commands.put("relink")

    def send_one(self, uid):
        self.commands.put(("send_one", uid))

    # ---- worker thread ----
    def _loop(self):
        self.browser = Browser(self.log)
        self.wa = WhatsApp(self.browser, self.log)
        cmd = "first"
        try:
            while self.running:
                if cmd == "first":
                    if self.settings.whatsapp_enabled:
                        self._safe(self.connect_whatsapp)
                    cmd = "scan"
                if cmd in ("scan", "deepscan"):
                    self._safe(self.check_update)
                    if self.restart_requested:
                        break
                    self._safe(lambda: self.scan(deep=(cmd == "deepscan")))
                    self.last_scan = time.time()
                    self.next_scan = time.time() + self.settings.interval_minutes * 60
                elif cmd == "test":
                    self._safe(self.test_message)
                elif cmd == "relink":
                    self._safe(self.relink)
                elif isinstance(cmd, tuple) and cmd[0] == "send_one":
                    self._safe(lambda: self.send_listing(cmd[1]))
                elif cmd == "stop":
                    break
                wait = None if self.next_scan is None else max(1, self.next_scan - time.time())
                try:
                    cmd = self.commands.get(timeout=wait)
                except queue.Empty:
                    cmd = "scan"
        finally:
            self.browser.stop()
            self.next_scan = None
            self.log("Arrêté.")
            self.on_change()

    def _safe(self, fn):
        try:
            fn()
        except Exception as e:
            self.log(f"Erreur : {e}")
            traceback.print_exc()
            self.report(str(e))
        self._send_error_reports()

    def check_update(self, force=False):
        from . import updater
        if not self.settings.update_url:
            return
        if not force and time.time() - self.last_update_check < 12 * 3600:
            return
        self.last_update_check = time.time()
        found = updater.check(self.settings.update_url)
        if not found:
            return
        version, zip_url = found
        self.log(f"Nouvelle version {version} : installation…")
        updater.install(zip_url)
        self.log(f"Version {version} installée, CARim redémarre.")
        self.restart_requested = True
        self.running = False

    def report(self, text):
        """Remember a problem; it is sent on WhatsApp to the error number."""
        text = str(text).splitlines()[0][:300] if text else "erreur inconnue"
        if text not in self.errors:
            self.errors.append(text)

    def _send_error_reports(self):
        phone = clean_phone(self.settings.error_phone)
        if not (self.errors and phone and self.settings.whatsapp_enabled and self.running):
            return
        now = time.time()
        fresh = [t for t in self.errors if now - self.error_sent_at.get(t, 0) > 6 * 3600]
        self.errors = []
        if not fresh:
            return
        who = f"+{self.settings.own_phone}" if self.settings.own_phone else "le PC"
        msg = ("⚠️ *CARim : problème*\n" + f"Sur {who}, le {time.strftime('%d/%m à %H:%M')} :\n"
               + "\n".join(f"• {t}" for t in fresh))
        try:
            if self.whatsapp_ok is False or not self.wa.ensure_logged_in(wait_seconds=30):
                return   # WhatsApp itself is down: nothing we can send
            self.wa.send(phone, msg)
            for t in fresh:
                self.error_sent_at[t] = now
            self.log("Alerte d'erreur envoyée sur WhatsApp")
        except Exception as e:
            self.log(f"Impossible d'envoyer l'alerte d'erreur ({e})")

    def connect_whatsapp(self, wait_seconds=600):
        """Opens WhatsApp Web; the first time, waits up to 10 min for the QR scan."""
        try:
            self.whatsapp_ok = self.wa.ensure_logged_in(wait_seconds)
        except Exception as e:
            self.whatsapp_ok = False
            self.on_change()
            raise RuntimeError(f"WhatsApp Web ne s'ouvre pas ({str(e).splitlines()[0]}). "
                               "Vérifiez Internet.")
        if self.whatsapp_ok:
            self._refresh_own_number()
            self.log("WhatsApp connecté ✓" + (f" (+{self.settings.own_phone})" if self.settings.own_phone else ""))
        self.on_change()

    def _refresh_own_number(self):
        number = self.wa.own_number()
        if number and number != self.settings.own_phone:
            self.settings.own_phone = number
            self.settings.save()
            self.log(f"Mon numéro WhatsApp : +{number}")
            self.on_change()

    def relink(self):
        """Forget the WhatsApp account and show a fresh QR code."""
        import shutil
        from .browser import PROFILE_DIR
        self.log("WhatsApp : déconnexion de l'ancien compte…")
        self.browser.stop()
        for _ in range(10):   # Windows may keep files locked a few seconds
            try:
                shutil.rmtree(PROFILE_DIR)
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(1)
        self.settings.own_phone = ""
        self.settings.save()
        self.whatsapp_ok = None
        self.on_change()
        self.connect_whatsapp()

    def recipients(self):
        s = self.settings
        out = []
        if s.send_to_self and s.own_phone:
            out.append(s.own_phone)
        extra = clean_phone(s.contact_phone)
        if extra and extra not in out:
            out.append(extra)
        return out

    def scan(self, deep=False):
        s = self.settings
        first_run = self.store.is_empty()
        pages = 20 if (first_run or deep) else 5
        self.log("Recherche en cours…")
        sources = []
        if s.use_autoscout24:
            sources.append((autoscout24.NAME, lambda: autoscout24.search(
                s, max_pages=pages, log=self.log)))
        if s.use_aramisauto:
            sources.append((aramisauto.NAME, lambda: aramisauto.search(
                s, max_pages=pages, log=self.log)))
        if s.use_mobilede:
            sources.append((mobilede.NAME, lambda: mobilede.search(s, self.browser, log=self.log)))
        if s.use_leboncoin:
            sources.append((leboncoin.NAME, lambda: leboncoin.search(s, self.browser, log=self.log)))
        new_total = matches_total = 0
        for name, fn in sources:
            try:
                cars = fn()
            except Exception as e:
                self.log(f"{name} : ÉCHEC ({e}). Les autres sites continuent.")
                self.report(f"{name} ne marche pas : {e}")
                continue
            good = [c for c in cars if filters.check(c, s) is None]
            if first_run and not s.send_backlog_on_first_scan:
                status = "skipped"          # already online before CARim started
            else:
                status = "pending" if s.auto_send else "new"
            new = sum(self.store.add_if_new(c, status) for c in good)
            for c in cars:
                self.store.update_details(c)
            new_total += new
            matches_total += len(good)
            self.log(f"{name} : {len(cars)} annonces lues, {len(good)} correspondent, {new} nouvelles")
        self.last_matches = matches_total
        self.on_change()
        if not matches_total:
            self.log("Aucune voiture ne correspond aux filtres en ce moment "
                     "(essayez un prix maximum plus haut ou d'autres marques).")
        if first_run and not s.send_backlog_on_first_scan and new_total:
            self.log(f"Premier scan : {new_total} voitures déjà en ligne ajoutées à la liste.")
        elif new_total and not first_run:
            self.new_arrived = new_total
            self.log(f"🆕 {new_total} nouvelle(s) annonce(s) !")
        if s.auto_send:
            self.send_pending()
        self.fill_dates(limit=150 if (first_run or deep) else 40)

    def fill_dates(self, limit):
        """AutoScout24 only gives the date an ad went online on the ad's own page:
        read it for the cars shown in the list that don't have it yet (newest first)."""
        from .filters import listing_from_row, visible
        todo = []
        for row in self.store.recent(1000):
            (_seen, title, price, reg, km, _city, country, _status, url, uid, source, _image,
             make, fuel, kmn, regy, regm, damaged, ftext, published) = row
            if source != autoscout24.NAME or published:
                continue
            car = listing_from_row(title, price, reg, km, country, source, make, fuel, kmn,
                                   regy, regm, damaged, ftext)
            if visible(car, self.settings):
                todo.append((uid, url))
        if not todo:
            return
        session, done = autoscout24._session(), 0
        for uid, url in todo[:limit]:
            if not self.running or not self.commands.empty():
                break       # the user asked for something: dates can wait
            try:
                self.store.set_published(uid, autoscout24.published_date(url, session))
                done += 1
            except Exception as e:
                self.log(f"Dates de mise en ligne : pause ({e})")
                break
            if done % 10 == 0:
                self.on_change()
            time.sleep(0.5)
        if done:
            self.on_change()

    def send_pending(self):
        s = self.settings
        if not s.whatsapp_enabled:
            return
        rows = self.store.pending(s.max_messages_per_scan)
        if not rows:
            return
        if not self.wa.ensure_logged_in(wait_seconds=60):
            self.whatsapp_ok = False
            self.on_change()
            return
        self.whatsapp_ok = True
        self._refresh_own_number()
        to = self.recipients()
        if not to:
            self.log("WhatsApp : aucun destinataire (ouvrez Réglages pour ajouter un numéro)")
            return
        for i, row in enumerate(rows):
            if not self.running:
                return
            try:
                for n, phone in enumerate(to):
                    if n:
                        self.wa.pause()
                    self.wa.send(phone, format_message(row))
                self.store.set_status(row[0], "sent")
                self.log(f"WhatsApp : envoyé {row[1]} ({row[2]} €)")
            except Exception as e:
                self.log(f"WhatsApp : envoi impossible ({e}). Nouvel essai au prochain scan.")
                self.report(f"envoi WhatsApp impossible : {e}")
                break
            self.on_change()
            if i < len(rows) - 1:
                self.wa.pause()
        left = len(self.store.pending(10000))
        if left:
            self.log(f"WhatsApp : encore {left} voitures en attente, elles partiront au prochain scan")

    def send_listing(self, uid):
        """Send one listing chosen in the window, even if it was already sent."""
        row = self.store.get(uid)
        if not row:
            return
        if not self.wa.ensure_logged_in(wait_seconds=120):
            self.whatsapp_ok = False
            self.on_change()
            return
        self.whatsapp_ok = True
        self._refresh_own_number()
        to = self.recipients()
        if not to:
            self.log("WhatsApp : aucun destinataire (ouvrez Réglages)")
            return
        for n, phone in enumerate(to):
            if n:
                self.wa.pause()
            self.wa.send(phone, format_message(row))
        self.store.set_status(uid, "sent")
        self.log(f"WhatsApp : envoyé {row[1]} ({row[2]} €)")
        self.on_change()

    def test_message(self):
        if not self.wa.ensure_logged_in(wait_seconds=600):
            return
        self.whatsapp_ok = True
        self._refresh_own_number()
        to = self.recipients()
        if not to:
            self.log("WhatsApp : aucun destinataire")
            return
        for phone in to:
            self.wa.send(phone, "✅ CARim fonctionne : les annonces de voitures électriques "
                                "pas chères arriveront ici.")
        self.log("WhatsApp : message de test envoyé ✓")
        self.on_change()
