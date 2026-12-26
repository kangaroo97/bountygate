# BountyGate

**52,894 tokens -> 1,431 tokens. 97.3% fewer, same verdict.**
Sentry Agent Tracing caught my agent resending a 120-section rulebook
8 times; the fix is measured below with real API token counts.

![BountyGate thumbnail](screenshots/thumbnail.png)

A competition-triage agent for a phone-only Indonesian bounty hunter,
traced with Sentry Agent Tracing. Built 26 December 2026 for the
[Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).

Input: a competition description. Output: GO / CONDITIONAL / NO-GO with a
risk score, from deterministic tools plus one model call.

## Why

Every opportunity has to pass the same gates before it earns manual time:
Indonesia eligible, phone-only feasible, zero upfront spending, no degree,
deadline alive, payout plausible. Checking that by hand on a phone is slow,
and missing one gate (a desktop screen-share interview discovered after an
ID upload, in our real history) wastes days. BountyGate encodes the gates
as tools and lets the model only explain the verdict.

## Architecture

```
invoke_agent BountyGate            gen_ai.invoke_agent
├── execute_tool check_eligibility gen_ai.execute_tool
├── execute_tool parse_prize       gen_ai.execute_tool
├── execute_tool parse_deadline    gen_ai.execute_tool
├── execute_tool risk_score        gen_ai.execute_tool
└── chat models/gemini-3.5-flash-lite  gen_ai.chat
    gen_ai.usage.input_tokens / output_tokens from API usage metadata
```

- `bountygate/tools.py` — pure, unit-tested eligibility blockers
  (US-only, desktop required, screen-share, card, deposit, degree,
  Indonesia excluded, Android version), prize and deadline parsers,
  transparent additive risk score.
- `bountygate/model.py` — real Gemini calls only. Either a registered
  connector helper (credential never enters this process) or
  `GEMINI_API_KEY` from the environment for reproduction. Token counts
  come from the API's own usage metadata, never estimated.
- `bountygate/agent.py` — manual GenAI spans via `sentry-sdk` 3.1.0,
  DSN from `SENTRY_DSN` env only, conversation id per run.
- `bountygate/demo.py` — runs 3 sample competitions, prints a table.
  `--compare` also runs the buggy v1 mode on the long-rules sample.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install sentry-sdk pytest
export SENTRY_DSN=...        # optional; without it spans stay local
export GEMINI_API_KEY=...    # or use a connector helper if present
.venv/bin/python -m bountygate.demo --compare
.venv/bin/python -m pytest tests/ -q   # 15 tests
```

## What broke, and the fix (measured, real API tokens)

v1 sent the full competition page to the model, asked for free text, and
parsed the answer with a strict marker the prompt never requested. On a
long-rules page (120 sections, ~33k chars of boilerplate) the parse failed every time,
so the agent resent the whole page up to 8 times.

| Same long-rules input | Attempts | Input tokens | Output tokens | Total | Wall |
|---|---:|---:|---:|---:|---:|
| v1 buggy | 8 | 51,360 | 1,534 | 52,894 | 14.6s |
| fixed | 1 | 1,390 | 41 | 1,431 | 1.13s |

97.3% fewer tokens. This pair is the run ingested into Sentry on
26 Dec 2026 (`demo-run-sentry-20261226.json`, conversation ids
`bountygate-buggy-d6b043f1` and `bountygate-fixed-303e3608`). Two earlier
local pairs reproduced it: 52,775 vs 1,457 and 52,788 vs 1,453.
Fix: salient-section excerpt (eligibility/prize/deadline lines only,
6,000-char cap), structured JSON ask that matches the parser, hard cap of
2 attempts. Cost note: runs used the Gemini free tier, so cash cost was
$0; at paid Flash-Lite rates the v1 run would cost roughly 36x the fixed
run in input tokens (estimate from token counts, not a bill).

Two more real bugs the traces and verdicts exposed, both fixed with
regression tests: "no deposit required" tripped the deposit blocker
(negation guard added, including across line breaks), and deadline math
floored "tomorrow" to 0 days left (now ceiling).

## Performance, fixed mode (live Gemini free tier, 26 Dec 2026)

From the `--compare` run ingested into Sentry (same run as the table
above):

| Sample | Verdict | Risk | Attempts | Total tokens | Wall |
|---|---|---:|---:|---:|---:|
| Sentry challenge | GO | 15 | 1 | 367 | 1.5s |
| AI-training (desktop/screen-share) | NO-GO | 80 | 1 | 350 | 1.38s |
| Exchange story, long rules | GO | 10 | 1 | 1,431 | 1.13s |

A fixed-only Sentry run minutes earlier gave 382 / 360 / 1,435 tokens
for the same three samples; token counts vary slightly per run because
output length varies.

Honest limits: eligibility is keyword-based, not legal advice; payout
method is usually unstated and scored as risk, not resolved; the model
sometimes disagrees with the tools on time pressure, which is why the
tool verdict is authoritative and the model only explains.

## Screenshots

![Sentry AI Agents overview](screenshots/sentry-ai-agents-overview.png)
![Fixed trace: four tool spans, one chat span](screenshots/sentry-fixed-trace.png)
![Buggy trace: sibling chat spans](screenshots/sentry-buggy-trace.png)

## Disclosure

Built with AI assistance (implementation, debugging, tests) under my
direction; every number above comes from the recorded runs in this repo
and the Sentry UI screenshots. No cash was spent: Gemini free tier and
Sentry Developer plan.
