"""Made-up transactions for the Try it page. The real model scores every one."""

from datetime import UTC, datetime, timedelta

from features.history import CardHistory

MONDAY = datetime(2013, 7, 1, tzinfo=UTC)  # inside the period the model knows
WEEKS = 8

# usual/per_week describe the card's normal use. recent_* is a burst just before.
USUAL = {"usual_amount": 70.0, "per_week": 12, "recent_count": 0, "recent_amount": 50.0, "recent_hours": 6}
EXAMPLES = [
    {
        "id": "groceries", "title": "Weekly groceries",
        "story": "A familiar amount, in a shop, on a Saturday morning.",
        "input": {**USUAL, "amount": 82.40, "category": "grocery_pos", "weekday": 5, "hour": 11},
    },
    {
        "id": "fuel", "title": "Filling the car",
        "story": "A normal fuel stop on the way to work.",
        "input": {**USUAL, "amount": 58.10, "category": "gas_transport", "weekday": 1, "hour": 8},
    },
    {
        "id": "splurge", "title": "Late-night online splurge",
        "story": "Far more than this card usually spends, online, just before midnight.",
        "input": {**USUAL, "amount": 980.0, "category": "shopping_net", "weekday": 4, "hour": 23},
    },
    {
        "id": "burst", "title": "Sudden burst of spending",
        "story": "Six large purchases in a few hours, then another one at night.",
        "input": {
            **USUAL, "amount": 315.0, "category": "grocery_pos", "weekday": 2, "hour": 2,
            "recent_count": 6, "recent_amount": 320.0,
        },
    },
    {
        "id": "planned", "title": "Big daytime purchase",
        "story": "The same large amount as the splurge, but for the home, in the afternoon.",
        "input": {**USUAL, "amount": 980.0, "category": "home", "weekday": 5, "hour": 14},
    },
    {
        "id": "new-card", "title": "Brand-new card",
        "story": "A small purchase on a card with no history at all.",
        "input": {**USUAL, "amount": 24.90, "category": "food_dining", "weekday": 3, "hour": 13, "per_week": 0},
    },
]


def build_history(when: int, card: dict) -> CardHistory:
    """An evenly spaced past for the described card, all before `when`."""
    burst = timedelta(hours=card["recent_hours"]).total_seconds()
    normal = int(WEEKS * card["per_week"])
    length = WEEKS * 7 * 86400
    past = [(when - burst - length + length * i / normal, card["usual_amount"]) for i in range(normal)]
    count = card["recent_count"]
    past += [(when - burst + burst * i / count, card["recent_amount"]) for i in range(count)]
    history = CardHistory()
    for time, amount in past:
        history.update(int(time), amount)
    return history


def to_time(weekday: int, hour: int) -> int:
    return int((MONDAY + timedelta(days=weekday, hours=hour)).timestamp())


def sample_rows() -> list[dict]:
    """A small file to try: one steady card, and one that changes suddenly."""
    rows = []
    shops = ["grocery_pos", "gas_transport", "food_dining", "home"]
    for card, amount in (("card-A", 45.0), ("card-B", 60.0)):
        for i in range(28):
            when = MONDAY + timedelta(days=i // 2, hours=9 + 8 * (i % 2), minutes=i)
            rows.append((when, card, shops[i % 4], round(amount + (i * 7) % 23, 2)))
    night = MONDAY + timedelta(days=14, hours=22)
    for i, (category, amount) in enumerate(
        [("shopping_net", 899.0), ("shopping_net", 1040.5), ("misc_net", 760.25)]
    ):
        rows.append((night + timedelta(minutes=25 * i), "card-B", category, amount))
    rows.append((night + timedelta(minutes=5), "card-A", "food_dining", 38.0))
    return [
        {"time": f"{when:%Y-%m-%d %H:%M:%S}", "card": card, "category": category, "amount": amount}
        for when, card, category, amount in sorted(rows)
    ]
