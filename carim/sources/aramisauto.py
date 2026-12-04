"""Aramis Auto (France): used cars sold and delivered by Aramisauto.

Reads the data the site embeds in each search page (no browser needed).
The site gives no publication date, so CARim shows the day it first saw the car.
"""
import json
import re
from datetime import date

import requests

from .autoscout24 import UA

NAME = "Aramis Auto"
BASE = "https://www.aramisauto.com"
PATHS = {"electric": "/voitures/occasion/electrique/",
         "hybrid": "/voitures/occasion/hybride-rechargeable/"}
NUXT = re.compile(r'id="__NUXT_DATA__"[^>]*>(.*?)</script>', re.S)
LINK = re.compile(r'href="(/voitures/[^"?]+/rv(\d+))')
PER_PAGE = 24


def _resolve(raw, i, depth=0):
    """The page stores its data as a flat list where objects point to other entries."""
    if not isinstance(i, int) or i < 0 or i >= len(raw) or depth > 8:
        return None
    v = raw[i]
    if isinstance(v, dict):
        return {k: _resolve(raw, x, depth + 1) for k, x in v.items()}
    if isinstance(v, list):
        if v and v[0] in ("ShallowReactive", "Reactive", "Ref", "ShallowRef"):
            return _resolve(raw, v[1], depth)
        return [_resolve(raw, x, depth + 1) for x in v]
    return v


def _page(session, url):
    r = session.get(url, timeout=30)
    r.raise_for_status()
    m = NUXT.search(r.text)
    if not m:
        raise RuntimeError("page format changed (no __NUXT_DATA__)")
    raw = json.loads(m.group(1))
    links = {vid: BASE + path for path, vid in LINK.findall(r.text)}
    for x in raw:
        if isinstance(x, dict) and "count" in x and "vehicles" in x:
            count = raw[x["count"]] if isinstance(x["count"], int) else 0
            vehicles = [_resolve(raw, i) for i in raw[x["vehicles"]]]
            return count or 0, [v for v in vehicles if v], links
    return 0, [], links


def _parse(v, links):
    from ..models import Listing
    vid = str(v.get("id"))
    reg = v.get("firstRegistrationDate") or ""          # "2022-01-31"
    m = re.match(r"(\d{4})-(\d{2})", reg)
    year, month = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    price = (v.get("sellingPriceWithTaxes") or {}).get("eur") \
        or (v.get("advertisedPrice") or {}).get("eur") or -1
    energy = v.get("energyType") or {}
    km = (v.get("mileage") or {}).get("km")
    title = " ".join(str(x) for x in [v.get("makerName"), v.get("modelName"),
                                      v.get("engineName"), v.get("trimLevel")] if x)
    where = (v.get("freeDeliveryLocation") or {}).get("label") or ""
    return Listing(
        source=NAME, source_id=vid, title=title, make=v.get("makerName") or "",
        price=int(price), reg_month=month, reg_year=year,
        km=int(km) if isinstance(km, (int, float)) else -1,
        fuel=energy.get("label") or "", city=where, country="FR",
        url=links.get(vid) or f"{BASE}/voitures/occasion/?vehicleId={vid}",
        image=v.get("thumbnailUrl") or "",
        text=f"{title} {v.get('trimLevelLong') or ''} {energy.get('label') or ''}")


def search(s, max_pages=5, log=print):
    if "F" not in s.countries:
        return []
    kinds = (["electric"] if s.include_electric else []) + \
            (["hybrid"] if s.include_plugin_hybrid else [])
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"})
    results = []
    for kind in kinds:
        for page in range(1, max_pages + 1):
            q = [("orderBy", "publication_date_desc"), ("pricesTotal[max]", s.max_price),
                 ("years[min]", date.today().year - s.max_age_years), ("page", page)]
            if s.min_price:
                q.append(("pricesTotal[min]", s.min_price))
            if s.max_km:
                q.append(("mileage[max]", s.max_km))
            url = BASE + PATHS[kind] + "?" + "&".join(f"{k}={v}" for k, v in q)
            count, vehicles, links = _page(session, url)
            for v in vehicles:
                try:
                    results.append(_parse(v, links))
                except Exception as e:  # one bad listing must not stop the scan
                    log(f"{NAME}: skipped one listing ({e})")
            if not vehicles or page * PER_PAGE >= count:
                break
    return results
