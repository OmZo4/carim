"""Sends messages from your own WhatsApp account through WhatsApp Web.

Free, but not an official WhatsApp feature: we send slowly (random pauses)
and only a limited number per scan to keep your account safe.
"""
import random
import re
import time
from urllib.parse import quote

COMPOSE = 'footer div[contenteditable="true"]'
CHAT_LIST = '#pane-side, [aria-label="Chat list"], [aria-label="Liste des discussions"]'
QR = 'canvas[aria-label*="QR"], div[data-ref] canvas, [data-testid="qrcode"]'

FLAGS = {"FR": "🇫🇷", "DE": "🇩🇪", "BE": "🇧🇪", "LU": "🇱🇺", "NL": "🇳🇱"}


def clean_phone(phone):
    """'+216 12 345 678' or '0021612345678' -> '21612345678'."""
    digits = re.sub(r"\D", "", phone or "")
    return digits[2:] if digits.startswith("00") else digits


def format_message(row):
    uid, title, price, reg, km, city, country, url, source = row
    flag = FLAGS.get(country, country)
    return (f"🔔 *CARim : nouvelle voiture*\n"
            f"🚗⚡ *{title}*\n"
            f"💶 Prix : {price:,} €\n".replace(",", " ") +
            f"📅 1re immatriculation : {reg}\n"
            f"🛣️ Kilométrage : {km}\n"
            f"📍 {city} {flag}\n"
            f"🔎 {source}\n{url}")


OWN_NUMBER_JS = """
() => {
  for (const k of ['last-wid-md', 'last-wid']) {
    const v = localStorage.getItem(k);
    if (v) return v;
  }
  return '';
}
"""


class WhatsApp:
    def __init__(self, browser, log=print):
        self.browser = browser
        self.log = log

    def own_number(self):
        """The phone number of the logged-in account (WhatsApp Web keeps it in localStorage)."""
        try:
            raw = self.browser.page("whatsapp").evaluate(OWN_NUMBER_JS) or ""
        except Exception:
            return ""
        m = re.search(r"(\d{8,15})", raw)
        return m.group(1) if m else ""

    def ensure_logged_in(self, wait_seconds=180):
        """Opens WhatsApp Web; if a QR code is shown, waits for you to scan it."""
        page = self.browser.page("whatsapp")
        if "web.whatsapp.com" not in page.url:
            page.goto("https://web.whatsapp.com/", timeout=60000)
        deadline = time.time() + wait_seconds
        asked = False
        while time.time() < deadline:
            if page.locator(CHAT_LIST).count():
                return True
            if page.locator(QR).count() and not asked:
                self.log("WhatsApp : scannez le code QR dans la fenêtre du navigateur "
                         "(téléphone > WhatsApp > Appareils connectés > Connecter un appareil)")
                asked = True
            page.wait_for_timeout(2000)
        self.log("WhatsApp : pas encore connecté, les annonces partiront au prochain scan")
        return False

    def send(self, phone, text):
        page = self.browser.page("whatsapp")
        page.goto(f"https://web.whatsapp.com/send?phone={clean_phone(phone)}&text={quote(text)}",
                  timeout=60000)
        box = page.locator(COMPOSE).last
        invalid = page.get_by_text(re.compile(r"invalid|n.est pas valide|ungültig|not on WhatsApp", re.I))
        for _ in range(60):                   # up to ~60 s for the chat to open
            if box.count() and box.is_visible():
                break
            if invalid.count():
                raise RuntimeError("ce numéro n'est pas sur WhatsApp")
            page.wait_for_timeout(1000)
        else:
            raise RuntimeError("la discussion ne s'ouvre pas (WhatsApp Web est-il connecté ?)")
        page.wait_for_timeout(4000)          # let WhatsApp build the link preview (photo)
        box.press("Enter")
        page.wait_for_timeout(2500)

    def pause(self):
        time.sleep(random.uniform(8, 18))
