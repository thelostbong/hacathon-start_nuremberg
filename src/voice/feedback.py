"""Stock changes and actual guest numbers told by voice.

Nothing here edits data/master. Current stock is the inventory table plus every logged change,
so the demo table stays as the team agreed it and the real changes stay separate.
Actual guests and usage are kept so the model can later be retrained on real days.
"""
import csv
from datetime import date, datetime
from pathlib import Path

from src.config import DATA_DIR
from src.data_loader import load_master

FEEDBACK_DIR = DATA_DIR / "feedback"
STOCK_LOG = "stock_changes.csv"
ACTUALS = "actual_guests.csv"
USAGE = "actual_usage.csv"

# Spoken names, English and German, for the ingredients in data/master/inventory.csv.
ALIASES = {
    "flour 00": ("flour", "pizza flour", "00 flour", "mehl", "pizzamehl", "tipo 00"),
    "fresh yeast": ("yeast", "hefe", "frischhefe"),
    "salt": ("salz",),
    "tomato sauce": ("tomato", "tomatoes", "tomatensauce", "tomatensoße", "tomatensosse", "tomaten"),
    "olive oil": ("oil", "olivenöl", "öl", "oel"),
    "mozzarella": ("mozarella", "mozzarela", "fior di latte"),
    "basil": ("basilikum", "basilicum"),
    "salami": (),
    "spicy salami": ("scharfe salami", "hot salami", "salami piccante", "pepperoni"),
    "cooked ham": ("ham", "prosciutto", "schinken", "kochschinken", "prosciutto cotto"),
    "mushrooms": ("mushroom", "pilze", "champignons", "funghi"),
    "gorgonzola": (),
    "parmesan": ("parmigiano", "parmesankäse"),
    "provolone": (),
    "bell pepper": ("pepper", "peppers", "bell peppers", "paprika", "paprikas"),
    "zucchini": ("courgette", "zucchinis", "zucchine"),
    "red onion": ("onion", "onions", "red onions", "zwiebel", "zwiebeln", "rote zwiebel", "rote zwiebeln"),
    "tuna": ("thunfisch", "tonno"),
    "garlic": ("knoblauch",),
    "helles beer": ("helles", "lager", "beer", "bier", "helles bier"),
    "wheat beer": ("weißbier", "weissbier", "weizen", "weizenbier", "hefeweizen"),
    "house wine": ("wine", "wein", "hauswein"),
    "cola bottle": ("cola", "coke", "cola bottles", "colaflaschen", "cola flaschen"),
    "apple juice": ("apfelsaft", "juice", "saft"),
    "sparkling water": ("water", "wasser", "mineralwasser", "sprudel", "sprudelwasser"),
}

# Spoken unit -> (stock unit, factor to that unit).
UNITS = {
    "g": ("g", 1), "gram": ("g", 1), "grams": ("g", 1), "gramm": ("g", 1),
    "kg": ("g", 1000), "kilo": ("g", 1000), "kilos": ("g", 1000), "kilogram": ("g", 1000),
    "kilograms": ("g", 1000), "kilogramm": ("g", 1000),
    "ml": ("ml", 1), "milliliter": ("ml", 1), "millilitre": ("ml", 1),
    "l": ("ml", 1000), "liter": ("ml", 1000), "litre": ("ml", 1000), "liters": ("ml", 1000),
    "litres": ("ml", 1000),
    "pcs": ("pcs", 1), "piece": ("pcs", 1), "pieces": ("pcs", 1), "stück": ("pcs", 1),
    "stueck": ("pcs", 1), "bottle": ("pcs", 1), "bottles": ("pcs", 1), "flasche": ("pcs", 1),
    "flaschen": ("pcs", 1),
}


def ingredient_name(spoken: str) -> str | None:
    """The inventory name for a spoken ingredient, or None if it is not one we stock."""
    text = " ".join(str(spoken).lower().replace("-", " ").split())
    for name, aliases in ALIASES.items():
        if text == name or text in aliases:
            return name
    # Longer names first, so 'spicy salami' wins over 'salami'.
    for name, aliases in sorted(ALIASES.items(), key=lambda item: -len(item[0])):
        for option in (name, *aliases):
            if f" {option} " in f" {text} ":
                return name
    return None


def to_stock_unit(quantity: float, spoken_unit: str | None, stock_unit: str) -> float | None:
    """Convert to the inventory unit. No unit means the stock unit. None if they do not match."""
    if spoken_unit is None or not str(spoken_unit).strip():
        return float(quantity)
    unit = UNITS.get(str(spoken_unit).lower().strip().rstrip("."))
    if unit is None or unit[0] != stock_unit:
        return None
    return float(quantity) * unit[1]


class Feedback:
    def __init__(self, directory: Path = FEEDBACK_DIR):
        self.directory = Path(directory)

    def _append(self, name: str, fields: list[str], row: dict) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / name
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            if new:
                writer.writeheader()
            writer.writerow(row)

    def _rows(self, name: str) -> list[dict]:
        path = self.directory / name
        if not path.exists():
            return []
        with path.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def stock(self) -> dict[str, tuple[float, str]]:
        """Current stock: the inventory table plus all logged changes."""
        inventory = load_master("inventory")
        stock = {row.ingredient: [float(row.current_stock), row.unit] for row in inventory.itertuples()}
        for row in self._rows(STOCK_LOG):
            if row["ingredient"] in stock:
                stock[row["ingredient"]][0] += float(row["change"])
        return {name: (max(quantity, 0.0), unit) for name, (quantity, unit) in stock.items()}

    def change_stock(self, ingredient: str, change: float, unit: str, reason: str, day: date) -> None:
        self._append(
            STOCK_LOG,
            ["logged_at", "day", "ingredient", "change", "unit", "reason"],
            {
                "logged_at": datetime.now().isoformat(timespec="seconds"),
                "day": day.isoformat(),
                "ingredient": ingredient,
                "change": change,
                "unit": unit,
                "reason": reason,
            },
        )

    def record_actuals(self, day: date, guests: int | None, used: list[tuple[str, float, str]]) -> None:
        logged_at = datetime.now().isoformat(timespec="seconds")
        if guests is not None:
            self._append(ACTUALS, ["logged_at", "date", "total_guests"],
                         {"logged_at": logged_at, "date": day.isoformat(), "total_guests": guests})
        for ingredient, quantity, unit in used:
            self._append(USAGE, ["logged_at", "date", "ingredient", "quantity", "unit"],
                         {"logged_at": logged_at, "date": day.isoformat(), "ingredient": ingredient,
                          "quantity": quantity, "unit": unit})
            self.change_stock(ingredient, -quantity, unit, "used", day)
