"""The public demo: same answers as the server, and nothing private in its files."""

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

from api import examples, files
from demo.browser import answer, load

SAVED = Path("demo/saved")


def read(name):
    return json.loads((SAVED / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def scorer():
    return load(str(SAVED))


def test_examples_match_the_server(scorer):
    expected = read("expected.json")["try"]
    assert len(expected) == len(examples.EXAMPLES)
    for example, want in zip(examples.EXAMPLES, expected):
        status, body = answer(scorer, "try", {}, json.dumps(example["input"]).encode())
        got = json.loads(body)
        assert status == 200 and got["flagged"] == want["flagged"]
        assert got["score"] == pytest.approx(want["score"], abs=1e-6)
        got_effects = {e["feature"]: e["effect"] for e in got["effects"]}
        want_effects = {e["feature"]: e["effect"] for e in want["effects"]}
        assert got_effects == pytest.approx(want_effects, abs=2e-4)


@pytest.mark.parametrize("file_format", files.FORMATS)
def test_files_match_the_server(scorer, file_format):
    _, sample = answer(scorer, "sample", {"format": file_format}, b"")
    status, body = answer(scorer, "check", {"format": file_format}, sample)
    got, want = json.loads(body)["rows"], read("expected.json")["check"]["rows"]
    assert status == 200
    assert [r["reasons"] for r in got] == [r["reasons"] for r in want]
    np.testing.assert_allclose([r["score"] for r in got], [r["score"] for r in want], atol=1e-6)
    assert answer(scorer, "check", {"format": file_format}, b"\xff")[0] == 422


def test_saved_examples_are_the_current_ones():
    assert read("snapshot.json")["examples"] == examples.EXAMPLES


def test_saved_week_has_no_full_card_ids_or_reviews():
    text = (SAVED / "snapshot.json").read_text(encoding="utf-8")
    alerts = json.loads(text)["alerts"]
    transactions = {a["trans_num"] for a in alerts}
    transactions |= {t["trans_num"] for a in alerts for t in a["activity"]}
    assert set(re.findall(r"\b[0-9a-f]{32}\b", text)) <= transactions
    assert all(len(a["card"]) == 8 for a in alerts)
    assert not re.search(r"(?<![\w.])\d{13,19}(?![\w.])", text)  # a raw card number
    assert all(a["verdict"] is None and a["reviews"] == [] for a in alerts)


def test_bundle_holds_only_what_the_browser_needs(monkeypatch, tmp_path):
    from demo import bundle

    monkeypatch.setattr(bundle, "OUT", tmp_path / "demo")
    bundle.main()
    with zipfile.ZipFile(tmp_path / "demo" / "python.zip") as archive:
        archive.extractall(tmp_path / "app")
        ours = [n for n in archive.namelist() if not n.startswith(("openpyxl", "et_xmlfile"))]
    assert set(ours) == set(bundle.CODE)
    # Pyodide has none of these, so the demo must start without them.
    code = """
import sys
for name in ("shap", "sklearn", "redis", "psycopg", "fastapi", "dotenv", "mlflow", "confluent_kafka"):
    sys.modules[name] = None
sys.path.insert(0, sys.argv[1])
import demo.browser
assert demo.browser.__file__.startswith(sys.argv[1]), demo.browser.__file__
"""
    subprocess.run([sys.executable, "-c", code, str(tmp_path / "app")], cwd=tmp_path, check=True)
