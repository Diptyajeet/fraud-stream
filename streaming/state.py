"""Card histories and finished results in Redis."""

import json

from redis import Redis

from features.history import CardHistory

# How long a repeat is recognised. PostgreSQL's primary key never forgets.
REMEMBER_SECONDS = 7 * 24 * 3600


class RedisStore:
    def __init__(self, client: Redis):
        self.client = client

    def load(self, cards: list[str], ids: list[str]) -> tuple[dict, dict]:
        """Return known histories by card, and finished results by transaction id."""
        histories = self._get("card:", cards)
        return (
            {card: CardHistory.from_dict(data) for card, data in histories.items()},
            self._get("done:", ids),
        )

    def save(self, histories: dict[str, CardHistory], results: list[dict]) -> None:
        """Store histories and results together: Redis applies all of it or none.

        This is what makes a repeat safe. If a history could be saved without its
        result, the repeated transaction would be counted twice.
        """
        with self.client.pipeline(transaction=True) as pipe:
            for card, history in histories.items():
                pipe.set(f"card:{card}", json.dumps(history.to_dict()))
            for result in results:
                pipe.set(f"done:{result['trans_num']}", json.dumps(result), ex=REMEMBER_SECONDS)
            pipe.execute()

    def _get(self, prefix: str, names: list[str]) -> dict:
        names = list(dict.fromkeys(names))
        if not names:
            return {}
        values = self.client.mget([prefix + name for name in names])
        return {n: json.loads(v) for n, v in zip(names, values) if v is not None}
