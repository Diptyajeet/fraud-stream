"""The transaction message: what it contains, and what makes one invalid.

The fraud label is never sent: a live system would not know it yet.
"""

import json
import math
import re
from typing import NamedTuple

HASHED_CARD = re.compile(r"[0-9a-f]{32}")


class BadMessage(ValueError):
    """The message can never be processed, so retrying is pointless."""


class Transaction(NamedTuple):
    trans_num: str
    unix_time: int
    card: str  # hashed
    category: str
    amt: float


def encode(tx: Transaction) -> bytes:
    return json.dumps(tx._asdict()).encode()


def decode(raw: bytes | None) -> Transaction:
    """Return a valid transaction or raise BadMessage with the reason."""
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        raise BadMessage("not valid JSON") from None
    if not isinstance(data, dict):
        raise BadMessage("not a JSON object")
    missing = [f for f in Transaction._fields if f not in data]
    if missing:
        raise BadMessage(f"missing fields: {', '.join(missing)}")

    return check(Transaction(*(data[f] for f in Transaction._fields)))


def check(tx: Transaction) -> Transaction:
    """Return the transaction, or raise BadMessage naming the first bad field."""
    if not (isinstance(tx.trans_num, str) and 0 < len(tx.trans_num) <= 64):
        raise BadMessage("trans_num must be text of 1 to 64 characters")
    if type(tx.unix_time) is not int or not 0 <= tx.unix_time < 2**40:
        raise BadMessage("unix_time must be whole seconds")
    if not (isinstance(tx.card, str) and HASHED_CARD.fullmatch(tx.card)):
        # Never repeat the value: it could be a real card number.
        raise BadMessage("card must be a 32-character hash")
    if not (isinstance(tx.category, str) and 0 < len(tx.category) <= 64):
        raise BadMessage("category must be text of 1 to 64 characters")
    if type(tx.amt) not in (int, float) or not math.isfinite(tx.amt) or not 0 < tx.amt < 1e9:
        raise BadMessage("amt must be a positive number")
    return tx._replace(amt=float(tx.amt))
