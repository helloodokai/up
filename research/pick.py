"""The models that could go on the list, in every size worth offering. Pure: no network, no files."""
import re
from dataclasses import dataclass, replace

import evidence

LICENCES = {"apache-2.0", "mit"}     # anyone may use these for anything
QUANTS = {4: ("UD-Q4_K_XL", "UD-Q4_K_M", "Q4_K_M"), 3: ("UD-Q3_K_XL", "UD-IQ3_XXS")}   # best first
# Quality lost to 3-bit beyond what 4-bit loses. A guess: Epoch measured 0.02 to 0.07 for 4-bit against the whole model.
PENALTY = {4: 0, 3: 0.15}
READERS = ("F16", "BF16", "Q8_0")    # the part that reads images


@dataclass(frozen=True)
class Option:
    """One size of one model."""
    id: str
    name: str
    repo: str
    bits: int
    files: tuple            # ({url, bytes, sha256}, ...)
    reader: dict
    reads: int              # bytes read for each token
    scores: dict            # {skill: estimate.Score}
    architecture: str
    licence: str

    @property
    def bytes(self): return sum(f["bytes"] for f in self.files) + self.reader["bytes"]

    @property
    def family(self): return family_of(self.repo)


def family_of(repo): return evidence.squash(repo.removesuffix("-GGUF"))


def enough(row):
    """Three published results, or Epoch's index, which is many tests in one, and another."""
    return len(row) >= (2 if "reasoning" in row else 3)


def slug(name): return re.sub(r"[^a-z0-9.]+", "-", name.lower())


def title(name):
    """A model's name as people say it: "gemma-4-26B-A4B-it-qat" is Gemma 4 26B."""
    words = [w for w in re.split(r"[-_ ]+", name) if not re.fullmatch(rf"(?i){evidence.FILLER}|A\d+B", w)]
    words = [w.upper() if re.fullmatch(evidence.SIZE, w) else w for w in words]
    return " ".join([words[0][0].upper() + words[0][1:], *words[1:]])


def after_squeezing(scores, bits): return {s: replace(v, mean=v.mean - PENALTY[bits]) for s, v in scores.items()}


def files_for(tree, bits):
    """The best files of this many bits, in order, and the image reader. None if either is missing."""
    names = {f["path"]: f for f in tree if f["path"].endswith(".gguf") and f.get("lfs")}
    top = lambda path: path.rsplit("/", 1)[-1]
    readers = [f for want in READERS for p, f in names.items() if top(p).startswith("mmproj") and re.search(rf"[-.]{want}\.gguf$", p)]
    for quant in QUANTS[bits]:
        found = sorted(p for p in names if not re.match(r"(?i)mmproj|mtp|dflash", top(p))
                       and re.search(rf"-{quant}(-\d+-of-\d+)?\.gguf$", p) and (quant.startswith("UD") or "UD-" not in p))
        if found and readers: return [names[p] for p in found], readers[0]
    return None


def as_model(o):
    """An option as the list has it. Its scores are the careful ones: a model nobody has tested has to look clearly better."""
    return {"id": o.id, "name": o.name, "family": o.family, "files": list(o.files), "mmproj": o.reader, "reads": o.reads,
            "scores": {s: round(v.careful, 2) for s, v in o.scores.items()}}


def in_order(options, last):
    """Better first, and of two as good the one that reads less. `last` runs nearly anywhere, so it is the last resort."""
    quality = lambda o: sum(v.careful for v in o.scores.values())
    return sorted(options, key=lambda o: (o.id == last, -quality(o), o.reads))
