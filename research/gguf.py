"""Reads the start of a GGUF model file: enough to tell how much of it is read for each token. Pure."""
import re, struct

NUMBERS = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "B", 10: "Q", 11: "q", 12: "d"}
TEXT, LIST = 8, 9
# Designs llama.cpp runs at about half the speed their size says, on every machine somebody has published. Inkling 2 Mini:
# 52 tokens a second on an RTX 3090 and 64 on an RX 7900 XTX (huggingface.co/unsloth/Inkling-2-Mini-GGUF/discussions/7).
HARD_WORK = {"inkling2_loop": 2}


class _TooShort(Exception): pass


class _Reader:
    def __init__(self, data): self.data, self.at = data, 0

    def take(self, n):
        if self.at + n > len(self.data): raise _TooShort
        self.at += n
        return self.data[self.at - n:self.at]

    def number(self, kind): return struct.unpack("<" + NUMBERS[kind], self.take(struct.calcsize(NUMBERS[kind])))[0]

    def text(self): return self.take(self.number(10)).decode(errors="replace")

    def value(self, kind):
        if kind == TEXT: return self.text()
        if kind != LIST: return self.number(kind)
        inside, count = self.number(4), self.number(10)
        if inside in NUMBERS: self.take(struct.calcsize(NUMBERS[inside]) * count)
        else:
            for _ in range(count): self.value(inside)
        return None


def parse(data, total):
    """(facts, {part: bytes}) from the first bytes of a file `total` long. None when that is not yet the whole header."""
    r = _Reader(data)
    try:
        if r.take(4) != b"GGUF": raise ValueError("not a GGUF file")
        r.number(4)
        parts, facts = r.number(10), r.number(10)
        meta = {}
        for _ in range(facts):
            name = r.text()
            meta[name] = r.value(r.number(4))
        starts = []
        for _ in range(parts):
            name = r.text()
            r.take(8 * r.number(4) + 4)
            starts.append((r.number(10), name))
    except _TooShort: return None
    step = meta.get("general.alignment", 32)
    starts.sort()
    ends = [at for at, _ in starts[1:]] + [total - -(-r.at // step) * step]
    return meta, {name: end - at for (at, name), end in zip(starts, ends)}


def reads(headers):
    """Bytes read for each token, from the headers of all of a model's files. A few experts of many are asked each time,
    tables are looked up in and not read through, and looped layers are read once each time round."""
    meta = {k: v for m, _ in headers for k, v in m.items()}
    parts = {k: v for _, p in headers for k, v in p.items()}
    kind = meta["general.architecture"]
    fact = lambda name, otherwise: meta.get(f"{kind}.{name}") or otherwise
    share = fact("expert_used_count", 1) / fact("expert_count", 1)
    looped = range(fact("loop.start", 0), fact("loop.end", 0))
    def read(name, size):
        if name.startswith("per_layer_token_embd") or (name.startswith("token_embd") and "output.weight" in parts): return 0
        layer = re.match(r"blk\.(\d+)\.", name)
        times = fact("loop.count", 1) if layer and int(layer[1]) in looped else 1
        return size * times * (share if "_exps" in name else 1)
    return round(HARD_WORK.get(kind, 1) * sum(read(n, s) for n, s in parts.items()))
