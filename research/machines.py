"""The machines the list is for, and what each can run. Pure. The figures are makers' published memory speeds, in GB/s."""
from dataclasses import dataclass

GB, GIB = 1e9, 2 ** 30
OTHER_APPS = 18e9                    # what other apps need, as in plan.vow
CARD_KEEPS = 1.5e9                   # what the screen and the conversation take on a graphics card
PC_MEMORY = 60                       # an ordinary PC's own memory
# How much of its memory speed llama.cpp gets: public M1 to M3 results for models read whole, and Gemma 4 26B
# as measured (0.55) for models that read a few experts at a time, less some to be careful.
WHOLE, PART = 0.6, 0.45

MAC_MEMORY = (8, 16, 24, 32, 36, 48, 64, 96, 128, 192, 256, 512)
# The same numbers as mac_speed() in machine.vow. Not every pair is sold; a pair nobody has costs nothing.
MAC_SPEEDS = {68: "any chip", 100: "M2 or newer", 150: "M5 or newer, any Pro, Max or Ultra", 200: "M1, M2 or M4 Pro, any Max or Ultra",
              270: "M4 Pro or newer Pro, any Max or Ultra", 400: "M1, M2 or M4 Max or newer Max, any Ultra", 800: "Ultra"}
CARDS = {8: 250, 12: 400, 16: 600, 24: 900, 32: 1000, 48: 1000, 96: 1500}
PC_RAM = (16, 32, 64, 128)


@dataclass(frozen=True)
class Machine:
    ram: int
    speed: int               # of the memory the model sits in: a Mac's, or the graphics card's
    card: int = 0            # GB on the graphics card; 0 is a Mac

    @property
    def rule(self):
        return {"gpu_gb": self.card, "min_ram_gb": self.ram} if self.card else {"apple": True, "min_ram_gb": self.ram, "min_speed": self.speed}

    @property
    def name(self):
        if self.card: return f"PC, {self.card} GB graphics card, {self.ram} GB memory"
        return f"Mac, {self.ram} GB, {MAC_SPEEDS[self.speed]}"

    def fits(self, size):
        """The same rule as plan.vow, and on a PC the graphics card's memory comes on top."""
        room = max(self.ram * GIB / 2, self.ram * GIB - OTHER_APPS)
        return size <= room + (self.card * GIB - CARD_KEEPS if self.card else 0)

    def tokens_per_second(self, size, active):
        """An estimate for a model of `size` bytes that reads the share `active` of them for each token."""
        got = WHOLE if active == 1 else PART
        if not self.card: return self.speed * GB * got / (size * active)
        there = min(1, (self.card * GIB - CARD_KEEPS) / size)
        return 1 / (size * active * (there / (self.speed * GB * got) + (1 - there) / (PC_MEMORY * GB * got)))


# From the smallest up: a rule for a bigger machine goes in front of the ones before it.
MACS = [Machine(ram, speed) for ram in MAC_MEMORY for speed in MAC_SPEEDS]
PCS = [Machine(ram, speed, card) for card, speed in CARDS.items() for ram in PC_RAM]
ALL = PCS + MACS


def matches(rule, m):
    if rule.get("apple") and m.card: return False
    return m.ram >= rule.get("min_ram_gb", 0) and m.card >= rule.get("gpu_gb", 0) and (m.card or m.speed >= rule.get("min_speed", 0))


def ladder_at(rules, m): return next(r["ladder"] for r in rules if matches(r, m))


def rules(ladder_for, fallback):
    """The fewest rules that give every machine its ladder: one is added only where the ones so far would be wrong."""
    out = [{"ladder": [fallback]}]
    for m in ALL:
        if ladder_at(out, m) != ladder_for(m): out.insert(0, {**m.rule, "ladder": ladder_for(m)})
    return out
