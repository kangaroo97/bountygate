"""BountyGate agent: triage a competition for a phone-only Indonesian
bounty hunter, traced with Sentry Agent Tracing (manual GenAI spans).

Modes:
  fixed (default): salient-section truncation, structured JSON ask,
                   max 2 model attempts, tool results computed once.
  buggy:           reproduction of v1 behaviour for the trace comparison:
                   full text resent on every attempt, free-text ask whose
                   answer the strict parser usually rejects, up to 8
                   attempts. Kept behind a flag so the before/after trace
                   pair is reproducible, never used for real triage.
"""
import json
import os
import re
import time
import uuid

import sentry_sdk

from . import model, tools

AGENT_NAME = "BountyGate"
MAX_INPUT_CHARS = 6_000
SALIENT_KEYWORDS = ("eligib", "prize", "deadline", "indonesia", "worldwide",
                    "deposit", "card", "desktop", "degree", "payout", "ai ",
                    "rules", "winner", "usd", "$")


def init_sentry() -> bool:
    """Init from SENTRY_DSN env only. Returns True if tracing will send."""
    dsn = os.environ.get("SENTRY_DSN")
    sentry_sdk.init(dsn=dsn, traces_sample_rate=1.0,
                    environment=os.environ.get("SENTRY_ENVIRONMENT", "local"))
    return bool(dsn)


def salient_excerpt(text: str, limit: int = MAX_INPUT_CHARS) -> str:
    """Keep lines that carry eligibility/prize/deadline signal, cap length."""
    if len(text) <= limit:
        return text
    kept, size = [], 0
    for line in text.splitlines():
        low = line.lower()
        if any(k in low for k in SALIENT_KEYWORDS):
            kept.append(line)
            size += len(line) + 1
            if size >= limit:
                break
    excerpt = "\n".join(kept)[:limit]
    return excerpt or text[:limit]


def _span(name, op, **attrs):
    base = {"sentry.op": op, "gen_ai.agent.name": AGENT_NAME}
    base.update(attrs)
    return sentry_sdk.start_span(name=name, attributes=base)


def _tool_span(name, fn, *args):
    with _span(f"execute_tool {name}", "gen_ai.execute_tool",
               **{"gen_ai.operation.name": "execute_tool",
                  "gen_ai.tool.name": name}) as span:
        result = fn(*args)
        span.set_attribute("gen_ai.tool.call.result",
                           json.dumps(result)[:500])
        return result


def _model_call(prompt: str, attempt: int) -> tuple[str, dict]:
    with _span(f"chat {model.MODEL}", "gen_ai.chat",
               **{"gen_ai.operation.name": "chat",
                  "gen_ai.provider.name": "google",
                  "gen_ai.request.model": model.MODEL,
                  "bountygate.attempt": attempt,
                  "bountygate.prompt_chars": len(prompt)}) as span:
        text, usage = model.generate(prompt)
        if usage.get("input_tokens") is not None:
            span.set_attribute("gen_ai.usage.input_tokens", usage["input_tokens"])
        if usage.get("output_tokens") is not None:
            span.set_attribute("gen_ai.usage.output_tokens", usage["output_tokens"])
        if usage.get("total_tokens") is not None:
            span.set_attribute("gen_ai.usage.total_tokens", usage["total_tokens"])
        return text, usage


FIXED_PROMPT = """You triage competitions for a phone-only Indonesian bounty hunter (Android phone, no computer, zero upfront spending, no degree).
Competition text:
---
{excerpt}
---
Tool findings (already computed, trust them): {findings}
Reply with ONLY a JSON object: {{"verdict": "GO|CONDITIONAL|NO-GO", "one_line_reason": "...", "biggest_risk": "..."}}"""

BUGGY_PROMPT = """You triage competitions for a phone-only Indonesian bounty hunter.
Full competition page:
---
{text}
---
Tool findings: {findings}
Give your verdict and reasoning."""


def _parse_fixed(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return data if data.get("verdict") in ("GO", "CONDITIONAL", "NO-GO") else None


def _parse_buggy(text: str) -> dict | None:
    # v1 parser: demanded an exact marker the free-text prompt never asked for.
    m = re.search(r"VERDICT::(GO|CONDITIONAL|NO-GO)::", text)
    return {"verdict": m.group(1)} if m else None


def run_triage(text: str, mode: str = "fixed", label: str = "") -> dict:
    """One traced agent run. Returns verdict, metrics, and attempt count."""
    conv_id = f"bountygate-{mode}-{uuid.uuid4().hex[:8]}"
    try:
        sentry_sdk.ai.set_conversation_id(conv_id)
    except Exception:
        pass
    started = time.perf_counter()
    totals = {"input_tokens": 0, "output_tokens": 0, "attempts": 0,
              "model_seconds": 0.0}
    with _span(f"invoke_agent {AGENT_NAME}", "gen_ai.invoke_agent",
               **{"gen_ai.operation.name": "invoke_agent",
                  "gen_ai.conversation.id": conv_id,
                  "bountygate.mode": mode,
                  "bountygate.label": label,
                  "bountygate.input_chars": len(text)}) as root:
        eligibility = _tool_span("check_eligibility", tools.check_eligibility, text)
        prize = _tool_span("parse_prize", tools.parse_prize, text)
        deadline = _tool_span("parse_deadline", tools.parse_deadline, text)
        risk = _tool_span("risk_score", tools.risk_score,
                          eligibility, prize, deadline)
        findings = json.dumps({"eligibility": eligibility, "prize": prize,
                               "deadline": deadline, "risk": risk})
        max_attempts = 8 if mode == "buggy" else 2
        verdict = None
        for attempt in range(1, max_attempts + 1):
            prompt = (BUGGY_PROMPT.format(text=text, findings=findings)
                      if mode == "buggy" else
                      FIXED_PROMPT.format(excerpt=salient_excerpt(text),
                                          findings=findings))
            t0 = time.perf_counter()
            answer, usage = _model_call(prompt, attempt)
            totals["model_seconds"] += time.perf_counter() - t0
            totals["attempts"] = attempt
            totals["input_tokens"] += usage.get("input_tokens") or 0
            totals["output_tokens"] += usage.get("output_tokens") or 0
            verdict = (_parse_buggy(answer) if mode == "buggy"
                       else _parse_fixed(answer))
            if verdict:
                break
        result = {
            "label": label, "mode": mode, "conversation_id": conv_id,
            "tool_verdict": risk["verdict"], "risk_score": risk["risk_score"],
            "model_verdict": verdict,
            "attempts": totals["attempts"],
            "input_tokens": totals["input_tokens"],
            "output_tokens": totals["output_tokens"],
            "total_tokens": totals["input_tokens"] + totals["output_tokens"],
            "model_seconds": round(totals["model_seconds"], 2),
            "wall_seconds": round(time.perf_counter() - started, 2),
            "findings": {"eligibility": eligibility, "prize": prize,
                         "deadline": deadline, "risk": risk},
        }
        root.set_attribute("bountygate.attempts", result["attempts"])
        root.set_attribute("gen_ai.usage.input_tokens", result["input_tokens"])
        root.set_attribute("gen_ai.usage.output_tokens", result["output_tokens"])
        root.set_attribute("bountygate.verdict", risk["verdict"])
        return result
