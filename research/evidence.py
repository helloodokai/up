"""Published results of many tests, matched to the models they are about and put on one scale. Pure."""
import re
from html.parser import HTMLParser
from math import log
from statistics import mean, median, pstdev

# Tests makers print for their own models, and how they write them. A result under any other name is not used: some are
# better when lower, and some are not tests at all. The day's report names the ones many makers use that are not here.
TESTS = {
    "mmlu-pro": r"mmlu[- ]?pro", "gpqa": r"gpqa( diamond)?", "mmmlu": r"mmmlu", "hle": r"hle( no tools)?",
    "aime 2026": r"aime ?2026( no tools)?", "livecodebench": r"livecodebench( v6)?", "mmmu-pro": r"mmmu[- ]?pro",
    "ifbench": r"ifbench", "tau2": r"tau-?2(-bench)?", "swe-bench verified": r"swe-bench verified",
    "swe-bench pro": r"swe-bench pro", "terminal-bench 2.0": r"terminal[- ]?bench 2(\.0)?", "terminal-bench 2.1": r"terminal[- ]?bench 2\.1",
    "deepswe": r"deepswe( v?1\.1)?",
}
FILLER = r"it|qat|preview|instruct|gguf|unified|dense|thinking|reasoning|hf"
EFFORT = r"\((?:x?high|max|medium|low|minimal|none|(?:no )?thinking|\d{4,8})\)"
SIZE = r"\ba?\d+(\.\d+)?b\b"
# Not the same test: with tools to help, or run by Artificial Analysis, whose results are not ours to use.
NOT_ALIKE = r"\((?:(?!no |w/o |without )[^)])*\btools?\b[^)]*\)|\baa\b|artificial analysis"
FEWEST = 5        # results a test needs before it says anything


def squash(name, sizes=True):
    """A model's name with only what tells it apart: "gemma-4-26B-A4B-it-qat" and "Gemma 4 26B A4B" are one model."""
    words = re.sub(r"[-_ ]+", " ", re.sub(EFFORT, "", name.rsplit("/", 1)[-1], flags=re.I)).lower()
    words = re.sub(rf"\b({FILLER})\b", " ", words)
    if not sizes: words = re.sub(SIZE, " ", words)
    return re.sub(r"[^a-z0-9.]", "", words)


def same_names(names):
    """{short: full} for models some people name without the size, where there is only one it can be."""
    full = {}
    for n in names: full.setdefault(squash(n, sizes=False), set()).add(squash(n))
    return {short: next(iter(rest)) for short, found in full.items() if short in found and len(rest := found - {short}) == 1}


class _Tables(HTMLParser):
    def __init__(self): super().__init__(); self.found, self.cell, self.span = [], None, 1

    def handle_starttag(self, tag, attrs):
        if tag == "table": self.found.append([])
        elif tag == "tr" and self.found: self.found[-1].append([])
        elif tag in ("td", "th") and self.found and self.found[-1]: self.cell, self.span = "", int(dict(attrs).get("colspan") or 1)
        elif tag == "br" and self.cell is not None: self.cell += " "

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.found[-1][-1] += [self.cell.strip()] + [""] * (self.span - 1)
            self.cell = None

    def handle_data(self, text):
        if self.cell is not None: self.cell += text


def tables(card):
    """Every table on a model's page, written in Markdown or HTML, as rows of cells."""
    parser = _Tables()
    parser.feed(card)
    out, current = parser.found, []
    for line in [*card.splitlines(), ""]:
        if line.strip().startswith("|"):
            cells = [re.sub(r"<[^>]+>|\*\*|__", " ", c).strip() for c in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-+:?", c) for c in cells): current.append(cells)
        elif current: out.append(current); current = []
    return out


def _own_column(head, model):
    """Which column is the model's: under its full name, or without the size if no other has that name."""
    names = [squash(c) for c in head]
    for wanted in (squash(model), squash(model, sizes=False)):
        if wanted and names.count(wanted) == 1: return names.index(wanted)
    return None


def _own_rows(card, model):
    """(test, number) from the model's own column of each table on its page."""
    for table in tables(card):
        for at, head in enumerate(table[:2]):
            column = _own_column(head, model)
            if column is None: continue
            for row in table[at + 1:]:
                number = re.fullmatch(r"[^\d-]{0,3}(\d+(?:\.\d+)?)\s*%?[^\d]{0,3}", row[column].strip()) if len(row) > column else None
                if number: yield " ".join(row[0].lower().split()), float(number[1])
            break


def _known(test):
    """Which of our tests it is, or None. Makers put what it measures in front and how they ran it behind, in brackets."""
    if re.search(NOT_ALIKE, test): return None
    plain = re.sub(r"\s*\([^)]*\)", "", test).strip()
    return next((name for name, pattern in TESTS.items() if re.fullmatch(rf"(.*[^\w.-])?{pattern}", plain)), None)


def own_results(card, model):
    """{test: percent} a maker gives for its own model. What it says of other people's is left alone."""
    return {_known(t): v * 100 if v <= 1 else v for t, v in _own_rows(card, model) if _known(t) and v <= 100}


def unknown_tests(card, model): return {t for t, _ in _own_rows(card, model) if t and not _known(t)}


def spread_out(percent):
    """Percentages bunch up near the ends: from 90 to 95 is a bigger step than from 50 to 55."""
    p = min(max(percent, 1), 99)
    return log(p / (100 - p))


def gather(boards, results, models=()):
    """{test: {model: score}}, by squashed name. `boards` are ratings; `results` are percentages, [(test, model, percent)].
    `models` are full names, sizes and all."""
    known = same_names([n for board in boards.values() for n in board] + [m for _, m, _ in results] + list(models))
    called = lambda name: known.get(squash(name), squash(name))
    table = {}
    for test, board in boards.items():
        for name, v in board.items():      # one model at several settings counts at its best
            row = table.setdefault(test, {})
            row[called(name)] = max(v, row.get(called(name), v))
    several = {}
    for test, model, percent in results: several.setdefault(test, {}).setdefault(called(model), []).append(spread_out(percent))
    return table | {test: {m: median(v) for m, v in row.items()} for test, row in several.items()}


def one_scale(table):
    """{model: {test: score}}: 0 is the average of today's open models and 1 is well above. A model needs two results, and
    must be in the better half where it has been compared with the rest, or yesterday's models would set the scale."""
    rows = {}
    for test, board in table.items():
        for m, v in board.items(): rows.setdefault(m, {})[test] = v
    middle = {t: median(table[t].values()) for t in ("reasoning", "chat") if table.get(t)}
    def of_today(row): return not middle.keys() & row.keys() or any(row.get(t, m - 1) >= m for t, m in middle.items())
    rows = {m: row for m, row in rows.items() if len(row) > 1 and of_today(row)}
    scale = {}
    for test in table:
        values = [row[test] for row in rows.values() if test in row]
        if len(values) >= FEWEST: scale[test] = mean(values), pstdev(values) or 1
    return {m: {t: (v - scale[t][0]) / scale[t][1] for t, v in row.items() if t in scale} for m, row in rows.items()}
