"""agentsplit: separates AI agent sessions from human sessions before scoring an A/B test.

More and more site traffic now comes from AI agents (ChatGPT, Meta, Perplexity and
others) browsing on someone's behalf. Agents can fire conversion events (form fills,
add-to-cart) with no committed buyer behind them, and they don't split evenly across
variants, so if they stay in the data they can make a losing variant look like a
winner, or hide a real one.

agentsplit labels each session as human, declared agent or suspected agent, then
scores the experiment twice: all traffic and humans only.

Usage:
    python agentsplit.py sessions.csv            # report
    python agentsplit.py --demo                  # writes demo data, then reports
CSV columns: session_id, user_agent, variant, pages, dwell_seconds, js_executed, converted
"""

import csv
import math
import random
import sys
from collections import defaultdict

# User-agent tokens that agents send on their own behalf.
DECLARED_AGENT_TOKENS = [
    "chatgpt-user", "oai-searchbot", "gptbot", "meta-externalagent", "meta-externalfetcher",
    "perplexitybot", "perplexity-user", "claudebot", "claude-user", "google-extended",
    "amazonbot", "bytespider", "applebot-extended",
]


def classify(row):
    """Return 'declared_agent', 'suspected_agent' or 'human' for one session."""
    ua = row["user_agent"].lower()
    if any(token in ua for token in DECLARED_AGENT_TOKENS):
        return "declared_agent"

    # Browser agents often send a normal Chrome UA, so fall back to behavior.
    signals = 0
    if row["js_executed"] == "0":
        signals += 1
    pages, dwell = int(row["pages"]), float(row["dwell_seconds"])
    if pages >= 4 and dwell / pages < 1.5:  # several pages, under 1.5 s each
        signals += 1
    if dwell < 0.8:
        signals += 1
    return "suspected_agent" if signals >= 2 else "human"


def two_proportion_z(conv_a, n_a, conv_b, n_b):
    """Two-sided p-value for B vs A conversion rates."""
    if min(n_a, n_b) == 0:
        return float("nan")
    p_pool = (conv_a + conv_b) / (n_a + n_b)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n_a + 1 / n_b))
    if se == 0:
        return float("nan")
    z = (conv_b / n_b - conv_a / n_a) / se
    return math.erfc(abs(z) / math.sqrt(2))


def score(rows, label):
    stats = defaultdict(lambda: [0, 0])  # variant -> [sessions, conversions]
    for r in rows:
        stats[r["variant"]][0] += 1
        stats[r["variant"]][1] += int(r["converted"])
    (na, ca), (nb, cb) = stats["A"], stats["B"]
    ra, rb = ca / na, cb / nb
    lift = (rb - ra) / ra if ra else float("nan")
    p = two_proportion_z(ca, na, cb, nb)
    print(f"\n{label}")
    print(f"  A: {ca:>4} / {na:>5} sessions converted  ({ra:.2%})")
    print(f"  B: {cb:>4} / {nb:>5} sessions converted  ({rb:.2%})")
    print(f"  B vs A lift: {lift:+.1%}   p = {p:.3f}   -> {'significant' if p < 0.05 else 'not significant'}")
    return lift, p


def report(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["class"] = classify(r)

    counts = defaultdict(lambda: defaultdict(int))
    for r in rows:
        counts[r["class"]][r["variant"]] += 1

    print(f"agentsplit report for {path}: {len(rows)} sessions")
    print("\nTraffic mix by variant")
    for cls in ("human", "declared_agent", "suspected_agent"):
        a, b = counts[cls]["A"], counts[cls]["B"]
        print(f"  {cls:<16} A: {a:>5}   B: {b:>5}")

    score(rows, "All traffic (what a standard dashboard shows)")
    score([r for r in rows if r["class"] == "human"], "Humans only")


def write_demo(path, seed=7):
    """Synthetic test: B is truly a little worse for humans, but an agent wave hit B."""
    rng = random.Random(seed)
    human_ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
    rows = []

    def add(variant, ua, pages, dwell, js, p_convert):
        rows.append({
            "session_id": f"s{len(rows):06d}", "user_agent": ua, "variant": variant,
            "pages": pages, "dwell_seconds": round(dwell, 2), "js_executed": js,
            "converted": int(rng.random() < p_convert),
        })

    for _ in range(6000):  # humans, split evenly
        v = rng.choice("AB")
        add(v, human_ua, rng.randint(1, 6), rng.uniform(8, 240), 1, 0.050 if v == "A" else 0.046)
    for _ in range(900):  # declared agents, mostly routed to B (e.g. a variant linked from an AI answer)
        v = "B" if rng.random() < 0.8 else "A"
        add(v, "Mozilla/5.0 (compatible; ChatGPT-User/1.0; +https://openai.com/bot)",
            rng.randint(1, 3), rng.uniform(0.3, 3), rng.choice([0, 1]), 0.10)
    for _ in range(700):  # browser agents with a normal UA, also skewed to B
        v = "B" if rng.random() < 0.75 else "A"
        pages = rng.randint(4, 9)
        add(v, human_ua, pages, pages * rng.uniform(0.2, 1.2), 0, 0.09)

    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--demo":
        write_demo("demo_sessions.csv")
        report("demo_sessions.csv")
    elif len(sys.argv) > 1:
        report(sys.argv[1])
    else:
        print(__doc__)
