"""The words for a day's research: what changes for each size of Mac, and the evidence."""
import pick

CREDIT = ("Scores are against all open models: 0 is average, 1 is well above. Reasoning: [Epoch AI](https://epoch.ai/benchmarks), Epoch "
          "Capabilities Index, CC BY 4.0. Chat, images and coding: [Arena](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset), "
          "people's blind choices, CC BY 4.0. Files: Hugging Face. "
          "Speeds are estimates from the size of each model and the usual memory speed of such a Mac; `up` measures the real one.")


def sizes(rule, rules):
    bigger = [r["min_ram_gb"] for r in rules if r.get("apple") and r["min_ram_gb"] > rule["min_ram_gb"]]
    low, high = rule["min_ram_gb"], max(s for s in pick.MACS if not bigger or s < min(bigger))
    return f"{low} GB" if low == high else f"{low} to {high} GB"


def ladders(rules): return [f"| {sizes(r, rules)} | {' → '.join(r['ladder'])} |" for r in rules if r.get("apple")]


def evidence(o, ram):
    size = sum(f["bytes"] for f in o.files) + o.reader["bytes"]
    skills = " | ".join(f"{o.skills[s]:.1f}" if s in o.skills else "?" for s in pick.SKILLS)
    return (f"| [{o.name}](https://huggingface.co/{o.repo}) | {o.score:.2f} | {skills} | {size / 1e9:.1f} GB | "
            f"{pick.tokens_per_second(o, ram):.0f} | {o.licence} |")


def write(old, new, options, unscored):
    changed = new != old
    used = {i for r in new["rules"] for i in r["ladder"]}
    seen = {m["id"] for m in old["models"]}
    added = [o.name for o in options if o.id in used - seen]
    lines = ["A better list is ready." if changed else "No change: the list still has the best models."]
    if added: lines += ["", f"New: {', '.join(added)}."]
    if new["engine"] != old["engine"]: lines += ["", f"llama.cpp moves from {old['engine']['build']} to {new['engine']['build']}, which the new models need."]
    lines += ["", "| Mac with | tries, best first |", "|---|---|", *ladders(new["rules"])]
    top = sorted((o for o in options if (o.bits == 4 or o.id in used) and pick.fits(o, max(pick.MACS), 0)), key=lambda o: -o.score)
    lines += ["", f"| Model | overall | {' | '.join(pick.SKILLS)} | size | tokens a second on a 36 GB Mac | licence |", "|---|---|---|---|---|---|---|---|---|", *(evidence(o, 36) for o in top[:12])]
    if unscored: lines += ["", f"New in the last month without enough published scores yet, so left out: {', '.join(unscored)}."]
    if changed: lines += ["", "To approve: `./approve-list.sh` on the Mac with the signing key. Merging this without it publishes nothing."]
    return "\n".join([*lines, "", CREDIT, ""])
