"""mobile.de (Germany). The site blocks simple downloads, so it is read through
the visible browser. OFF by default: mobile.de blocks automated browsers (Akamai), tested on a home PC 2026-12-02.

Reads the result cards from the page itself, which survives most layout changes.
"""
import re
from datetime import date
from urllib.parse import urlencode

NAME = "mobile.de"

CARD_JS = """
() => {
  const out = [], seen = new Set();
  for (const a of document.querySelectorAll('a[href*="details.html?id="]')) {
    const m = a.href.match(/id=(\\d+)/); if (!m || seen.has(m[1])) continue;
    seen.add(m[1]);
    let card = a; for (let i = 0; i < 6 && card.parentElement && card.innerText.length < 80; i++) card = card.parentElement;
    const img = card.querySelector('img');
    out.push({id: m[1], href: a.href.split('&')[0] + '', text: card.innerText, img: img ? (img.currentSrc || img.src) : ''});
  }
  return out;
}
"""


def _parse(card):
    from ..models import Listing
    text = card["text"]
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    price_m = re.search(r"([\d\.\s]{3,})\s*€", text)
    price = int(re.sub(r"\D", "", price_m.group(1))) if price_m else -1
    reg_m = re.search(r"EZ\s*(\d{2})/(\d{4})", text)
    month, year = (int(reg_m.group(1)), int(reg_m.group(2))) if reg_m else (0, 0)
    km_m = re.search(r"([\d\.]+)\s*km\b", text)
    km = int(km_m.group(1).replace(".", "")) if km_m else -1
    fuel = "Elektro" if re.search(r"\bElektro\b", text) else ("Hybrid" if "Hybrid" in text else "")
    title = lines[0] if lines else ""
    for l in lines:   # first line that looks like a car name (not a badge)
        if len(l) > 6 and not re.search(r"€|km|EZ|Neu|Top|Gesponsert|Angebot", l):
            title = l
            break
    city_m = re.search(r"DE-\d{5}\s+([^\n]+)", text)
    return Listing(source=NAME, source_id=card["id"], title=title, make=title.split(" ")[0],
                   price=price, reg_month=month, reg_year=year, km=km, fuel=fuel,
                   city=city_m.group(1).strip() if city_m else "", country="DE",
                   url=f"https://suchen.mobile.de/fahrzeuge/details.html?id={card['id']}",
                   image=card.get("img") or "", text=text)


def search(s, browser, max_pages=2, log=print):
    fuels = (["ELECTRICITY"] if s.include_electric else []) + \
            (["HYBRID", "HYBRID_DIESEL"] if s.include_plugin_hybrid else [])
    if not fuels:
        return []
    page = browser.page("mobilede")
    results = []
    for n in range(1, max_pages + 1):
        q = [("isSearchRequest", "true"), ("s", "Car"), ("vc", "Car"), ("dam", "false"),
             ("p", f"{s.min_price}:{s.max_price}"), ("fr", f"{date.today().year - s.max_age_years}:"),
             ("sb", "doc"), ("od", "down"), ("pageNumber", n)] + [("ft", f) for f in fuels]
        if s.max_km:
            q.append(("ml", f":{s.max_km}"))
        page.goto("https://suchen.mobile.de/fahrzeuge/search.html?" + urlencode(q),
                  timeout=60000, wait_until="commit")
        for _ in range(15):            # up to ~30 s for the results or a final block page
            page.wait_for_timeout(2000)
            try:
                t = page.title()
                if "Zugriff verweigert" in t or "Access denied" in t:
                    raise RuntimeError("mobile.de bloque les navigateurs automatiques. "
                                       "L'Allemagne reste couverte par AutoScout24.")
                if page.locator('a[href*="details.html?id="]').count():
                    break
            except RuntimeError:
                raise
            except Exception:
                pass                   # the page reloads itself during the bot check
        else:
            raise RuntimeError("mobile.de : la vérification anti-robot ne passe pas. "
                               "L'Allemagne reste couverte par AutoScout24.")
        cards = page.evaluate(CARD_JS)
        for c in cards:
            try:
                results.append(_parse(c))
            except Exception as e:
                log(f"{NAME}: skipped one listing ({e})")
        if not cards:
            break
    # mobile.de shows electric vs hybrid only as text, mark fuel for the filter
    for r in results:
        if r.fuel == "Hybrid":
            r.fuel = "Hybrid/Benzin"
    return results
