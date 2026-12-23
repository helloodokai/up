"""One day's research: proposes a new docs/models.json and says why. Changes nothing when there is no news.

    python3 research/propose.py [REPORT.md]     writes docs/models.json, unsigned, and the report
"""
import copy, datetime, json, pathlib, sys

import pick, report

LIST = pathlib.Path(__file__).parent.parent / "docs" / "models.json"
FALLBACK = "gemma4-e2b-q4"       # small, quick everywhere, and last on every ladder


def as_model(o): return {"id": o.id, "name": o.name, "files": list(o.files), "mmproj": o.reader}


def settle_ids(options, old):
    """A model already on the list keeps its id and its files: apps know it by that, and people have it on disk."""
    def listed(o):
        return next((m for m in old["models"] if f"/{o.repo}/resolve/" in m["files"][0]["url"] and m["id"].endswith(f"-q{o.bits}")), None)
    def settled(o, m): return pick.replace(o, id=m["id"], name=m["name"], files=tuple(m["files"]), reader=m["mmproj"]) if m else o
    return [settled(o, listed(o)) for o in options]


def ladder_at(rules, ram):
    return next(r["ladder"] for r in rules if r.get("min_ram_gb", 0) <= ram and not r.get("gpu_gb"))


def new_list(old, options, today, knows, newest_engine):
    """`knows` says whether the listed llama.cpp runs a kind of model; `newest_engine` finds one that is newer."""
    last = old["rules"][-1]["ladder"][-1]
    options = settle_ids(options, old)
    embedding = sum(f["bytes"] for f in old["embedding"]["files"])
    apple = pick.rules([o for o in options if o.id != last], embedding, last, lambda ram: ladder_at(old["rules"], ram))
    used = [i for r in apple for i in r["ladder"]]
    new = copy.deepcopy(old)
    new["rules"] = apple + [r for r in old["rules"] if not r.get("apple")]
    models = {m["id"]: m for m in old["models"]} | {o.id: as_model(o) for o in options}
    wanted = dict.fromkeys(i for r in new["rules"] for i in r["ladder"])
    new["models"] = [models[i] for i in wanted if i != last] + [models[last]]
    if not all(knows(o.architecture) for o in options if o.id in used): new["engine"] = newest_engine()
    same = new["engine"] == old["engine"] and all(ladder_at(old["rules"], ram) == ladder_at(new["rules"], ram) for ram in pick.MACS)
    return old if same else {**new, "issued": today}


def main():
    import sources
    old = json.loads(LIST.read_text())
    options, unscored = sources.research()
    newest = sources.newest_engine()
    can_run = sources.runs(newest)
    usable = [o for o in options if can_run(o.architecture)]
    new = new_list(old, usable, datetime.date.today().isoformat(), sources.runs(old["engine"]), lambda: newest)
    text = report.write(old, new, settle_ids(usable, old), [sources.base_name(r) for r in unscored if sources.is_new(r)])
    print(text)
    if len(sys.argv) > 1: pathlib.Path(sys.argv[1]).write_text(text)
    if new != old: LIST.write_text(json.dumps(new, indent=2) + "\n")


if __name__ == "__main__": main()
