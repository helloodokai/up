"""One day's research: proposes a new docs/models.json and says why. Changes nothing when there is no news.

    python3 research/propose.py [REPORT.md]     writes docs/models.json, unsigned, and the report
"""
import datetime, json, pathlib, re, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import estimate, evidence, machines, pick, picker, report, sources
from picker import Ask

LIST = pathlib.Path(__file__).parent.parent / "docs" / "models.json"
KNOWN_BY = 4      # makers using a test before it is worth telling us about


def repo_of(model): return re.search(r"huggingface\.co/([^/]+/[^/]+)/resolve/", model["files"][0]["url"])[1]


def settle(options, old):
    """One of each model and size: the files that read least, under the id the list has for it already, so nobody who has it
    is offered it again. The same files stay while they are the best ones."""
    listed = {(pick.family_of(repo_of(m)), m["id"][-1]): m for m in old["models"]}
    best = {}
    for o in sorted(options, key=lambda o: o.reads): best.setdefault((o.family, str(o.bits)), o)
    def settled(o, m):
        if not m: return o
        kept = {"files": tuple(m["files"]), "reader": m["mmproj"]} if repo_of(m) == o.repo else {}
        return replace(o, id=m["id"], **kept)
    return [settled(o, listed.get(key)) for key, o in best.items()]


def asks_of(ms, before=None):
    """Every kind of app on every machine; `before` is what each would have now."""
    kinds = [Ask(m, needs) for m in ms for needs in picker.NEEDS]
    return [replace(a, has=p.ladder[0] if p.ladder else "") for a, p in zip(kinds, before)] if before else kinds


def old_rules(listed, old, last):
    """The rules for copies of up from before the list had scores, which keep what they have until another is clearly better."""
    asks = [Ask(m, has=machines.ladder_at(old["rules"], m)[0]) for m in machines.OLD_ALL]
    ladders = [p.ladder or [last] for p in picker.picks(listed, asks)]
    return machines.rules(list(zip(machines.OLD_ALL, ladders)), last)


def new_list(old, options, today, knows, newest_engine):
    """`knows` says whether the listed llama.cpp runs a kind of model; `newest_engine` finds one that is newer."""
    last = old["models"][-1]["id"]
    options = pick.in_order(options, last)
    everything = {**old, "models": [pick.as_model(o) for o in options]}
    before = picker.picks(old, asks_of(machines.ALL)) if "scores" in old["models"][0] else None
    now = picker.picks(everything, asks_of(machines.ALL, before))
    rules = old_rules(everything, old, last)
    if before and [p.ladder[:1] for p in before] == [p.ladder[:1] for p in now]: return old
    fresh = picker.picks(everything, asks_of(machines.ALL)) if before else now
    used = {i for ladder in [*(p.ladder for p in now + fresh), *(r["ladder"] for r in rules)] for i in ladder}
    engine = old["engine"] if all(knows(o.architecture) for o in options if o.id in used) else newest_engine()
    return {**old, "issued": today, "engine": engine, "rules": rules, "models": [m for m in everything["models"] if m["id"] in used]}


def judge(repos):
    """Every repo's scores: ({repo id: {skill: Score}}, how far to trust them with and without
    other people's tests, tests many makers use that we do not know)."""
    makers = sorted({sources.base_of(r) for r in repos})
    with ThreadPoolExecutor(5) as pool:
        boards, others = pool.submit(sources.boards), pool.submit(sources.hf_results)
        cards = dict(zip(makers, pool.map(sources.card, makers)))
    own = [(t, m, v) for m, text in cards.items() for t, v in evidence.own_results(text, m).items()]
    rows = evidence.one_scale(evidence.gather(boards.result(), others.result() + own, makers))
    model = estimate.fit(rows)
    unknown = Counter(t for m, text in cards.items() for t in evidence.unknown_tests(text, m))
    found = {r["id"]: rows.get(evidence.squash(sources.base_name(r)), {}) for r in repos}
    return ({i: estimate.skills(model, row) for i, row in found.items() if pick.enough(row)},
            (estimate.trust(rows), estimate.trust_the_maker(rows)),
            [t for t, n in unknown.most_common() if n >= KNOWN_BY])


def main():
    old = json.loads(LIST.read_text())
    repos = sources.repos()
    scores, trust, unknown = judge(repos)
    seeing = [r for r in repos if sources.reads_images(r)]
    options = sources.every_option([(r, scores[r["id"]]) for r in seeing if r["id"] in scores])
    newest = sources.newest_engine()
    can_run = sources.runs(newest)
    usable = settle([o for o in options if can_run(o.architecture)], old)
    new = new_list(old, usable, datetime.date.today().isoformat(), sources.runs(old["engine"]), lambda: newest)
    waiting = [sources.base_name(r) for r in seeing if r["id"] not in scores and sources.is_new(r)]
    text = report.write(old, new, usable, trust, waiting, unknown)
    print(text)
    if len(sys.argv) > 1: pathlib.Path(sys.argv[1]).write_text(text)
    if new != old: LIST.write_text(json.dumps(new, indent=2) + "\n")


if __name__ == "__main__": main()
