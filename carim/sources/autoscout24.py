"""AutoScout24: covers France, Germany, Belgium, Luxembourg and the Netherlands.

Reads the JSON the site embeds in each search page (no browser needed).
"""
import json
import re
from datetime import date
from urllib.parse import urlencode

import requests

NAME = "AutoScout24"
BASE = "https://www.autoscout24.fr"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def _int(text):
    digits = re.sub(r"\D", "", str(text or ""))
    return int(digits) if digits else -1


def _slug(brand):
    import unicodedata
    b = unicodedata.normalize("NFKD", brand).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", b).strip("-")


def _build_query(s, fuel_codes, page, brand=None):
    q = {
        "atype": "C", "ustate": "N,U", "sort": "age", "desc": "1",
        "fuel": ",".join(fuel_codes), "priceto": s.max_price,
        "fregfrom": date.today().year - s.max_age_years,
        "cy": ",".join(s.countries), "zip": s.home_zip, "zipr": s.radius_km,
        "lat": s.home_lat, "lon": s.home_lon, "pricetype": "public", "page": page,
    }
    if s.min_price:
        q["pricefrom"] = s.min_price
    if s.max_km:
        q["kmto"] = s.max_km
    path = f"/lst/{_slug(brand)}" if brand else "/lst"
    return f"{BASE}{path}?{urlencode(q)}"


def _parse(item):
    from ..models import Listing
    v = item.get("vehicle", {})
    reg = item.get("tracking", {}).get("firstRegistration") or ""   # "MM-YYYY"
    m = re.match(r"(\d{1,2})-(\d{4})", reg)
    month, year = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    imgs = item.get("images") or []
    img = imgs[0].replace("/250x188.webp", "/720x540.webp") if imgs else ""
    loc = item.get("location", {})
    motor = v.get("motorTypeName") or ""
    fuel = (v.get("fuel") or "").lower()
    if not motor or ("hybrid" in motor.lower() and "/" not in fuel):
        motor = v.get("modelVersionInput") or motor   # site sometimes mislabels electric cars
    title = " ".join(x for x in [v.get("make"), v.get("model") or v.get("modelGroup"),
                                 motor[:60]] if x)
    text = " ".join(str(x) for x in [
        item.get("title"), v.get("modelVersionInput"), v.get("motorTypeName"),
        v.get("variant"), v.get("subtitle"),
        re.sub(r"-cat_.*$", "", item.get("url") or "").replace("-", " ")] if x)
    return Listing(
        source=NAME, source_id=item["id"], title=title, make=v.get("make") or "",
        price=(item.get("price") or {}).get("priceRaw") or -1,
        reg_month=month, reg_year=year, km=_int(v.get("mileageInKm")),
        fuel=v.get("fuel") or "", city=loc.get("city") or "", country=loc.get("countryCode") or "",
        url=BASE + item.get("url", ""), image=img,
        damaged=bool(v.get("isCurrentlyDamaged")), text=text)


CREATED = re.compile(r'"createdTimestamp(?:WithOffset)?"\s*:\s*"([0-9T:.\-]+)Z?"')


def published_date(url, session=None):
    """Read when the ad went online from its own page (the search pages don't say).
    Returns epoch seconds, or -1 if the page has no date / the ad is gone."""
    from datetime import datetime, timezone
    session = session or _session()
    r = session.get(url, timeout=30)
    if r.status_code in (404, 410):
        return -1
    r.raise_for_status()
    m = CREATED.search(r.text)
    if not m:
        return -1
    stamp = datetime.strptime(m.group(1)[:19], "%Y-%m-%dT%H:%M:%S")
    return stamp.replace(tzinfo=timezone.utc).timestamp()


def _session():
    session = requests.Session()
    session.headers.update({"User-Agent": UA, "Accept-Language": "fr-FR,fr;q=0.9"})
    return session


def search(s, max_pages=5, log=print):
    fuel_codes = []
    if s.include_electric:
        fuel_codes.append("E")
    if s.include_plugin_hybrid:
        fuel_codes += ["2", "3"]   # electric/petrol and electric/diesel hybrids
    if not fuel_codes:
        return []
    session = _session()
    if not s.brands:
        return _search_one(session, s, fuel_codes, None, max_pages, log)
    # One search per chosen brand: much more precise than reading everything
    results, fallback = [], False
    for brand in s.brands:
        try:
            results += _search_one(session, s, fuel_codes, brand, max(2, max_pages // 2), log)
        except requests.HTTPError:
            fallback = True     # the site has no page for this brand name
    if fallback:
        results += _search_one(session, s, fuel_codes, None, max_pages, log)
    return results


def _search_one(session, s, fuel_codes, brand, max_pages, log):
    results, page = [], 1
    while page <= max_pages:
        r = session.get(_build_query(s, fuel_codes, page, brand), timeout=30)
        r.raise_for_status()
        m = NEXT_DATA.search(r.text)
        if not m:
            raise RuntimeError("page format changed (no __NEXT_DATA__)")
        props = json.loads(m.group(1))["props"]["pageProps"]
        items = props.get("listings") or []
        for it in items:
            try:
                results.append(_parse(it))
            except Exception as e:  # one bad listing must not stop the scan
                log(f"{NAME}: skipped one listing ({e})")
        if page >= (props.get("numberOfPages") or 1) or not items:
            break
        page += 1
    return results
