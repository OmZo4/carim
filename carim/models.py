from dataclasses import dataclass
from datetime import date


@dataclass
class Listing:
    source: str
    source_id: str
    title: str
    make: str
    price: int
    reg_month: int      # first registration month (0 if unknown)
    reg_year: int       # first registration year (0 if unknown)
    km: int             # -1 if unknown
    fuel: str
    city: str
    country: str
    url: str
    image: str = ""
    damaged: bool = False
    text: str = ""      # all descriptive text, used for keyword filters
    published: float = 0.0   # when the seller put the ad online (epoch), 0 if unknown

    @property
    def uid(self):
        return f"{self.source}:{self.source_id}"

    @property
    def fingerprint(self):
        """Same car posted on two sites usually has the same make, price and km."""
        return f"{self.make.lower()}|{self.price}|{self.km}"

    def age_months(self, today=None):
        if not self.reg_year:
            return None
        today = today or date.today()
        return (today.year - self.reg_year) * 12 + (today.month - (self.reg_month or 1))

    def reg_label(self):
        if not self.reg_year:
            return "?"
        return f"{self.reg_month:02d}/{self.reg_year}" if self.reg_month else str(self.reg_year)

    def km_label(self):
        return "? km" if self.km < 0 else f"{self.km:,} km".replace(",", " ")
