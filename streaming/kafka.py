"""Kafka topics, consumers and producers with the safety settings we rely on."""

from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

from streaming.config import kafka_prefix, kafka_servers

TRANSACTIONS = kafka_prefix() + "transactions"
SCORED = kafka_prefix() + "scored"
DEAD_LETTER = kafka_prefix() + "transactions.dead-letter"
PARTITIONS = {TRANSACTIONS: 3, SCORED: 3, DEAD_LETTER: 1}


def ensure_topics() -> None:
    admin = AdminClient({"bootstrap.servers": kafka_servers()})
    topics = [NewTopic(name, n, replication_factor=1) for name, n in PARTITIONS.items()]
    for future in admin.create_topics(topics).values():
        try:
            future.result(timeout=30)
        except KafkaException as error:
            if error.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise


def make_consumer(group: str) -> Consumer:
    return Consumer(
        {
            "bootstrap.servers": kafka_servers(),
            "group.id": kafka_prefix() + group,
            "auto.offset.reset": "earliest",
            # We save the position ourselves, only after the work is done.
            "enable.auto.commit": False,
            # After a crash, wait 10 s (not 45) before a new consumer takes over.
            "session.timeout.ms": 10_000,
        }
    )


class ReliableProducer:
    """Sends messages, and `flush` raises unless Kafka confirmed every one."""

    def __init__(self):
        self._errors = []
        self._producer = Producer(
            {
                "bootstrap.servers": kafka_servers(),
                "enable.idempotence": True,  # internal retries keep order, no copies
                "linger.ms": 5,
            }
        )

    def send(self, topic: str, key, value: bytes, headers=None) -> None:
        while True:
            try:
                self._producer.produce(
                    topic, key=key, value=value, headers=headers, on_delivery=self._delivered
                )
                break
            except BufferError:  # local queue is full: let it drain
                self._producer.poll(0.1)
        self._producer.poll(0)

    def flush(self) -> None:
        waiting = self._producer.flush(30)
        if waiting or self._errors:
            raise RuntimeError(f"Kafka did not confirm: {waiting} waiting, {self._errors[:3]}")

    def _delivered(self, error, _message) -> None:
        if error is not None:
            self._errors.append(str(error))


def read_batch(consumer: Consumer, size: int, wait: float) -> list:
    messages = consumer.consume(size, timeout=wait)
    for message in messages:
        if message.error():
            raise KafkaException(message.error())
    return messages
