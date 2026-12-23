"""Turn a feature and its value into a plain sentence.

Sentences state facts about the transaction. They do not say what is suspicious,
because the model may react to a value for reasons we would not guess.
"""

import math

WINDOWS = {"1h": "hour", "24h": "24 hours", "7d": "7 days"}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
CATEGORIES = {
    "entertainment": "entertainment",
    "food_dining": "food and dining",
    "gas_transport": "fuel and transport",
    "grocery_net": "groceries (online)",
    "grocery_pos": "groceries (in store)",
    "health_fitness": "health and fitness",
    "home": "home",
    "kids_pets": "children and pets",
    "misc_net": "other (online)",
    "misc_pos": "other (in store)",
    "personal_care": "personal care",
    "shopping_net": "shopping (online)",
    "shopping_pos": "shopping (in store)",
    "travel": "travel",
}


TITLES = {
    "log_amt": "Amount",
    "category": "Purchase type",
    "hour": "Hour of day",
    "weekday": "Day of week",
    "distance_km": "Distance from home",
    "seconds_since_last": "Time since last transaction",
    "amt_vs_average": "Amount against card's average",
    "score": "Fraud score",
    **{f"count_{w}": f"Transactions in the last {t}" for w, t in WINDOWS.items()},
    **{f"spend_{w}": f"Spending in the last {t}" for w, t in WINDOWS.items()},
}


def title(feature: str) -> str:
    """A short name for charts."""
    return TITLES[feature]


def category_name(category: str) -> str:
    return CATEGORIES.get(category, category)


def duration(seconds: float) -> str:
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        if seconds >= size or size == 1:
            amount = round(seconds / size, 1)
            return f"{amount:g} {unit}{'' if amount == 1 else 's'}"


def describe(feature: str, value) -> str:
    """`value` is the model's input, or None when the card had no history."""
    kind, _, window = feature.rpartition("_")
    if feature == "log_amt":
        return f"Amount of {math.expm1(value):,.2f}"
    if feature == "category":
        return f"Purchase type: {category_name(value)}"
    if feature == "hour":
        return f"Made between {int(value):02d}:00 and {int(value):02d}:59"
    if feature == "weekday":
        return f"Made on a {DAYS[int(value)]}"
    if feature == "distance_km":
        return f"{value:,.0f} km from the card holder's home"
    if kind == "count":
        number = "No" if value == 0 else f"{int(value):,}"
        noun = "transaction" if value == 1 else "transactions"
        return f"{number} other {noun} on this card in the previous {WINDOWS[window]}"
    if kind == "spend":
        amount = "Nothing" if value == 0 else f"{value:,.2f}"
        return f"{amount} spent on this card in the previous {WINDOWS[window]}"
    if feature == "seconds_since_last":
        if value is None:
            return "First transaction seen on this card"
        return f"{duration(value)} since this card's previous transaction"
    if feature == "amt_vs_average":
        if value is None:
            return "No earlier transactions on this card to compare the amount with"
        return f"{value:,.1f} times this card's average amount"
    raise ValueError(f"no wording for feature {feature!r}")
