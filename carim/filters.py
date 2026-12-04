"""Checks every listing against the user's filters."""
import re

PLUGIN_WORDS = re.compile(
    r"plug.?in|phev|rechargeable|e-?hybrid|se-hybrid|\bgte\b|\b4xe\b|\brecharge\b|"
    r"\bp\d{3}e\b|\b[23]\d{2}e\b|\bt8\b|\bt6 recharge|\be-?tech plug|"
    r"hybride rech|steckdose|oplaadbaar|eHybrid", re.I)
LEASE_WORDS = re.compile(r"/\s*mois|par mois|per maand|p/m\b|/\s*monat|pro monat|"
                         r"\bleasing\b|\bloa\b|\blld\b|sans apport|mensualit", re.I)
NOT_PLUGIN_WORDS = re.compile(r"mild.?hybrid|\bmhev\b|full.?hybrid|\bhev\b|self.?charging|"
                              r"auto.?rechargeable|non rechargeable", re.I)
MICROCAR_WORDS = re.compile(r"\bami\b|topolino|ligier|aixam|microcar|chatenet|bellier|"
                            r"kabinenroller|mopedauto|voiturette|sans permis|quadricycle|"
                            r"\bmicrolino\b|urban hopper|voltino|\brocks\b|\bxev\b|\bjdm\b|twizy|mobilize duo|"
                            r"carver|silence s0|simplici|estrima|bir[oò]\b|cenntro|logistar|\bregis\b|"
                            r"\bpony\b|corallo|\bweez\b|piaggio|streetscooter|brommobiel|bakfiets|"
                            r"zonder rijbewijs|ohne f[uü]hrerschein|\b45 ?km", re.I)
MICROCAR_MAKES = {"autres", "others", "sonstige", "micro", "carver", "estrima", "cenntro",
                  "silence", "piaggio", "streetscooter", "aixam", "ligier", "microcar", "baw",
                  "mobilize", "chatenet", "bellier", "casalini", "microlino", "renault twizy"}
BATTERY_RENTAL_WORDS = re.compile(r"location (de )?(la )?batterie|batterie en location|"
                                  r"batteriemiete|miet-?batterie|battery (lease|rental)|"
                                  r"batterij ?huur", re.I)


def is_plugin_hybrid(car):
    if NOT_PLUGIN_WORDS.search(car.text):
        return False
    return bool(PLUGIN_WORDS.search(car.text))


def _norm(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


BRAND_ALIASES = {"volkswagen": ["vw", "volkswagen"], "mercedes benz": ["mercedes"],
                 "citroen": ["citroen"], "smart": ["smart"]}


def brand_matches(car, brands):
    make, title = _norm(car.make), " " + _norm(car.title) + " "
    for b in brands:
        nb = _norm(b)
        for alias in BRAND_ALIASES.get(nb, [nb]):
            if make.startswith(alias) or f" {alias} " in title:
                return True
    return False


def model_matches(car, models):
    wanted = [_norm(m) for m in re.split(r"[,;/]", models or "") if _norm(m)]
    if not wanted:
        return True
    hay = " " + _norm(car.title + " " + car.text) + " "
    return any(f" {m} " in hay for m in wanted)


def check(car, s):
    """Returns None if the car passes, or a short reason why it was rejected."""
    if s.brands and not brand_matches(car, s.brands):
        return "brand"
    if not model_matches(car, s.models):
        return "model"
    if car.price <= 0 or car.price > s.max_price:
        return "price"
    if car.price < s.min_price or LEASE_WORDS.search(car.text):
        return "lease/monthly price"
    age = car.age_months()
    if age is None or age >= s.max_age_years * 12:
        return "too old"
    if s.max_km and car.km > s.max_km:
        return "too many km"
    fuel = car.fuel.lower()
    electric = bool(re.search(r"[eé]le[ck]tr", fuel)) and not re.search(r"hybr|essence|diesel|benzin|petrol|/", fuel)
    if electric:
        if not s.include_electric:
            return "electric not wanted"
    else:
        if not s.include_plugin_hybrid:
            return "hybrid not wanted"
        if not is_plugin_hybrid(car):
            return "not rechargeable"
    if s.hide_microcars and (MICROCAR_WORDS.search(car.text) or car.make.lower() in MICROCAR_MAKES):
        return "microcar (no licence car)"
    if s.hide_damaged and car.damaged:
        return "damaged"
    if s.hide_battery_rental and BATTERY_RENTAL_WORDS.search(car.text):
        return "battery rental"
    return None


COUNTRY_CODES = {"F": "FR", "D": "DE", "B": "BE", "L": "LU", "NL": "NL", "A": "AT", "I": "IT", "E": "ES"}


def listing_from_row(title, price, reg, km, country, source, make, fuel, kmn, regy, regm,
                     damaged, ftext):
    """Rebuild a Listing from the database so the window can apply the same filters.
    Rows saved before 1.6 lack some fields: they are guessed from the title."""
    from .models import Listing
    if not regy:
        m = re.match(r"(?:(\d{1,2})/)?(\d{4})", reg or "")
        regm, regy = (int(m.group(1)) if m and m.group(1) else 0), (int(m.group(2)) if m else 0)
    if kmn is None or kmn < 0:
        digits = re.sub(r"\D", "", km or "")
        kmn = int(digits) if digits else -1
    if not fuel:
        fuel = "Électrique/Essence" if re.search(r"hybr|phev", title or "", re.I) else "Electrique"
    return Listing(source=source or "", source_id="", title=title or "",
                   make=make or (title or "").split(" ")[0], price=price or -1,
                   reg_month=regm or 0, reg_year=regy or 0, km=kmn, fuel=fuel, city="",
                   country=country or "", url="", damaged=bool(damaged),
                   text=ftext or title or "")


def visible(car, s):
    """True if a saved car should be shown in the list with the current settings."""
    if check(car, s) is not None:
        return False
    wanted = {COUNTRY_CODES.get(c, c) for c in s.countries}
    return not car.country or car.country in wanted
