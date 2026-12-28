from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import requests
from streamlit.testing.v1 import AppTest

from dashboard_data import load_dashboard_data


ROOT = Path(__file__).parents[1]


def test_app_uses_live_feed_and_handles_zero_movements(monkeypatch):
    sample = pd.DataFrame(
        [
            ["11-10-2026", "Lok Ma Chau", "Arrival", 10, 20, 30, 60],
            ["12-10-2026", "Huanggang", "Arrival", 30, 20, 10, 60],
            ["12-10-2026", "Sha Tau Kok", "Departure", 0, 0, 0, 0],
        ],
        columns=[
            "Date", "Control Point", "Arrival / Departure",
            "Hong Kong Residents", "Mainland Visitors", "Other Visitors", "Total",
        ],
    )
    response = Mock()
    response.content = sample.to_csv(index=False).encode("utf-8")
    monkeypatch.setattr("dashboard_data.requests.get", Mock(return_value=response))
    load_dashboard_data.clear()
    try:
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=20)
        assert not app.exception
        assert not app.warning
        assert any("Official daily feed · data through 12 Oct 2026" in item.value for item in app.markdown)
        assert "Huanggang" in app.selectbox[2].options
        app.selectbox[2].select("Sha Tau Kok").run(timeout=20)
        assert not app.exception
        assert app.metric[0].value == "0"
    finally:
        load_dashboard_data.clear()


def test_app_explicitly_warns_when_using_snapshot(monkeypatch):
    monkeypatch.setattr("dashboard_data.requests.get", Mock(side_effect=requests.ConnectionError("offline")))
    load_dashboard_data.clear()
    try:
        app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=20)
        assert not app.exception
        assert any("Repository snapshot" in item.value for item in app.markdown)
        assert any("Showing the bundled snapshot" in item.value for item in app.warning)
    finally:
        load_dashboard_data.clear()
