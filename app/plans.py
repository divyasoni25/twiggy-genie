"""Meal planner: dishes from one restaurant for a number of people within a total budget."""
import re

from .errors import TwiggyError
from .guardrails import check_dish


def base_name(dish: dict) -> str:
    return re.sub(r"\s*\(.*\)$", "", dish["name"])


def plan_meal(commerce, user: dict, people, budget, cuisine: str | None = None) -> dict:
    """Up to three plans: one dish per person, as varied and well rated as the budget allows."""
    try:
        people, budget = int(people), int(budget)
    except (TypeError, ValueError):
        raise TwiggyError("INVALID_INPUT", "Give the number of people and the total budget")
    if not 1 <= people <= 20:
        raise TwiggyError("INVALID_INPUT", "Plan for 1 to 20 people")
    if budget < 1:
        raise TwiggyError("INVALID_INPUT", "Give a total budget in rupees")
    plans = []
    for r in commerce.restaurants.values():
        if r["city"] != user["city"] or (r["cuisine"] != cuisine if cuisine else r["cuisine"] == "Desserts"):
            continue
        pub = commerce.restaurant_public(r, user)
        if not pub["is_open"] or not pub["delivers_to_you"]:
            continue
        best: dict[str, dict] = {}
        for d in commerce.menus[r["id"]]:
            if d["price"] * people <= budget and check_dish(user, d)["allowed"]:
                name = base_name(d)
                if name not in best or d["rating"] > best[name]["rating"]:
                    best[name] = d
        picks = sorted(best.values(), key=lambda d: (-d["rating"], d["price"]))[:min(people, 4)]
        if not picks:
            continue
        items = [{**commerce.dish_public(d, user, pub["travel_minutes"]), "quantity": people // len(picks) + (i < people % len(picks))} for i, d in enumerate(picks)]
        total = sum(i["price"] * i["quantity"] for i in items)
        plans.append({"restaurant": pub, "items": items, "total": total, "per_person": round(total / people),
                      "eta_minutes": max(i["eta_minutes"] for i in items),
                      "score": sum(i["rating"] for i in items) / len(items) + .15 * len(items) + .3 * r["rating"]})
    plans.sort(key=lambda p: -p.pop("score"))
    return {"people": people, "budget": budget, "plans": plans[:3]}
