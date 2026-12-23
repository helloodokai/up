"""Which models belong on the list, and in what order for each size of Mac. Pure: no network, no files."""
import re
from dataclasses import dataclass, replace
from statistics import mean, pstdev

LICENCES = {"apache-2.0", "mit"}     # anyone may use these for anything
QUANTS = {4: ("UD-Q4_K_XL", "UD-Q4_K_M", "Q4_K_M"), 3: ("UD-Q3_K_XL", "UD-IQ3_XXS")}   # best first
PENALTY = {4: 0, 3: 0.15}            # quality lost to 3-bit. A guess: Epoch measured a third of it for 4-bit
READERS = ("F16", "BF16", "Q8_0")    # the part that reads images
# What makes a model good to have around. Each is scored against all open models: 0 is the average one, 1 is well above.
SKILLS = ("reasoning", "chat", "images", "coding")
LEAD, SLIP = 0.15, 0.25              # to replace a model: ahead by this much overall, and behind by less than this at everything
TOP = 3                              # models on a ladder before the fallback; each may be a big download

OTHER_APPS = 18e9                    # as in plan.vow
GB, GIB = 1e9, 2 ** 30
# Macs by memory, with the memory speed in GB/s that is usual for one of that size.
MACS = {8: 100, 16: 120, 18: 150, 24: 150, 32: 200, 36: 300, 48: 300, 64: 400, 96: 400, 128: 500}
DENSE, SPARSE = 0.6, 0.4             # how much of that llama.cpp gets: public M1-M3 results, and Gemma 4 26B measured here


@dataclass(frozen=True)
class Option:
    """One size of one model."""
    id: str
    name: str
    repo: str
    skills: dict            # {skill: score}, where measured
    bits: int
    files: tuple            # ({url, bytes, sha256}, ...)
    reader: dict
    active: float           # the share of the model read for each token
    architecture: str
    licence: str

    @property
    def bytes(self): return sum(f["bytes"] for f in self.files) + self.reader["bytes"]

    @property
    def score(self): return mean(self.skills.values()) - PENALTY[self.bits]


def squash(name, sizes=True):
    """A model's name with only what tells it apart: "gemma-4-26B-A4B-it-qat" and "Gemma 4 26B A4B" are one model."""
    words = re.sub(r"(?i)\b(it|qat|preview|instruct|gguf)\b", " ", re.sub(r"[-_/ ]+", " ", name)).lower()
    if not sizes: words = re.sub(r"\ba?\d+(\.\d+)?b\b", " ", words)
    return re.sub(r"[^a-z0-9.]", "", words)


def score_of(name, board):
    """The published score, or None. `board` is {name: score}. Never a guess from a similar name."""
    known = {squash(k): v for k, v in board.items()}
    return known.get(squash(name), known.get(squash(name, sizes=False)))


def skills_of(name, boards):
    """{skill: score} for the skills somebody has measured, on one scale. `boards` is {skill: {name: score}}."""
    found = {skill: score_of(name, board) for skill, board in boards.items()}
    return {s: (v - mean(boards[s].values())) / pstdev(boards[s].values()) for s, v in found.items() if v is not None}


def enough(skills):
    """Tests and people must both have had their say."""
    return "reasoning" in skills and len(skills) > 1


def clearly_better(new, old):
    shared = new.skills.keys() & old.skills.keys()
    return new.score - old.score >= LEAD and all(new.skills[s] > old.skills[s] - SLIP for s in shared)


def active_share(config):
    """How much of a model each token reads: all of it, or a few of its experts and about a tenth besides."""
    def find(key_pattern, d):
        for k, v in d.items():
            if isinstance(v, dict):
                got = find(key_pattern, v)
                if got: return got
            elif v and re.fullmatch(key_pattern, k): return v
    experts = find(r"num_experts|n_routed_experts|num_local_experts", config)
    used = find(r"num_experts_per_tok|top_k_experts|num_experts_per_token", config)
    return 0.1 + 0.9 * used / experts if experts and used else 1.0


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


def tokens_per_second(o, ram):
    speed = MACS[ram] * GB * (DENSE if o.active == 1 else SPARSE)
    return speed / (sum(f["bytes"] for f in o.files) * o.active)


def fits(o, ram, embedding_bytes):
    """The same rule as plan.vow: leave 18 GB for other apps, or half the memory on a small Mac."""
    return o.bytes + embedding_bytes <= max(ram * GIB / 2, ram * GIB - OTHER_APPS)


def ladder(options, ram, embedding_bytes, fallback, before=()):
    """Best first: those likely to reach 30 tokens a second by quality, then 20. The fallback is last.
    `before` is the ladder until now: its first model keeps its place until another is clearly better."""
    def rank(o):
        speed = tokens_per_second(o, ram)
        return (0, -o.score) if speed >= 30 else (1, -o.score) if speed >= 20 else (2, -speed)
    best = {}                                          # one size of each model: the best that fits
    for o in sorted((o for o in options if fits(o, ram, embedding_bytes)), key=rank): best.setdefault(squash(o.repo.split("/")[1]), o)
    quick = [o for o in best.values() if rank(o)[0] < 2 and o.id != fallback]
    kept = next((o for i in before for o in quick if o.id == i), None)
    if kept: quick.sort(key=lambda o: (o != kept and not (rank(o)[0] <= rank(kept)[0] and clearly_better(o, kept)), o == kept))
    return [o.id for o in quick[:TOP]] + [fallback]


def rules(options, embedding_bytes, fallback, before=lambda ram: ()):
    """One rule for each run of sizes with the same ladder, biggest Macs first."""
    out = []
    for ram in sorted(MACS):
        steps = ladder(options, ram, embedding_bytes, fallback, before(ram))
        if not out or out[-1]["ladder"] != steps: out.append({"apple": True, "min_ram_gb": ram, "ladder": steps})
    return out[::-1]
