"""Load starting card histories into Redis, so known cards do not look new.

    python -m streaming.seed --start 2013-06-22
"""

import argparse

from redis import Redis

from streaming.config import redis_url
from streaming.replay import histories_before, load_replay, to_seconds
from streaming.state import RedisStore


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True, help="replay start date (UTC), as in unix_time")
    parser.add_argument("--reset", action="store_true", help="delete all existing card state first")
    args = parser.parse_args()

    client = Redis.from_url(redis_url())
    if args.reset:
        client.flushdb()
    elif client.dbsize():
        raise SystemExit("Redis already holds state. Use --reset to replace it.")
    histories = histories_before(load_replay(), to_seconds(args.start))
    RedisStore(client).save(histories, [])
    print(f"seeded {len(histories)} cards with history before {args.start}")


if __name__ == "__main__":
    main()
