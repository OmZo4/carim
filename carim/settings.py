"""User settings, saved as JSON next to the app."""
import json
import os
from dataclasses import asdict, dataclass, field

APP_DIR = os.path.join(os.path.expanduser("~"), ".carim")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
DEFAULTS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "defaults.json")


@dataclass
class Settings:
    # Search filters
    max_price: int = 10000
    min_price: int = 3000          # below this it is almost always a monthly lease price
    max_age_years: int = 5         # FCR Tunisia: car must be under 5 years old
    max_km: int = 0                # 0 = no limit
    home_zip: str = "94350"        # Villiers-sur-Marne
    home_lat: float = 48.8275
    home_lon: float = 2.5447
    radius_km: int = 1000          # far enough to reach all of Germany
    countries: list = field(default_factory=lambda: ["F", "D", "B", "L", "NL"])
    include_electric: bool = True
    include_plugin_hybrid: bool = True
    brands: list = field(default_factory=list)   # empty = all brands
    models: str = ""               # e.g. "Spring, Zoe, 208" (empty = all models)
    hide_microcars: bool = True    # Citroen Ami, Ligier, Aixam... (licence-free quadricycles)
    hide_damaged: bool = True
    hide_battery_rental: bool = True
    # Sources
    use_autoscout24: bool = True
    use_aramisauto: bool = True     # France, sold and delivered by Aramisauto
    use_mobilede: bool = False     # experimental, needs a browser window
    use_leboncoin: bool = True     # confirmed working on the owner's PC (browser window)
    # WhatsApp
    whatsapp_enabled: bool = True
    send_to_self: bool = True      # send to the WhatsApp account that scanned the QR code
    own_phone: str = ""            # detected automatically from WhatsApp Web
    contact_phone: str = ""        # optional extra person, e.g. +216 12 345 678
    error_phone: str = ""          # gets a WhatsApp when CARim has a problem (set in defaults.json)
    max_messages_per_scan: int = 15
    send_backlog_on_first_scan: bool = False
    auto_send: bool = False        # False = send only when "Envoyer sur WhatsApp" is clicked
    # Updates (JSON manifest URL, empty = no automatic updates)
    update_url: str = "https://raw.githubusercontent.com/OmZo4/carim/main/version.json"
    # Timing
    interval_minutes: int = 15

    @classmethod
    def load(cls):
        """Code defaults, then defaults.json shipped in the zip (private values such as
        the alert number, kept out of the public repository), then the user's own settings."""
        s = cls()
        for path in (DEFAULTS_FILE, SETTINGS_FILE):
            try:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
                for k, v in data.items():
                    if hasattr(s, k):
                        setattr(s, k, v)
            except (OSError, ValueError):
                pass
        return s

    def save(self):
        os.makedirs(APP_DIR, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)


BRANDS = ["Audi", "BMW", "BYD", "Citroën", "Cupra", "Dacia", "DS", "Fiat", "Ford", "Honda",
          "Hyundai", "Jeep", "Kia", "Lexus", "Mazda", "Mercedes-Benz", "MG", "Mini",
          "Mitsubishi", "Nissan", "Opel", "Peugeot", "Polestar", "Porsche", "Renault", "Seat",
          "Skoda", "smart", "Suzuki", "Tesla", "Toyota", "Volkswagen", "Volvo"]

COUNTRY_NAMES = {"F": "France", "D": "Allemagne", "B": "Belgique", "L": "Luxembourg",
                 "NL": "Pays-Bas", "A": "Autriche", "I": "Italie", "E": "Espagne"}
