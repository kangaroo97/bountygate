import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bountygate import agent, tools
from bountygate.samples import SAMPLES


def test_blockers_detected():
    r = tools.check_eligibility("Desktop app required. Credit card required.")
    assert not r["eligible_hard"]
    assert "desktop required" in r["blockers"]
    assert "card required" in r["blockers"]


def test_clean_competition_eligible():
    r = tools.check_eligibility(SAMPLES[0][1])
    assert r["eligible_hard"]
    assert "AI use allowed" in r["signals"]


def test_indonesia_excluded():
    r = tools.check_eligibility("Indonesia is not eligible for this program.")
    assert "Indonesia excluded" in r["blockers"]


def test_android_version_blocker():
    r = tools.check_eligibility("Requires Android 17 or higher.")
    assert any("Android" in b for b in r["blockers"])


def test_prize_parsing():
    r = tools.parse_prize("Three winners: $1000 USD each, pool $3,000, top $5k")
    assert 1000 in r["amounts_usd"] and 3000 in r["amounts_usd"]
    assert r["max_usd"] == 5000


def test_prize_none():
    assert tools.parse_prize("no money mentioned")["max_usd"] is None


def test_deadline_future_and_past():
    now = datetime(2026, 12, 26, tzinfo=timezone.utc)
    assert tools.parse_deadline("ends 2026-12-31", now)["days_left"] == 5
    assert tools.parse_deadline("ended 2026-12-01", now)["days_left"] < 0
    assert tools.parse_deadline("no date", now)["deadline"] is None


def test_risk_verdicts():
    blocked = tools.risk_score(
        {"blockers": ["desktop required"], "signals": []},
        {"amounts_usd": [50]}, {"days_left": 10})
    assert blocked["verdict"] == "NO-GO"
    clean = tools.risk_score(
        {"blockers": [], "signals": ["free entry stated"]},
        {"amounts_usd": [1000]}, {"days_left": 10})
    assert clean["verdict"] == "GO" and clean["risk_score"] == 0


def test_salient_excerpt_caps_and_keeps_signal():
    text = SAMPLES[2][1]
    ex = agent.salient_excerpt(text)
    assert len(ex) <= agent.MAX_INPUT_CHARS
    assert "Prize pool" in ex or "worldwide" in ex


def test_salient_excerpt_short_passthrough():
    assert agent.salient_excerpt("short text") == "short text"


def test_fixed_parser():
    assert agent._parse_fixed('{"verdict": "GO", "one_line_reason": "x"}')
    assert agent._parse_fixed("no json here") is None
    assert agent._parse_fixed('{"verdict": "MAYBE"}') is None


def test_buggy_parser_rejects_free_text():
    assert agent._parse_buggy("Verdict: GO, looks fine") is None
    assert agent._parse_buggy("VERDICT::GO::") == {"verdict": "GO"}


def test_negated_blockers_do_not_trip():
    r = tools.check_eligibility(
        "Open worldwide, free to enter, no deposit required, "
        "no credit card required to join.")
    assert r["eligible_hard"], r


def test_real_blocker_after_negated_clause_still_trips():
    r = tools.check_eligibility(
        "No entry fee. A minimum deposit of $100 is required to trade.")
    assert "deposit required" in r["blockers"]


def test_negation_across_line_break():
    # Regression: sample 3 wraps "no\ndeposit required" across lines.
    r = tools.check_eligibility(SAMPLES[2][1])
    assert "deposit required" not in r["blockers"], r
