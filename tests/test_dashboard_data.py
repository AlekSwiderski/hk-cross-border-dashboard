from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import requests

from dashboard_data import (
    filter_traffic,
    load_dashboard_data,
    prepare_traffic,
    weekday_direction_average,
)


ROOT = Path(__file__).parents[1]


def local_traffic() -> pd.DataFrame:
    raw = pd.read_csv(ROOT / "daily_passenger_traffic.csv", encoding="utf-8-sig")
    return prepare_traffic(raw)


def test_source_grain_and_reconciliation():
    traffic = local_traffic()

    assert len(traffic) == 54_436
    assert not traffic.duplicated(["Date", "Control Point", "Arrival / Departure"]).any()
    assert traffic["Arrival / Departure"].isin(["Arrival", "Departure"]).all()
    assert traffic[["Hong Kong Residents", "Mainland Visitors", "Other Visitors"]].sum(axis=1).eq(traffic["Total"]).all()


def test_control_points_have_modes_and_names_are_normalized():
    traffic = local_traffic()

    assert not traffic["Mode"].isna().any()
    assert "Macau Ferry Terminal" not in set(traffic["Control Point"])
    assert "Macao Ferry Terminal" in set(traffic["Control Point"])


def test_filters_apply_together():
    traffic = local_traffic()
    result = filter_traffic(
        traffic,
        pd.Timestamp("2025-12-01"),
        pd.Timestamp("2025-12-07"),
        direction="Arrival",
        mode="Rail",
        control_point="Lo Wu",
    )

    assert result["Date"].nunique() == 7
    assert set(result["Arrival / Departure"]) == {"Arrival"}
    assert set(result["Mode"]) == {"Rail"}
    assert set(result["Control Point"]) == {"Lo Wu"}


def test_weekday_average_uses_daily_totals_before_averaging():
    sample = pd.DataFrame(
        {
            "Date": pd.to_datetime(["2026-07-06", "2026-07-06", "2026-07-13", "2026-07-13"]),
            "Arrival / Departure": ["Arrival"] * 4,
            "Total": [100, 300, 200, 400],
        }
    )
    result = weekday_direction_average(sample)

    monday_average = result.loc[result["Weekday"].eq("Monday"), "Average movements"].iloc[0]
    assert monday_average == 500


def huanggang_sample() -> pd.DataFrame:
    return pd.DataFrame(
        [
            ["11-10-2026", "Lok Ma Chau", "Arrival", 10, 20, 30, 60],
            ["12-10-2026", "Huanggang", "Arrival", 30, 20, 10, 60],
            ["12-10-2026", "Lok Ma Chau Spur Line", "Departure", 100, 20, 30, 150],
        ],
        columns=[
            "Date", "Control Point", "Arrival / Departure",
            "Hong Kong Residents", "Mainland Visitors", "Other Visitors", "Total",
        ],
    )


def test_huanggang_is_road_and_historical_crossings_remain_distinct():
    traffic = prepare_traffic(huanggang_sample())
    assert traffic.set_index("Control Point")["Mode"].to_dict() == {
        "Lok Ma Chau": "Road",
        "Huanggang": "Road",
        "Lok Ma Chau Spur Line": "Rail",
    }
    road = filter_traffic(traffic, pd.Timestamp("2026-10-11"), pd.Timestamp("2026-10-12"), mode="Road")
    assert set(road["Control Point"]) == {"Huanggang", "Lok Ma Chau"}
    assert road["Total"].sum() == 120


def test_live_feed_with_huanggang_is_not_replaced_by_snapshot(monkeypatch):
    response = Mock()
    response.content = huanggang_sample().to_csv(index=False).encode("utf-8")
    monkeypatch.setattr("dashboard_data.requests.get", Mock(return_value=response))
    load_dashboard_data.clear()
    try:
        traffic, live = load_dashboard_data(ROOT)
        assert live
        assert set(traffic["Control Point"]) == {"Huanggang", "Lok Ma Chau", "Lok Ma Chau Spur Line"}
        assert traffic["Date"].max() == pd.Timestamp("2026-10-12")
    finally:
        load_dashboard_data.clear()


def test_request_failure_still_loads_bundled_snapshot(monkeypatch):
    monkeypatch.setattr("dashboard_data.requests.get", Mock(side_effect=requests.ConnectionError("offline")))
    load_dashboard_data.clear()
    try:
        traffic, live = load_dashboard_data(ROOT)
        assert not live
        pd.testing.assert_frame_equal(traffic, local_traffic())
    finally:
        load_dashboard_data.clear()
