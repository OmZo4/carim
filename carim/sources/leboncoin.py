"""Leboncoin (France only). The site blocks simple downloads, so it is read
through the visible browser. Enabled by default (confirmed working on a home PC).
"""
import json
import re
from urllib.parse import urlencode

NAME = "Leboncoin"
FUELS = {"electric": "4", "hybrid": "6"}   # 4 = électrique, 6 = hybride (any kind)


def _attr(ad, key):
    for a in ad.get("attributes") or []:
        if a.get("key") == key:
            return a.get("value"), a.get("value_label") or a.get("value")
    return None, None


def _parse(ad):
    from ..models import Listing
    price = ad.get("price") or [-1]
    regdate, _ = _attr(ad, "regdate")              # year, e.g. "2022"
    issuance, _ = _attr(ad, "issuance_date")       # "MM/YYYY" when present
    month, year = 0, int(regdate) if regdate and str(regdate).isdigit() else 0
    m = re.match(r"(\d{2})/(\d{4})", str(issuance or ""))
    if m:
        month, year = int(m.group(1)), int(m.group(2))
    mileage, _ = _attr(ad, "mileage")
    _, fuel_label = _attr(ad, "fuel")
    brand, brand_label = _attr(ad, "brand")
    loc = ad.get("location") or {}
    imgs = (ad.get("images") or {}).get("urls_large") or (ad.get("images") or {}).get("urls") or []
    return Listing(
        source=NAME, source_id=str(ad.get("list_id")), title=ad.get("subject") or "",
        make=brand_label or "", price=int(price[0]) if price else -1,
        reg_month=month, reg_year=year,
        km=int(mileage) if mileage and str(mileage).isdigit() else -1,
        fuel=fuel_label or "", city=loc.get("city") or "", country="FR",
        url=ad.get("url") or "", image=imgs[0] if imgs else "",
        text=f"{ad.get('subject', '')} {ad.get('body', '')}",
        published=_when(ad.get("first_publication_date")))


def _when(text):
    """'2026-12-04 10:11:12' (French time) -> epoch seconds, 0 if unknown."""
    import time
    try:
        return time.mktime(time.strptime(str(text)[:19], "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError, OverflowError):
        return 0.0


def search(s, browser, max_pages=2, log=print):
    from datetime import date
    fuels = ([FUELS["electric"]] if s.include_electric else []) + \
            ([FUELS["hybrid"]] if s.include_plugin_hybrid else [])
    if not fuels:
        return []
    radius_m = min(s.radius_km, 1000) * 1000
    page = browser.page("leboncoin")
    results = []
    for n in range(1, max_pages + 1):
        q = {"category": "2", "fuel": ",".join(fuels),
             "price": f"{s.min_price}-{s.max_price}",
             "regdate": f"{date.today().year - s.max_age_years}-max",
             "locations": f"Villiers-sur-Marne_{s.home_zip}__{s.home_lat}_{s.home_lon}_5000_{radius_m}",
             "sort": "time", "order": "desc", "page": n}
        if s.max_km:
            q["mileage"] = f"min-{s.max_km}"
        page.goto("https://www.leboncoin.fr/recherche?" + urlencode(q), timeout=60000)
        page.wait_for_timeout(3000)
        try:
            raw = page.locator("script#__NEXT_DATA__").inner_text(timeout=15000)
        except Exception:
            raise RuntimeError("blocked or captcha shown: open the browser window and solve it once")
        data = json.loads(raw)["props"]["pageProps"]
        ads = (data.get("searchData") or {}).get("ads") or []
        for ad in ads:
            try:
                results.append(_parse(ad))
            except Exception as e:
                log(f"{NAME}: skipped one listing ({e})")
        if len(ads) < 30:
            break
    return results
