"""BountyGate tools: deterministic eligibility checks for a phone-only
Indonesian bounty hunter. Pure functions, no network, fully unit-tested."""
import re
from datetime import datetime, timezone

# Signals that disqualify an opportunity for this user profile.
HARD_BLOCKERS = [
    (r"\bUS residents? only\b|\bonly (?:open to|for) (?:US|U\.S\.)", "US-only eligibility"),
    (r"\bdesktop (?:app|application|computer) required\b|\bWindows or macOS required\b",
     "desktop required"),
    (r"\bscreen[- ]shar(?:e|ing) (?:interview|required)\b", "screen-share interview"),
    (r"\bcredit card required\b|\bcard required to (?:start|register|join)\b", "card required"),
    (r"\bdeposit (?:required|at least|minimum)\b|\bminimum deposit\b", "deposit required"),
    (r"\bbachelor'?s degree required\b|\bdegree required\b", "degree required"),
    (r"\bIndonesia (?:is )?(?:not eligible|excluded|ineligible)\b", "Indonesia excluded"),
    (r"\bAndroid 1[6-9](?:\+| or higher| or above)\b", "Android version above user's phone"),
]

SOFT_SIGNALS = [
    (r"\bno purchase necessary\b|\bfree to enter\b|\bno entry fee\b", "free entry stated"),
    (r"\bopen worldwide\b|\bworldwide\b|\bany country\b", "worldwide stated"),
    (r"\bmobile\b|\bsmartphone\b|\bphone\b", "mobile mentioned"),
    (r"\bAI (?:is )?allowed\b|\bAI tools? (?:are )?allowed\b", "AI use allowed"),
    (r"\bAI[- ]generated (?:content )?(?:is )?(?:not accepted|prohibited|banned)\b",
     "AI content banned"),
    (r"\bpayout (?:method )?(?:not stated|unspecified)\b", "payout method unstated"),
]


def check_eligibility(text: str) -> dict:
    """Return hard blockers and soft signals found in competition text.

    Negation guard: "no deposit required" / "no card required" must not
    trip the deposit/card blockers. A blocker match preceded within the
    same clause by no/not/never/without is skipped.
    """
    blockers, signals = [], []
    for pattern, label in HARD_BLOCKERS:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            # Negation immediately before the match ("no deposit required",
            # possibly across a line break) cancels this occurrence.
            prefix = text[max(0, m.start() - 60):m.start()]
            if re.search(r"\b(no|not|never|without)\s+(?:\w+\s+){0,2}$",
                         prefix, re.IGNORECASE):
                continue
            blockers.append(label)
            break
    for pattern, label in SOFT_SIGNALS:
        if re.search(pattern, text, re.IGNORECASE):
            signals.append(label)
    return {"blockers": blockers, "signals": signals,
            "eligible_hard": not blockers}


def parse_prize(text: str) -> dict:
    """Extract USD prize amounts. Returns sorted unique amounts and max."""
    amounts = set()
    for m in re.finditer(r"\$\s?([\d,]+(?:\.\d+)?)\s?(k|K|million|M)?\b", text):
        value = float(m.group(1).replace(",", ""))
        suffix = (m.group(2) or "").lower()
        if suffix == "k":
            value *= 1_000
        elif suffix in ("m", "million"):
            value *= 1_000_000
        if value >= 1:
            amounts.add(value)
    for m in re.finditer(r"USD\s?([\d,]+)", text):
        amounts.add(float(m.group(1).replace(",", "")))
    ordered = sorted(amounts)
    return {"amounts_usd": ordered, "max_usd": ordered[-1] if ordered else None,
            "total_mentioned_usd": sum(ordered) if ordered else None}


def parse_deadline(text: str, now: datetime | None = None) -> dict:
    """Find ISO dates (YYYY-MM-DD) and report the latest as candidate deadline."""
    now = now or datetime.now(timezone.utc)
    dates = []
    for m in re.finditer(r"\b(20\d{2})-(\d{2})-(\d{2})\b", text):
        try:
            dates.append(datetime(int(m.group(1)), int(m.group(2)),
                                  int(m.group(3)), tzinfo=timezone.utc))
        except ValueError:
            continue
    if not dates:
        return {"deadline": None, "days_left": None}
    deadline = max(dates)
    # Ceil to whole days: a deadline tomorrow is 1 day left, not 0.
    import math
    return {"deadline": deadline.date().isoformat(),
            "days_left": math.ceil((deadline - now).total_seconds() / 86400)}


def risk_score(eligibility: dict, prize: dict, deadline: dict) -> dict:
    """0-100 risk: higher is worse. Transparent additive model."""
    score, reasons = 0, []
    score += 40 * len(eligibility["blockers"])
    if eligibility["blockers"]:
        reasons.append(f"{len(eligibility['blockers'])} hard blocker(s)")
    if "AI content banned" in eligibility["signals"]:
        score += 25; reasons.append("AI content banned")
    if "payout method unstated" in eligibility["signals"]:
        score += 10; reasons.append("payout method unstated")
    if deadline["days_left"] is None:
        score += 10; reasons.append("no deadline found")
    elif deadline["days_left"] < 0:
        score += 50; reasons.append("deadline passed")
    elif deadline["days_left"] <= 2:
        score += 15; reasons.append("deadline within 2 days")
    if not prize["amounts_usd"]:
        score += 15; reasons.append("no USD prize found")
    score = min(score, 100)
    verdict = "NO-GO" if eligibility["blockers"] or score >= 50 else (
        "CONDITIONAL" if score >= 20 else "GO")
    return {"risk_score": score, "verdict": verdict, "reasons": reasons}
