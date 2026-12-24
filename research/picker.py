"""Asks `up` itself what it would pick from a list, so what the research says about one is what people get."""
import itertools, json, os, pathlib, subprocess, tempfile
from dataclasses import dataclass

from estimate import SKILLS

UP = os.environ.get("UP", pathlib.Path(__file__).parent.parent / "dist" / "up")
ALL_ROUND = ("chat", "images", "reasoning", "coding")      # as in skills.vow: what matters when no app has said
NEEDS = [ALL_ROUND, *((s,) for s in SKILLS), *itertools.combinations(SKILLS, 2)]


@dataclass(frozen=True)
class Ask:
    machine: object
    needs: tuple = ALL_ROUND
    has: str = ""            # the model there already


@dataclass(frozen=True)
class Pick:
    ladder: list
    tokens_per_sec: list     # worked out, for each


def picks(listed, asks):
    """What each would get, in the same order."""
    with tempfile.TemporaryDirectory() as folder:
        a, b = pathlib.Path(folder, "list.json"), pathlib.Path(folder, "asks.json")
        a.write_text(json.dumps(listed))
        b.write_text(json.dumps({"asks": [{"machine": k.machine.as_up_has_it(), "wants": {s: float(s in k.needs) for s in SKILLS}, "has": k.has} for k in asks]}))
        said = subprocess.run([UP, "ladder", a, b], check=True, capture_output=True, text=True, env={**os.environ, "UP_HOME": folder}).stdout
    found = [Pick(**json.loads(line)) for line in said.splitlines()]
    if len(found) != len(asks): raise SystemExit(f"up answered {len(found)} of {len(asks)}")
    return found
