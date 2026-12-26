"""Three sample competitions for the demo. Synthetic but realistic,
modeled on formats the user actually evaluates. The third carries a long
boilerplate rules tail, which is what blew up v1 token usage."""

GOOD = """Sentry Agent Tracing Challenge. Build an AI agent, trace it with
Sentry, write about what the traces showed. Three winners: $1000 USD each.
Free to enter, no purchase necessary. AI is allowed. Participants 18+.
Deadline 2026-12-27. Publish a post with model calls, tool calls, and
token usage, plus a demo video or working link."""

BLOCKED = """DataAnnotation-style AI training. Up to $50/hour, remote,
flexible. Identity verification required. Desktop app required for the
assessment and a screen-sharing interview is part of onboarding. Currently
accepting United States, Canada, United Kingdom, Ireland, New Zealand and
Australia. Payout via PayPal weekly. Deadline 2027-01-15."""

_BOILERPLATE = "\n".join(
    f"Section {i}. General terms paragraph {i}: the organizer may amend "
    f"these terms, participants agree to publicity, taxes are the winner's "
    f"responsibility, disputes are resolved under organizer jurisdiction, "
    f"and entries must be original work not previously published anywhere."
    for i in range(1, 121))

LONG_RULES = """Exchange Feedback Story Contest. Share your honest product
feedback in a public post and submit the form. Prize pool $10,000 shared by
300 winners, minimum $5, maximum $300. Open worldwide, free to enter, no
deposit required, AI is allowed for polishing. Deadline 2026-12-31.
Payout method not stated in the announcement.
""" + _BOILERPLATE

SAMPLES = [("sentry-challenge", GOOD), ("ai-training-blocked", BLOCKED),
           ("exchange-story-long-rules", LONG_RULES)]
