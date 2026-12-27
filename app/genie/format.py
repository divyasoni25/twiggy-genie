"""Text rendering for Genie replies."""
from .hindi import AND, over_text, tr

DIET_LABEL = {"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian", "nonveg": "non-veg"}
STAGE_LABEL = {"PLACED": "placed", "ACCEPTED": "accepted by the restaurant", "PREPARING": "being prepared",
               "OUT_FOR_DELIVERY": "out for delivery", "DELIVERED": "delivered", "CANCELLED": "cancelled"}


def describe_constraints(user: dict, c: dict | None = None) -> str:
    c = c or {}
    diet = c.get("diet") if c.get("diet") and c.get("diet") != user["diet"] else user["diet"]
    allergens = list(dict.fromkeys([*(user.get("allergens") or []), *(c.get("allergens") or [])]))
    parts = []
    if diet != "nonveg":
        parts.append(DIET_LABEL[diet])
    if allergens:
        parts.append("free of " + ", ".join(a.replace("_", " ") for a in allergens))
    return " and ".join(parts) if parts else "within your preferences"


def price_line(pv: dict, lang: str = "en") -> str:
    """The exact total and arrival time, always written by code."""
    warn = tr("warn", lang, over=over_text(pv["warnings"], lang)) if pv["warnings"] else ""
    return tr("price", lang, total=pv["total"], eta=pv["eta_minutes"], warn=warn)


def format_preview(pv: dict, lang: str = "en") -> str:
    names = [f"{i['quantity']} × **{i['name']}**" if i["quantity"] > 1 else f"**{i['name']}**" for i in pv["items"]]
    dishes = names[0] if len(names) == 1 else ", ".join(names[:-1]) + AND[lang] + names[-1]
    return f"{tr('built', lang, dishes=dishes, place=pv['restaurant']['name'])} {price_line(pv, lang)}"


def format_order(o: dict) -> str:
    return (f"Your order from **{o['restaurant']['name']}** is **{STAGE_LABEL.get(o['status'], o['status'])}**. "
            f"The total is ₹{o['total']}" + ("." if o["status"] in ("DELIVERED", "CANCELLED") else f" and it takes about {o['eta_minutes']} minutes.") + (" You can still cancel it." if o.get("can_cancel") else ""))


def order_placed(o: dict, lang: str = "en") -> str:
    return tr("placed", lang, place=o["restaurant"]["name"], total=o["total"], eta=o["eta_minutes"])
