"""History of one card, and the features read from it.

Training replays transactions through this class and serving will use the same
class, so both calculate features identically. For each transaction, call
`features` first and `update` second, so it never counts itself.
"""

from collections import deque

HOUR = 3600
DAY = 24 * HOUR
WINDOWS = {"1h": HOUR, "24h": DAY, "7d": 7 * DAY}
LONGEST = max(WINDOWS.values())

HISTORY_FEATURES = [
    *(f"{kind}_{name}" for name in WINDOWS for kind in ("count", "spend")),
    "seconds_since_last",
    "amt_vs_average",
]


def to_cents(amount: float) -> int:
    """Whole cents add up exactly, so totals do not depend on the order added."""
    return round(amount * 100)


class CardHistory:
    def __init__(self):
        self.recent = deque()  # (time, cents), last 7 days only
        self.count = 0  # lifetime totals, for the average
        self.cents = 0
        self.last_time = None  # latest time seen
        self.previous_time = None  # latest time before last_time

    def features(self, time: int, amount: float) -> dict:
        """Describe the card using only transactions strictly before `time`.

        A window includes a transaction exactly as old as its length. Missing
        history gives None, not 0: "no average yet" is not "an average of 0".
        """
        self._check_order(time)
        out = {}
        for name, length in WINDOWS.items():
            cents = [c for t, c in self.recent if time - length <= t < time]
            out[f"count_{name}"] = len(cents)
            out[f"spend_{name}"] = sum(cents) / 100

        # Leave out transactions from this same second: we cannot tell which came first.
        same_second = [c for t, c in self.recent if t == time]
        count = self.count - len(same_second)
        cents = self.cents - sum(same_second)
        last = self.previous_time if self.last_time == time else self.last_time

        out["seconds_since_last"] = None if last is None else time - last
        out["amt_vs_average"] = to_cents(amount) * count / cents if cents else None
        return out

    def update(self, time: int, amount: float) -> None:
        """Add a transaction to the history."""
        self._check_order(time)
        while self.recent and self.recent[0][0] < time - LONGEST:
            self.recent.popleft()
        cents = to_cents(amount)
        self.recent.append((time, cents))
        self.count += 1
        self.cents += cents
        if time != self.last_time:
            self.previous_time, self.last_time = self.last_time, time

    def to_dict(self) -> dict:
        """Everything needed to continue this history later, as plain values."""
        return {
            "recent": [list(item) for item in self.recent],
            "count": self.count,
            "cents": self.cents,
            "last_time": self.last_time,
            "previous_time": self.previous_time,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CardHistory":
        history = cls()
        history.recent = deque((time, cents) for time, cents in data["recent"])
        history.count = data["count"]
        history.cents = data["cents"]
        history.last_time = data["last_time"]
        history.previous_time = data["previous_time"]
        return history

    def _check_order(self, time: int) -> None:
        if self.last_time is not None and time < self.last_time:
            raise ValueError("transactions must arrive in time order")
