import sys

import pandas as pd
import pytest

from training import explore


def test_fraud_by_month_by_hand():
    df = pd.DataFrame(
        {"t": ["2020-01-01", "2020-01-31", "2020-02-01"], "y": [1, 0, 0]}
    )
    out = explore.fraud_by_month(df, "t", "y")
    assert list(out.index) == ["2020-01", "2020-02"]
    assert list(out.rows) == [2, 1]
    assert list(out.fraud_rate) == pytest.approx([0.5, 0.0])


def test_report_does_not_print_cell_values(tmp_path, monkeypatch, capsys):
    path = tmp_path / "x.csv"
    pd.DataFrame({"name": ["Zebedee"], "card": [4111222233334444]}).to_csv(path, index=False)
    monkeypatch.setattr(sys, "argv", ["explore", str(path)])
    explore.main()
    out = capsys.readouterr().out
    assert "name" in out and "1 rows" in out
    assert "Zebedee" not in out and "4111222233334444" not in out
