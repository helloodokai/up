"""The words for a day's research: the best model for each machine, how sure that is, and the evidence."""
from math import erf, sqrt
from statistics import mean

import estimate, machines, picker
from picker import ALL_ROUND, Ask

CREDIT = ("Scores are against today's open models: 0 is average, 1 is well above. ~ is worked out from other tests, less its doubt. "
          "Reasoning: [Epoch AI](https://epoch.ai/benchmarks), Epoch Capabilities Index, CC BY 4.0. Chat, writing, images, coding and agents: "
          "[Arena](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset), CC BY 4.0. Other tests: Hugging Face's leaderboards, and "
          "each maker's own page about its model. Speeds are worked out from how much of a model is read for each token and how fast the "
          "machine's memory is; `up` measures the real one.")
SHOWN = ("coding", "writing", "agents")      # what an app might need alone, besides an all-rounder


def surer(a, b, needs=ALL_ROUND):
    """How likely `a` is really the better of two, from 0 to 1. What we are unsure of in one skill we are in the next, so
    the doubts do not cancel out."""
    quality = lambda o: mean(o.scores[s].mean for s in needs)
    doubt = lambda o: max(0.1, mean(o.scores[s].sd for s in needs))
    return (1 + erf((quality(a) - quality(b)) / sqrt(2 * (doubt(a) ** 2 + doubt(b) ** 2)))) / 2


def quick(speed): return speed >= 30


def best_for_each(listed, options):
    """One line for each machine: the all-rounder, how fast, how sure, and the best for one thing where that is another."""
    by_id = {o.id: o for o in options}
    name = lambda ladder: by_id[ladder[0]].name
    asks = [Ask(m, needs) for m in machines.ALL for needs in (ALL_ROUND, *((s,) for s in SHOWN))]
    found = picker.picks(listed, asks)
    for at, m in enumerate(machines.ALL):
        first, *rest = found[at * (1 + len(SHOWN)):][:1 + len(SHOWN)]
        if not first.ladder: yield f"| {m.name} | nothing fits | | | |"; continue
        rivals = [by_id[i] for i, speed in zip(first.ladder[1:], first.tokens_per_sec[1:]) if quick(speed) == quick(first.tokens_per_sec[0])]
        sure = f"{100 * surer(by_id[first.ladder[0]], rivals[0]):.0f}%" if rivals else ""
        others = [f"{s}: {name(p.ladder)}" for s, p in zip(SHOWN, rest) if p.ladder[:1] != first.ladder[:1]]
        yield f"| {m.name} | {name(first.ladder)} | {first.tokens_per_sec[0]:.0f} | {sure} | {', '.join(others)} |"


def evidence_line(o):
    cells = " | ".join(f"{'' if o.scores[s].measured else '~'}{o.scores[s].careful:.1f}" for s in estimate.SKILLS)
    return f"| [{o.name}](https://huggingface.co/{o.repo}) | {cells} | {o.bytes / 1e9:.1f} GB | {o.reads / 1e9:.1f} GB | {o.licence} |"


def trusted(t):
    return (f"we hid {t.hidden} known ones and worked them out again. They were typically {t.error:.2f} off, against {t.knowing_nothing:.2f} for "
            f"knowing nothing, and {100 * t.in_range:.0f}% fell in the range we were 80% sure of.")


def write(old, new, options, trust, waiting, unknown):
    changed = new != old
    seen, used = {m["id"] for m in old["models"]}, {m["id"] for m in new["models"]}
    added, gone = [m["name"] for m in new["models"] if m["id"] not in seen], [m["name"] for m in old["models"] if m["id"] not in used]
    lines = ["A better list is ready." if changed else "No change: the list still has the best models."]
    if added: lines += ["", f"New: {', '.join(added)}."]
    if gone: lines += ["", f"No longer the best anywhere: {', '.join(gone)}."]
    if new["engine"] != old["engine"]: lines += ["", f"llama.cpp moves from {old['engine']['build']} to {new['engine']['build']}, which the new models need."]
    listed = [o for o in options if o.id in used]
    lines += ["", "## The best model for each machine", "", "\"Sure\" is how likely it really is better than the next one as quick.", "",
              "| Machine | best all-rounder | tokens a second | sure | better if apps only need |", "|---|---|---|---|---|", *best_for_each(new, listed)]
    lines += ["", "## Why", "", f"| Model | {' | '.join(estimate.SKILLS)} | size | read for each token | licence |", "|---" * (len(estimate.SKILLS) + 4) + "|",
              *(evidence_line(o) for o in listed)]
    lines += ["", f"How good the worked-out scores are: {trusted(trust[0])} When there is nothing but the maker's own results, as for most "
              f"small models: {trusted(trust[1])}"]
    if waiting: lines += ["", f"New in the last month with too few published results to judge, so left out: {', '.join(waiting)}."]
    if unknown: lines += ["", f"Tests several makers now use that the research does not: {', '.join(unknown[:12])}."]
    if changed: lines += ["", "To approve: `./approve-list.sh` on the Mac with the signing key. Do not merge it by hand: `up` ignores a list that is not signed."]
    return "\n".join([*lines, "", CREDIT, ""])
