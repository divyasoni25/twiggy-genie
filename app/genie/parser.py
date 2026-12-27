"""Deterministic language understanding for Genie (English + common Hinglish)."""
import re

from ..guardrails import normalize_allergens
from .hindi import to_latin

NUM_WORDS = {"one": 1, "a": 1, "an": 1, "single": 1, "two": 2, "couple": 2, "pair": 2, "three": 3, "four": 4, "five": 5,
             "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
             "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "das": 10}
NUM = r"(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|couple|ek|teen|char|paanch|das)"


def to_num(s: str) -> int:
    return int(s) if s.isdigit() else NUM_WORDS[s]


CUISINES = [
    ("South Indian", r"\bsouth[- ]indian\b|\bdosa|\bidli|\bvada\b|\bupma\b|\bsambar\b"),
    ("North Indian", r"\bnorth[- ]indian\b|\bpunjabi\b|\bmughlai\b"),
    ("Chinese", r"\bchinese\b|\bindo[- ]chinese\b|\bnoodles?\b|\bmanchurian\b|\bschezwan\b|\bhakka\b"),
    ("Street Food", r"\bstreet[- ]food\b|\bchaat\b|\bpav\b|\bpuri\b|\bsnacks?\b"),
    ("Healthy", r"\bhealthy\b|\bsalad\b|\bdiet food\b|\bbowl\b"),
    ("Seafood", r"\bsea ?food\b|\bfish\b|\bcoastal\b"),
    ("Biryani", r"\bbiryani\b"),
    ("Desserts", r"\bdesserts?\b|\bsweets?\b|\bsweet dish\b|\bmee?th(?:a|e|i)\b|\bmithai\b"),
]
DESSERT_WORDS = r"\b(desserts?|sweets?|sweet dish|mee?th(?:a|e|i)|mithai)\b"

TYPOS = {"panner": "paneer", "paner": "paneer", "panneer": "paneer", "biriyani": "biryani", "briyani": "biryani",
         "biriani": "biryani", "biryani's": "biryani", "noodels": "noodles", "manchurain": "manchurian", "dosai": "dosa",
         "bhelpuri": "bhel puri", "panipuri": "pani puri", "pavbhaji": "pav bhaji", "vadapav": "vada pav", "vadapao": "vada pav",
         "wada": "vada", "pao": "pav", "gulabjamun": "gulab jamun", "masaladosa": "masala dosa", "friedrice": "fried rice", "cholebhature": "chole bhature",
         "resturant": "restaurant", "restraunt": "restaurant", "restaurent": "restaurant", "desert": "dessert", "deserts": "desserts"}
GENERIC_PLACE = re.compile(r"^(?:the |some |any |an? )?(?:other|another|different|new|more|better|cheaper|nearby|some|any)\b|"
                           r"\b(?:restaurants?|hotels?|places?|shops?|outlets?|options?|joints?)$|^(?:somewhere|elsewhere|anywhere)\b")
OTHER_PLACES = re.compile(r"\b(?:other|another|different|more|some other)\s+(?:restaurants?|hotels?|places?|shops?|outlets?|options?|joints?)\b|"
                          r"\b(?:somewhere|anywhere) else\b|\belsewhere\b|\bkahin aur\b|\bdusr[ie] (?:jagah|restaurant)\b")
NEGATED_NONVEG = re.compile(r"\b(?:no|not|without|avoid|skip|zero|nahi|don'?t (?:want|need|eat|like)|do not (?:want|need|eat|like)|never eat)\s+"
                            r"(?:any |some |a )?non[- ]?veg(?:etarian)?\b|\bnon[- ]?veg(?:etarian)? (?:nahi|mat|not allowed)\b")
EXCLUDE = re.compile(r"\b(?:no|not|without|except|excluding|other than|anything but|but not|avoid|skip|don'?t (?:want|need|like)|"
                     r"do not (?:want|need|like)|nothing with)\s+(?:any |a |an |the |more )?([a-z]+(?: [a-z]+)?)")
EXCLUDE_HI = re.compile(r"\b([a-z]+) (?:nahi|nahin|mat|na)(?: chahiye| chahie)?\b")
CANCEL_FILLER = set("i we want to wanna would like need can could you please pls plz it that this the my our just now placed last recent previous "
                    "one order orders food everything all kar do karo de dijiye hey ok okay cancel canceled cancelled canceling cancelling "
                    "immediately right away also actually sorry mera meri yeh ye woh wo".split())
SOMETHING_ELSE = re.compile(r"\b(?:something|anything) (?:else|different)\b|\b(?:different|another|other|some other|any other) "
                            r"(?:dish|dishes|food|item|items|thing|meal)\b|\bkuch aur\b|\bkoi aur (?:dish|cheez)\b")
MENU = re.compile(r"\bmenu\b|\bwhat (?:do|does|all do|all does) (?:they|it|[a-z0-9' ]{3,40}?) (?:have|serve|offer|sell|make)\b|"
                  r"\bwhat(?:'s| is| all is)? (?:there|available) (?:at|in|from)\b|\bwhat can i (?:get|order) (?:at|from)\b")

ALLERGEN_WORD = r"(peanuts?|groundnuts?|nuts?|tree[ _-]?nuts?|cashews?|almonds?|dairy|milk|lactose|gluten|wheat|soya?|eggs?|shellfish|prawns?|shrimps?|crabs?|seafood|doodh|dahi|and[ae]|kaju|badam|mo?u?ngphali|mungfali|jhinga)"
ALLERGEN_LIST = rf"{ALLERGEN_WORD}(?:(?:\s*(?:and|or|aur|ya|&|,)\s*|\s+)(?:any\s+)?{ALLERGEN_WORD})*"

AFFIRM = re.compile(r"^\s*(yes|yeah|yep|yup|ya|y|sure|ok|okay|okk|confirm(ed)?|go ahead|do it|order it|book it|proceed|please do|"
                    r"absolutely|definitely|haan|haa|han|ha|haanji|ji haan|ji|theek hai|thik hai|thik h|chalega|kar do|kardo|done|correct|place it|place the order|place order)\b", re.I)
NEGATE = re.compile(r"^\s*(no|nope|nah|n|cancel|stop|don'?t|do not|wait|hold on|not now|nahi|nahin|mat|ruko|change)\b", re.I)
YES_FILLER = set("yes yeah yep yup ya y sure ok okay okk confirm confirmed go ahead do it order book proceed please absolutely "
                 "definitely haan haa han ha haanji ji theek thik hai h chalega kar kardo done correct place the now thanks thank you "
                 "that's thats fine great perfect sounds good same again bhai karo kardo order! looks".split())
HEDGE = re.compile(r"\b(but|wait|actually|instead|change|also|add|remove|swap|what|which|how|why|maybe|not sure|hmm|lekin|par)\b", re.I)


def is_affirmative(text: str) -> bool:
    """True only for a plain confirmation, decided in code. Questions and "yes, but..." are not a yes."""
    t = to_latin(text).strip()
    if not t or "?" in t or re.search(r"[^\W\d_a-zA-Z]", t) or NEGATE.match(t) or HEDGE.search(t) or not AFFIRM.match(t):
        return False
    words = [w for w in re.split(r"[^a-z'!]+", t.lower()) if w]
    return len(words) <= 8 and all(w.strip("!") in YES_FILLER for w in words)


def is_negative(text: str) -> bool:
    return bool(NEGATE.match(to_latin(text)))


GENERIC = {"special", "combo", "large", "regular", "the", "and", "with", "for", "veg"}


def singular(w: str) -> str:
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if re.search(r"(ss|us)$", w):
        return w
    if re.search(r"(ches|shes|xes)$", w):
        return w[:-2]
    if w.endswith("s") and len(w) > 3:
        return w[:-1]
    return w


def parse_message(text: str, dish_vocab: set | None = None) -> dict:
    """Extract structured constraints and commands from one user message."""
    raw = str(text or "")
    t = " " + re.sub(r"\s+", " ", re.sub(r"\brs\.?\s*", " ", re.sub(r"[₹,]", " ", to_latin(raw).lower()))) + " "
    t = re.sub(r"[a-z']+", lambda m: TYPOS.get(m[0], m[0]), t)
    out: dict = {"raw": raw, "allergens": [], "signals": [], "exclude_words": [], "exclude_cuisines": []}
    sig = out["signals"].append

    ts = t.strip()
    if ((m := re.search(rf"\b(?:make|change|update|set) (?:it|that|this|them|those|the quantity|quantity|qty)(?: to| into)? {NUM}\b", t))
            or (m := re.search(rf"\b{NUM} (?:kar do|karo|kardo)\b", t))):
        out["edit"] = {"kind": "set_quantity", "quantity": to_num(m[1])}
    elif m := re.search(r"\b(?:swap|replace|change|exchange|badal(?:o|do)?)\s+(?:the |my )?(.+?)\s+(?:for|with|to|se)\s+(.+)$", ts):
        out["edit"] = {"kind": "swap", "target": m[1].strip(), "want": m[2].strip()}
    elif (m := re.search(r"\b(?:remove|delete|drop|hata(?:o|do)?)\s+(?:the |my )?(.+)$", ts)) and not re.search(r"\border\b", m[1]):
        out["edit"] = {"kind": "remove", "target": m[1].strip()}
    elif re.search(r"\b(?:less|kam|not so|not too) spic(?:y|e)|\bmilder\b|\bless teekha\b", t) and re.search(r"\b(make|it|this)\b", t):
        out["edit"] = {"kind": "swap", "target": "", "want": "less spicy"}
    elif re.search(r"\b(?:cheaper|sasta)\b", t) and re.search(r"\b(make|something|it)\b", t) and not re.search(r"\border\b", t):
        out["edit"] = {"kind": "swap", "target": "", "want": "cheaper"}

    cancel = re.search(r"\bcancel(?:l?ed|l?ing)?\b", t) and not re.search(r"\b(?:don'?t|do not|not|never|mat)\s+(?:want to |wanna )?cancel|\bcancel (?:mat|nahi)\b", t)
    leftover = [w for w in re.findall(r"[a-z]+", t) if w not in CANCEL_FILLER] if cancel else []
    if cancel and (re.search(r"\border\b", t) and not leftover):
        out["command"] = "cancel_order"
    elif cancel and not leftover:
        out["command"] = "cancel_last"
    elif cancel and "edit" not in out and dish_vocab and any(singular(w) in dish_vocab for w in leftover):
        out["edit"] = {"kind": "remove", "target": " ".join(leftover)}
    elif cancel:
        out["command"] = "cancel_order" if re.search(r"\border\b", t) else "cancel_last"
    elif re.search(r"\btrack\b|\bwhere('s| is) my (order|food)\b|\border status\b|\bkahan (hai|h)\b|\bstatus\b", t):
        out["command"] = "track_order"
    elif re.search(r"\b(my |the )?usual\b|\bsame as (last time|before)\b|\brepeat (my )?(last )?order\b|\bwahi\b", t):
        out["command"] = "usual"
    elif re.search(r"\b(empty|clear) (my |the )?cart\b", t):
        out["command"] = "clear_cart"
    elif re.search(r"\b(show|view|what'?s in) (my |the )?cart\b", t):
        out["command"] = "view_cart"
    elif SOMETHING_ELSE.search(t) and "edit" not in out and not re.search(r"\b(?:add|also)\b", t):
        out["command"] = "something_else"
    elif MENU.search(t) and not re.search(r"\b(?:order|get me|send me|i want|i'?ll have)\b", t):
        out["command"] = "show_menu"
    elif OTHER_PLACES.search(t) and "edit" not in out:
        out["command"] = "other_restaurants"

    if "edit" not in out and (m := re.search(r"\b(?:also add|add|also get|also order|aur(?: ek)?|plus)\s+(?:a |an |one |some |another |the |\d+ )?(.+?)\s*$", ts)):
        out["add_more"] = True
        out["add_phrase"] = re.sub(r"\b(?:too|also|as well|please|pls|to (?:my |the )?(?:cart|order)|bhi)\b", " ", m[1]).strip(" .!?")

    if m := re.search(rf"\bfor {NUM}(?: people| persons| of us)?\b", t):
        out["quantity"] = to_num(m[1])
    if (m := re.search(rf"\b({NUM[1:-1]}|do) (?:plates? (?:of )?|portions? (?:of )?|x )?((?:masala|mysore|rava|veg|butter|medu) )?([a-z]+)", t)) and dish_vocab and singular(m[3]) in dish_vocab:
        out["quantity"] = to_num(m[1])
    if out.get("quantity") and not 1 <= out["quantity"] <= 50:
        out.pop("quantity")

    m = (re.search(r"\b(?:under|below|less than|within|upto|up to|max|maximum|budget(?: of| is)?|not more than|no more than|andar)\s*(\d{2,5})\b", t)
         or re.search(r"\b(\d{2,5})\s*(?:ke andar|tak|or less|max)\b", t))
    if m:
        nxt = t[m.end():].strip().split(" ")[0]
        if not re.match(r"^(min|mins|minute|minutes)$", nxt):
            out["max_total"] = int(m[1]); sig("price")
    if m := (re.search(r"\b(?:in|within|under|less than|before)\s*(\d{1,3})\s*(?:min|mins|minutes|minute)\b", t) or re.search(r"\b(\d{1,3})\s*(?:min|mins|minutes)\b", t)):
        out["max_eta"] = int(m[1]); sig("eta")
    if re.search(r"\b(quick|fast|jaldi|asap|hurry)\b", t) and "max_eta" not in out:
        out["max_eta"] = 35; sig("eta")

    if re.search(r"\b(very|extra|super|really) (spicy|hot)\b|\bbahut teekha\b", t):
        out["min_spice"] = 4; sig("spice")
    elif re.search(r"\b(less|not|mild|kam|non)[- ]?(spicy|teekha|hot)\b|\bmild\b|\bbland\b", t):
        out["max_spice"] = 2; sig("spice")
    elif re.search(r"\bspicy\b|\bteekha\b|\btikha\b|\bmasaledar\b|\bhot and\b|\bfiery\b", t):
        out["min_spice"] = 3; sig("spice")
    if re.search(r"\blight\b|\bhalka\b|\bnot heavy\b", t):
        out["max_spice"] = min(out.get("max_spice", 5), 2); out["light"] = True; sig("light")
    if re.search(r"\bcheap(est)?\b|\bsasta\b|\bbudget\b|\baffordable\b", t):
        out["prefer_cheap"] = True; sig("cheap")

    if NEGATED_NONVEG.search(t):
        out["diet"] = "veg"
        t = NEGATED_NONVEG.sub(" ", t)
    elif re.search(r"\bnon[- ]?veg(etarian)?\b", t):
        out["diet"] = "nonveg"
    elif re.search(r"\bjain\b", t):
        out["diet"] = "jain"
    elif re.search(r"\beggetarian\b", t):
        out["diet"] = "eggetarian"
    elif re.search(r"\bvegetarian\b|\bveg only\b|\bpure veg\b|\bshakahari\b|\bveg\b", t):
        out["diet"] = "veg"
    if out.get("diet"):
        sig("diet")

    t_clean = t
    found = []
    for pat in (rf"\b(?:no|without|avoid|skip|minus|bina|not)\s+(?:any\s+)?{ALLERGEN_LIST}",
                rf"\b{ALLERGEN_WORD}[- ]free\b",
                rf"(?<!not )(?<!no )\ballerg(?:y|ies|ic)(?:\s+(?:hai|is|are|to|of|from|se|with))*:?\s+{ALLERGEN_LIST}",
                rf"\b{ALLERGEN_LIST}\s+(?:(?:se|ki|ka|ke|wali)\s+)?(?:(?:mujhe|bahut)\s+)?allerg(?:y|ies|ic)\b",
                rf"\b{ALLERGEN_WORD}\s+(?:nahi|nahin|mat)\b"):
        for mm in re.finditer(pat, t):
            found += re.findall(ALLERGEN_WORD, mm[0])
            t_clean = t_clean.replace(mm[0], " ")
    out["allergens"] = normalize_allergens(found)
    if out["allergens"]:
        sig("allergen")

    for rx in (EXCLUDE, EXCLUDE_HI):
        for mm in rx.finditer(t_clean):
            phrase = mm[1]
            hit = False
            for w in phrase.split():
                sw = singular(w)
                if dish_vocab and sw in dish_vocab and sw not in GENERIC:
                    out["exclude_words"].append(sw); hit = True
            for name, pat in CUISINES:
                if re.search(pat, " " + phrase + " "):
                    out["exclude_cuisines"].append(name); hit = True
            if hit:
                t_clean = t_clean.replace(mm[0], " ")
    out["exclude_words"] = list(dict.fromkeys(out["exclude_words"]))
    out["exclude_cuisines"] = list(dict.fromkeys(out["exclude_cuisines"]))
    if out["exclude_words"] or out["exclude_cuisines"]:
        sig("exclude")

    preps = r"(?:from|at|of|for)" if out.get("command") == "show_menu" else r"(?:from|at)"
    if m := re.search(rf"\b{preps}\s+([a-z0-9' ]+?)(?:\s*(?:,|\.|\?|$| whatever| anything| please| and | se\b| ka\b| ke\b))", t.rstrip() + " "):
        cand = re.sub(r"^the ", "", m[1].strip())
        if (cand and not re.match(r"^(the |a )?(menu|restaurant|there|home|office|it|them|this|that|this place|that place)$", cand)
                and not GENERIC_PLACE.search(cand) and re.search(r"\d|[a-z]{3,}", cand)):
            out["restaurant_name"] = cand
    if "restaurant_name" not in out and out.get("command") == "show_menu":
        if m := re.search(r"\b([a-z][a-z0-9' ]*?\d+)(?:'s| ka| ke)? menu\b", t):
            out["restaurant_name"] = re.sub(r"^(?:show (?:me )?|see |open |what'?s (?:on )?)?(?:the )?", "", m[1]).strip()
    if re.search(r"\b(whatever|anything) (they|you) (recommend|suggest)|\bchef'?s? special\b|\brecommend", t):
        out["wants_recommendation"] = True
    if out.get("restaurant_name"):
        sig("restaurant")
        t_clean = t_clean.replace(out["restaurant_name"], " ")

    t_cuisine = t_clean if (out["exclude_words"] or out["exclude_cuisines"]) else t
    for name, pat in CUISINES:
        if name in out["exclude_cuisines"]:
            continue
        if re.search(pat, t_cuisine):
            if name != "Biryani":
                out["cuisine"] = name
            break
    if dish_vocab:
        words = [singular(w) for w in re.split(r"[^a-z]+", t_clean.strip())]
        words = list(dict.fromkeys(w for w in words if len(w) > 2 and w in dish_vocab and w not in GENERIC))
        if words:
            out["dish_words"] = words; sig("dish")
    if out.get("cuisine"):
        sig("cuisine")
    if re.search(DESSERT_WORDS, t_cuisine) and "Desserts" not in out["exclude_cuisines"]:
        sig("dessert"); out["dessert"] = True
    return out


def is_actionable(p: dict) -> bool:
    """Enough to act on? Otherwise Genie asks one clarifying question."""
    return bool(p["signals"]) or bool(p.get("command"))
