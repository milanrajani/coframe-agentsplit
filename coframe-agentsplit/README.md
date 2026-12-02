# agentsplit

A small Python tool that separates AI agent sessions from human sessions before an A/B test is scored.

Agent traffic (ChatGPT, Meta, Perplexity and browser agents that look like normal Chrome) is now a big share of site visits. It doesn't split evenly across variants, and agents can fire conversion events with no real buyer behind them. Left in the data, it can hide a real result or invent a fake one.

## How it labels sessions

1. **Declared agent**: user-agent contains a known agent token (ChatGPT-User, Meta-ExternalAgent, PerplexityBot, Claude-User, and others).
2. **Suspected agent**: normal browser UA, but at least two behavior signals: no JavaScript executed, several pages at under 1.5 s each, or under 0.8 s total dwell.
3. **Human**: everything else.

The experiment is then scored twice, on all traffic and on humans only, with a two-proportion z-test for each.

## Demo result (synthetic data, `python agentsplit.py --demo`)

| | A | B | B vs A | p |
|---|---|---|---|---|
| All traffic | 5.81% | 5.42% | -6.7% | 0.461 (not significant) |
| Humans only | 5.32% | 3.92% | -26.3% | 0.010 (significant) |

Most of the agent traffic landed on B, so it diluted B's real loss into noise. On the full-traffic dashboard the test looks flat. With humans only, B clearly loses and should be rolled back.

## Next steps I'd take

- Run the labeling at ingest (Kafka consumer), so every experiment report gets a "humans only" view for free
- Replace the hand-set thresholds with a classifier trained on labeled sessions
- Add a third view: an agent-facing variant, scored on agent outcomes (completed agent checkouts)
