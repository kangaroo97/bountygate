"""Demo: run 3 sample competitions through BountyGate, print a summary
table. With SENTRY_DSN set, traces land in Sentry; without it, the same
spans are built locally and only metrics print. Suitable for a 60-90s
screen recording: run `python -m bountygate.demo --compare`."""
import argparse
import json
import sys

import sentry_sdk

from . import agent
from .samples import SAMPLES


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compare", action="store_true",
                    help="also run the long-rules sample in buggy v1 mode")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    sending = agent.init_sentry()
    print(f"Sentry tracing: {'ON (DSN set)' if sending else 'OFF (no SENTRY_DSN)'}")
    results = []
    for label, text in SAMPLES:
        r = agent.run_triage(text, mode="fixed", label=label)
        results.append(r)
        print(f"{label:28} verdict={r['tool_verdict']:11} risk={r['risk_score']:3} "
              f"attempts={r['attempts']} tokens={r['total_tokens']:6} "
              f"wall={r['wall_seconds']}s")
    if args.compare:
        label, text = SAMPLES[2]
        r = agent.run_triage(text, mode="buggy", label=label + "-buggy-v1")
        results.append(r)
        fixed = results[2]
        print(f"{'BUGgy v1 same input':28} verdict={r['tool_verdict']:11} "
              f"risk={r['risk_score']:3} attempts={r['attempts']} "
              f"tokens={r['total_tokens']:6} wall={r['wall_seconds']}s")
        if fixed["total_tokens"]:
            print(f"Token reduction: {r['total_tokens']} -> "
                  f"{fixed['total_tokens']} "
                  f"({100 * (1 - fixed['total_tokens'] / r['total_tokens']):.1f}% fewer)")
    if args.json:
        print(json.dumps(results, indent=2))
    sentry_sdk.flush(timeout=5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
