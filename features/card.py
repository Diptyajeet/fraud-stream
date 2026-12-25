"""Replace card numbers with a keyed hash before they go anywhere else.

A plain hash is not enough: card numbers are short enough to hash every
possibility and look the answer up. HMAC needs the secret key as well.
"""

import hashlib
import hmac
import os

KEY_NAME = "CARD_HASH_KEY"


def load_key(env_file: str = ".env") -> bytes:
    """Read the key from the environment, or else from the .env file."""
    key = os.environ.get(KEY_NAME)
    if not key:
        from dotenv import dotenv_values

        key = dotenv_values(env_file).get(KEY_NAME) or ""
    if len(key) < 32:
        raise RuntimeError(
            f"{KEY_NAME} is missing or shorter than 32 characters: see .env.example"
        )
    return key.encode()


def hash_card(card_number: str, key: bytes) -> str:
    """128-bit hex id: the same card and key always give the same id."""
    return hmac.new(key, card_number.encode(), hashlib.sha256).hexdigest()[:32]
