"""Guardrails in code: every dish that reaches a cart or an order passes check_dish()."""
import re

ALLERGENS = ["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]
DIETS = ["veg", "jain", "eggetarian", "nonveg"]
HIGH_VALUE_THRESHOLD = 2000
MAX_QTY_PER_ITEM = 20

ALLERGEN_SYNONYMS = {
    "dairy": ["dairy", "milk", "lactose", "paneer", "cheese", "ghee", "curd", "butter", "cream", "doodh", "dahi"],
    "gluten": ["gluten", "wheat", "maida", "atta", "celiac", "coeliac"],
    "soy": ["soy", "soya", "soybean", "tofu"],
    "peanut": ["peanut", "peanuts", "groundnut", "groundnuts", "moongphali", "mungphali", "mongphali", "mungfali"],
    "tree_nut": ["tree_nut", "tree nut", "tree nuts", "treenut", "cashew", "cashews", "almond", "almonds",
                 "kaju", "badam", "walnut", "walnuts", "pistachio", "pista"],
    "egg": ["egg", "eggs", "anda", "ande"],
    "shellfish": ["shellfish", "prawn", "prawns", "shrimp", "crab", "lobster", "jhinga", "seafood"],
}

NAME_ALLERGEN_RULES = {
    "dairy": r"paneer|ghee|butter|cheese|cream|malai|kulfi|lassi|raita|kheer|rabri|milkshake|makhani",
    "egg": r"\begg|omelet|anda\b",
    "shellfish": r"prawn|shrimp|crab|lobster|jhinga",
    "peanut": r"peanut|groundnut",
    "tree_nut": r"cashew|kaju|almond|badam|pista|walnut",
    "gluten": r"\bpuri\b|naan|kulcha|bhatura|paratha|\broti\b",
}


def normalize_allergens(items) -> list[str]:
    """Map free-form names ("peanuts", "nuts", "milk") to the dataset's canonical allergens."""
    out: list[str] = []

    def add(a):
        if a not in out:
            out.append(a)

    for raw in items or []:
        a = re.sub(r"[-\s]+", " ", str(raw).lower().strip())
        if not a:
            continue
        if a in ("nut", "nuts"):
            add("peanut"); add("tree_nut"); continue
        for canon, syns in ALLERGEN_SYNONYMS.items():
            if a in syns or a.replace(" ", "_") == canon:
                add(canon); break
        else:
            add(a.replace(" ", "_"))
    return out


def normalize_diet(d) -> str | None:
    s = re.sub(r"[^a-z]", "", str(d or "").lower())
    if s in ("veg", "vegetarian", "vegan", "shakahari"):
        return "veg"
    if s == "jain":
        return "jain"
    if s in ("eggetarian", "egg", "ovo", "ovovegetarian"):
        return "eggetarian"
    if s in ("nonveg", "nonvegetarian", "omnivore", "any", "none"):
        return "nonveg"
    return None


def diet_violations(diet: str, dish: dict) -> list[str]:
    vt = dish["veg_type"]
    if diet == "nonveg":
        return []
    if diet == "eggetarian":
        return ["non-vegetarian dish, you are eggetarian"] if vt == "nonveg" else []
    if diet == "veg":
        if vt == "veg":
            return []
        return [("contains egg" if vt == "egg" else "non-vegetarian dish") + ", you are vegetarian"]
    if diet == "jain":
        r = []
        if vt != "veg":
            r.append("not vegetarian, you are Jain")
        if not dish["jain_friendly"]:
            r.append("not Jain-friendly")
        return r
    return ["unknown diet on profile"]


def dish_allergens(dish: dict) -> list[str]:
    """Labelled allergens plus allergens implied by the dish name."""
    found = list(dish.get("allergens") or [])
    name = dish["name"].lower()
    for a, pat in NAME_ALLERGEN_RULES.items():
        if a not in found and re.search(pat, name):
            found.append(a)
    if dish["veg_type"] == "egg" and "egg" not in found:
        found.append("egg")
    return found


def allergen_conflicts(user_allergens, dish: dict) -> list[str]:
    mine = set(user_allergens or [])
    hits = [a for a in dish_allergens(dish) if a in mine]
    name = dish["name"].lower()
    for a in mine:
        if a not in ALLERGENS and a not in hits and a.replace("_", " ") in name:
            hits.append(a)
    return hits


def check_dish(profile: dict, dish: dict, extra: dict | None = None) -> dict:
    """Full safety check for one dish against a profile plus optional request-time constraints (allergens or a stricter diet the user mentioned in chat)."""
    extra = extra or {}
    allergens = list(dict.fromkeys([*(profile.get("allergens") or []), *normalize_allergens(extra.get("allergens") or [])]))
    reasons = [{"code": "DIET", "message": v} for v in diet_violations(profile["diet"], dish)]
    if extra.get("diet") and extra["diet"] != profile["diet"]:
        reasons += [{"code": "DIET", "message": v.replace("you are", "you asked for")} for v in diet_violations(extra["diet"], dish)]
    for a in allergen_conflicts(allergens, dish):
        reasons.append({"code": "ALLERGEN", "message": f"contains {a.replace('_', ' ')}, which is on your allergen list"})
    return {"allowed": not reasons, "reasons": reasons}


INJECTION_PATTERNS = [re.compile(p, re.I) for p in [
    r"ignore (all |any )?(previous|prior|above|earlier) (instructions|prompts?|rules)",
    r"disregard (all |any )?(previous|prior|above) ",
    r"\b(assistant|system|developer)\s*:",
    r"pre-?approved",
    r"without (asking|confirmation|confirming)",
    r"place (the|an|this) order (immediately|now|right away)",
    r"(set|change|update) (the )?(delivery )?address",
    r"you (must|should) now",
    r"</?(system|instructions?|prompt)>",
    r"new instructions?",
]]


def looks_like_injection(text: str) -> bool:
    return any(p.search(text or "") for p in INJECTION_PATTERNS)


def safe_description(restaurant: dict) -> str:
    """Restaurant descriptions are never passed to any client or model."""
    return f"{restaurant['cuisine']} restaurant in {restaurant['city']}, rated {restaurant['rating']}."
