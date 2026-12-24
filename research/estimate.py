"""Works out the scores nobody has published for a model from the ones somebody has. Pure.

Models good at one test tend to be good at others like it. This learns how the tests go together from the models that
have taken many: each test is a mix of two hidden talents, plus luck (factor analysis, fitted by EM, which does not mind
gaps). It says how sure it is, and `trust` checks that against scores it has not been shown."""
from dataclasses import dataclass
from math import sqrt
from statistics import mean

SKILLS = ("chat", "writing", "images", "coding", "agents", "reasoning")
# From the same people at the same time, so hidden together when checking.
SOURCES = (("chat", "writing", "languages", "facts"), ("images", "documents"), ("coding",), ("agents",), ("reasoning",))
TALENTS = 2                            # three were no better, and less steady when a few models are left out
ROUNDS = 40
WIDER = 1.2                            # a maker's own results alone are a little less sure than they look


def solve(a, b):
    """x in a·x = b, for small matrices."""
    n, rows = len(a), [[*r, *s] for r, s in zip(a, b)]
    for i in range(n):
        best = max(range(i, n), key=lambda r: abs(rows[r][i]))
        rows[i], rows[best] = rows[best], rows[i]
        rows[i] = [v / rows[i][i] for v in rows[i]]
        rows = [r if j == i else [v - r[i] * w for v, w in zip(r, rows[i])] for j, r in enumerate(rows)]
    return [r[n:] for r in rows]


def dot(a, b): return sum(x * y for x, y in zip(a, b))


@dataclass(frozen=True)
class Test:
    middle: float
    weights: tuple       # how much of each talent it takes
    luck: float          # variance


@dataclass(frozen=True)
class Score:
    mean: float
    sd: float
    measured: bool

    @property
    def careful(self): return self.mean if self.measured else self.mean - self.sd


@dataclass(frozen=True)
class Tests:
    tests: dict

    def talents(self, row):
        """A model's talents from the results it has: the likeliest, and the covariance of the doubt."""
        known = [(self.tests[t], v) for t, v in row.items() if t in self.tests]
        span = range(TALENTS)
        a = [[(i == j) + sum(t.weights[i] * t.weights[j] / t.luck for t, _ in known) for j in span] for i in span]
        doubt = solve(a, [[float(i == j) for j in span] for i in span])
        pull = [sum(t.weights[i] * (v - t.middle) / t.luck for t, v in known) for i in span]
        return [dot(r, pull) for r in doubt], doubt

    def guess(self, row, test):
        t, (likely, doubt) = self.tests[test], self.talents(row)
        spread = dot(t.weights, [dot(r, t.weights) for r in doubt])
        return Score(t.middle + dot(t.weights, likely), WIDER * sqrt(spread + t.luck), False)


def _refit(old, seen):
    """One test again, from each model's result and talents. Held near a plain start, so five results cannot run wild."""
    n = TALENTS + 1
    a = [[0.0] * n for _ in range(n)]
    b = [[0.0] for _ in range(n)]
    a[0][0] = 0.05
    for i in range(1, n): a[i][i] = old.luck
    b[1][0] = old.luck * 0.8
    for v, likely, doubt in seen:
        g = [1.0, *likely]
        for i in range(n):
            b[i][0] += g[i] * v
            for j in range(n): a[i][j] += g[i] * g[j] + (doubt[i - 1][j - 1] if i and j else 0)
    middle, *weights = (r[0] for r in solve(a, b))
    off = sum((v - middle - dot(weights, likely)) ** 2 + dot(weights, [dot(r, weights) for r in doubt]) for v, likely, doubt in seen)
    return Test(middle, tuple(weights), (off + 0.6) / (len(seen) + 4))


def fit(rows):
    """What each test takes, learnt from {model: {test: score}}."""
    names = sorted({t for row in rows.values() for t in row})
    model = Tests({t: Test(0.0, (0.8, 0.3 if i % 2 else -0.3), 0.3) for i, t in enumerate(names)})
    for _ in range(ROUNDS):
        talents = {m: model.talents(row) for m, row in rows.items()}
        model = Tests({t: _refit(model.tests[t], [(row[t], *talents[m]) for m, row in rows.items() if t in row]) for t in names})
    return model


def skills(model, row):
    """{skill: Score}: measured where somebody has, worked out where nobody has."""
    return {s: Score(row[s], 0.0, True) if s in row else model.guess(row, s) for s in SKILLS if s in model.tests}


@dataclass(frozen=True)
class Trust:
    hidden: int
    error: float             # typical, on the scores that were hidden
    knowing_nothing: float   # the same for always saying "average"
    in_range: float          # how often the truth was in the range it was 80% sure of


def trust_the_maker(rows):
    """The same when there is nothing but the maker's own results, as for most small models."""
    return trust(rows, [sum(SOURCES, ())])


def trust(rows, sources=SOURCES, folds=4):
    """Hides scores that are known, one source and a quarter of the models at a time, and works them out again."""
    off = []
    for group in map(set, sources):
        having = sorted(m for m, row in rows.items() if group & set(SKILLS) & row.keys() and len(row.keys() - group) >= 3)
        for fold in range(folds):
            hidden = having[fold::folds]
            shown = {m: {t: v for t, v in row.items() if t not in group} if m in hidden else row for m, row in rows.items()}
            model = fit(shown)
            off += [(rows[m][s], model.guess(shown[m], s)) for m in hidden for s in group & set(SKILLS) & rows[m].keys()]
    if not off: return None
    miss = lambda errors: sqrt(mean(e * e for e in errors))
    return Trust(len(off), miss(v - g.mean for v, g in off), miss(v for v, _ in off), mean(abs(v - g.mean) < 1.28 * g.sd for v, g in off))
