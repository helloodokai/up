"""The machines the list is for. Pure. The figures are makers' published memory speeds, in GB/s."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Machine:
    name: str
    ram: int                 # GB
    speed: int               # of the memory the model sits in: a Mac's, or the graphics card's
    card: int = 0            # GB on the graphics card; 0 is a Mac

    def as_up_has_it(self): return {"chip": self.name, "apple": not self.card, "ram_gb": self.ram, "gpu_gb": self.card, "speed": self.speed}


# What Apple has sold, with the same speeds as mac_speed() in machine.vow.
CHIPS = {"M1": (68, (8, 16)), "M2 or M3": (100, (8, 16, 24)), "M4": (120, (16, 24, 32)), "M5 or M6": (154, (16, 24, 32)),
         "M3 Pro": (150, (18, 36)), "M1 or M2 Pro": (200, (16, 32)), "M4 Pro": (273, (24, 48, 64)), "M5 Pro": (307, (24, 48, 64)),
         "M3 Max": (300, (36, 48, 64, 128)), "M1 or M2 Max": (400, (32, 64, 96)), "M4 Max": (410, (36, 48, 64, 128)), "M5 Max": (460, (36, 48, 64, 128)),
         "M1 to M3 Ultra": (800, (64, 96, 128, 192, 256, 512)), "M5 Ultra": (1228, (96, 256, 512))}
CARDS = {8: 250, 12: 400, 16: 600, 24: 900, 32: 1000, 48: 1000, 96: 1500}
PC_RAM = (16, 32, 64, 128)
MACS = [Machine(f"{chip}, {ram} GB", ram, speed) for chip, (speed, rams) in CHIPS.items() for ram in rams]
PCS = [Machine(f"PC, {card} GB card, {ram} GB", ram, speed, card) for card, speed in CARDS.items() for ram in PC_RAM]
ALL = MACS + PCS

# --- for copies of up from before the list had scores: they take the first rule that fits them ---

OLD_SPEEDS = (68, 100, 150, 200, 270, 400, 800)      # all that those copies tell apart
OLD_MEMORY = (8, 16, 24, 32, 36, 48, 64, 96, 128, 192, 256, 512)
OLD_MACS = [Machine("", ram, speed) for ram in OLD_MEMORY for speed in OLD_SPEEDS]
OLD_ALL = PCS + OLD_MACS                              # from the smallest up: a rule for a bigger one goes in front


def matches(rule, m):
    if rule.get("apple") and m.card: return False
    return m.ram >= rule.get("min_ram_gb", 0) and m.card >= rule.get("gpu_gb", 0) and (m.card or m.speed >= rule.get("min_speed", 0))


def ladder_at(rules, m): return next(r["ladder"] for r in rules if matches(r, m))


def rule_for(m): return {"gpu_gb": m.card, "min_ram_gb": m.ram} if m.card else {"apple": True, "min_ram_gb": m.ram, "min_speed": m.speed}


def rules(ladders, last):
    """The fewest rules that give every machine its ladder, [(machine, ladder)]: one is added only where the ones so far
    would be wrong."""
    out = [{"ladder": [last]}]
    for m, ladder in ladders:
        if ladder_at(out, m) != ladder: out.insert(0, {**rule_for(m), "ladder": ladder})
    return out
