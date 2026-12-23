import pytest

from features.card import hash_card, load_key

KEY = b"k" * 32


def test_hash_is_stable_and_depends_on_card_and_key():
    a = hash_card("4111222233334444", KEY)
    assert a == hash_card("4111222233334444", KEY)
    assert a != hash_card("4111222233334445", KEY)
    assert a != hash_card("4111222233334444", b"j" * 32)
    assert len(a) == 32 and "4111222233334444" not in a


def test_key_is_read_from_env_file(monkeypatch, tmp_path):
    monkeypatch.delenv("CARD_HASH_KEY")
    env = tmp_path / ".env"
    env.write_text("CARD_HASH_KEY=" + "a" * 40)
    assert load_key(str(env)) == b"a" * 40


@pytest.mark.parametrize("content", ["", "CARD_HASH_KEY=", "CARD_HASH_KEY=short"])
def test_missing_or_short_key_is_a_clear_error(monkeypatch, tmp_path, content):
    monkeypatch.delenv("CARD_HASH_KEY")
    env = tmp_path / ".env"
    env.write_text(content)
    with pytest.raises(RuntimeError, match="CARD_HASH_KEY"):
        load_key(str(env))
