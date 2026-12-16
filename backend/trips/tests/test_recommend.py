import pytest

from trips.recommend import explain, rank, summarize
from trips.risk import RiskLevel as L

H = 3600


def risk(**miles):
    names = {"low": L.LOW, "moderate": L.MODERATE, "high": L.HIGH, "severe": L.SEVERE,
             "no_travel": L.NO_TRAVEL}
    return summarize([(m, names[k]) for k, m in miles.items()])


def test_summary_counts_miles_and_weights_the_average():
    s = summarize([(10, L.LOW), (10, L.HIGH), (5, None)])
    assert s.miles_by_level[L.LOW] == 10 and s.miles_by_level[L.HIGH] == 10
    assert s.unknown_miles == 5
    assert s.avg_risk == pytest.approx(1.0)
    assert s.max_level == L.HIGH


def test_all_unknown_has_no_average():
    assert summarize([(10, None)]).avg_risk is None


def test_fewest_severe_miles_wins_over_time():
    options = [(risk(low=90, severe=10), 10 * H), (risk(low=95, severe=5), 20 * H)]
    assert rank(options) == [1, 0]


def test_no_travel_ranks_last_even_with_little_severe():
    options = [
        (risk(low=99, no_travel=1), 10 * H),
        (risk(low=50, severe=50), 30 * H),
    ]
    assert rank(options) == [1, 0]


def test_among_no_travel_routes_fewer_no_travel_miles_wins():
    options = [(risk(low=80, no_travel=20), H), (risk(low=95, no_travel=5), 2 * H)]
    assert rank(options) == [1, 0]


def test_high_miles_break_severe_ties():
    options = [(risk(low=70, high=30), H), (risk(low=80, high=20), 2 * H)]
    assert rank(options) == [1, 0]


def test_average_risk_breaks_high_ties():
    options = [(risk(low=50, moderate=50), H), (risk(low=90, moderate=10), 2 * H)]
    assert rank(options) == [1, 0]


def test_time_breaks_full_risk_ties():
    options = [(risk(low=100), 3 * H), (risk(low=100), 2 * H), (risk(low=100), 4 * H)]
    assert rank(options) == [1, 0, 2]


def test_float_noise_does_not_decide():
    options = [(risk(low=100, severe=10.0000001), H), (risk(low=100, severe=10.0), 2 * H)]
    assert rank(options) == [0, 1]


def test_explanation_names_the_decisive_criterion():
    text = explain([("Route B", risk(low=100, severe=5), 12 * H),
                    ("Route A", risk(low=100, severe=40), 10 * H)])
    assert "Fewer Severe-risk miles than Route A (5.0 mi vs 40.0 mi)" in text
    assert "Trade-off: 2 h 00 m longer than Route A" in text


def test_explanation_for_avoiding_no_travel():
    text = explain([("Route C", risk(low=100), 12 * H), ("Route A", risk(no_travel=3), 10 * H)])
    assert text.startswith("Avoids No Travel conditions (Route A has 3.0 mi)")


def test_explanation_when_time_decides():
    text = explain([("Route A", risk(low=10), H), ("Route B", risk(low=10), 2 * H)])
    assert text == "Same weather risk as Route B and faster (1 h 00 m vs 2 h 00 m)."
