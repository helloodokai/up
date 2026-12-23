"""The words for a day's research: what changes for each machine, and the evidence."""
import machines, pick

CREDIT = ("Scores are against all open models: 0 is average, 1 is well above. Reasoning: [Epoch AI](https://epoch.ai/benchmarks), Epoch "
          "Capabilities Index, CC BY 4.0. Chat, images and coding: [Arena](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset), "
          "people's blind choices, CC BY 4.0. Files: Hugging Face. "
          "Speeds are estimates from the size of each model and the memory speed its maker gives for a machine; `up` measures the real one.")


TYPICAL = machines.Machine(36, 270)


def named(rule):
    m = next((m for m in machines.ALL if m.rule == {k: v for k, v in rule.items() if k != "ladder"}), None)
    return m.name if m else "Anything else"


def evidence(o):
    size = sum(f["bytes"] for f in o.files) + o.reader["bytes"]
    skills = " | ".join(f"{o.skills[s]:.1f}" if s in o.skills else "?" for s in pick.SKILLS)
    return (f"| [{o.name}](https://huggingface.co/{o.repo}) | {o.score:.2f} | {skills} | {size / 1e9:.1f} GB | "
            f"{pick.speed_on(o, TYPICAL):.0f} | {o.licence} |")


def write(old, new, options, unscored):
    changed = new != old
    used = {i for r in new["rules"] for i in r["ladder"]}
    seen = {m["id"] for m in old["models"]}
    added = [o.name for o in options if o.id in used - seen]
    lines = ["A better list is ready." if changed else "No change: the list still has the best models."]
    if added: lines += ["", f"New: {', '.join(added)}."]
    if new["engine"] != old["engine"]: lines += ["", f"llama.cpp moves from {old['engine']['build']} to {new['engine']['build']}, which the new models need."]
    lines += ["", "Each machine takes the first line that fits it. \"Or more\" goes without saying.", "", "| Machine | tries, best first |", "|---|---|",
              *(f"| {named(r)} | {' → '.join(r['ladder'])} |" for r in new["rules"])]
    top = sorted((o for o in options if (o.bits == 4 or o.id in used) and machines.ALL[-1].fits(o.bytes)), key=lambda o: -o.score)
    lines += ["", f"| Model | overall | {' | '.join(pick.SKILLS)} | size | tokens a second on a 36 GB M3 Max | licence |", "|---|---|---|---|---|---|---|---|---|", *(evidence(o) for o in top[:12])]
    if unscored: lines += ["", f"New in the last month without enough published scores yet, so left out: {', '.join(unscored)}."]
    if changed: lines += ["", "To approve: `./approve-list.sh` on the Mac with the signing key. Do not merge it by hand: `up` ignores a list that is not signed."]
    return "\n".join([*lines, "", CREDIT, ""])
