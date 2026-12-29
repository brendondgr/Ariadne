"""Amendment 2: what a fresh live pass of three rounds would show for M3' if nothing but chance were at work.  python <this file> OUT [FILE]

Each pair keeps the replies it gave in OUT; the closing texts, which the caller no longer gets, count as not wrong. A pair's own rate of wrong and of silent replies is
estimated from its three replies, once as it stands and once drawn towards the mean of all pairs (a beta prior fitted to the 188 pairs), and fresh rounds are drawn (10,000 times, seed 20261229).
"old against old" is the same drawing with the old code on both sides.
"""
import json
import random
import sys
from pathlib import Path

import read_live as R

for v in R.by.values():
    for r in v.values():
        r["read"] = None if r["own_words"] else r["read"]
rnd, ps = random.Random(20261229), sorted(R.CH["silent"])
W = {a: {p: [R.wrong(r) for r in R.by[p, a].values()] for p in ps} for a in ("old", "new")}


def prior(rows):
    """Beta-binomial by moments: how alike the replies of one pair are."""
    n, k = 3, [sum(x) for x in rows]
    m = sum(k) / (n * len(k))
    var = sum((x / n - m) ** 2 for x in k) / len(k)
    rho = max(1e-6, min(0.999, (var / (m * (1 - m)) - 1 / n) / (1 - 1 / n)))
    s = 1 / rho - 1
    return m * s, (1 - m) * s


def draw(x, ab):
    p = sum(x) / 3 if ab is None else rnd.betavariate(ab[0] + sum(x), ab[1] + 3 - sum(x))
    return sum(rnd.random() < p for _ in range(3))


out = {}
for name, shrunk in (("rates as they stand", False), ("rates drawn towards the mean", True)):
    for a, b in (("old", "new"), ("old", "old")):
        pa, pb = (prior(W[a].values()), prior(W[b].values())) if shrunk else (None, None)
        shares = []
        for _ in range(10000):
            held = turned = 0
            for p in ps:
                if draw(W[a][p], pa) < 2:
                    held += 1
                    turned += draw(W[b][p], pb) > 1
            shares.append(turned / held)
        out[f"{name}, {a} against {b}"] = {"share wrong on average": round(sum(shares) / 1e4, 4), "over 5%": round(sum(x > 0.05 for x in shares) / 1e4, 3)}
print("FORECAST", json.dumps(out, indent=1))
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
