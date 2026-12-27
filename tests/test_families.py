"""Every kind of question is checked by a second road: the numbers are read back from the words
of the question, as a student reads them, and the result is worked out another way (the schedule
one time unit at a time, the binomial by listing every sequence, integrals by summing strips,
moments by listing cases)."""

import itertools
import math
import re
from functools import cache

import pytest

from sinavkampi.families import BY_KEY, FAMILIES, build, families_of

SEEDS = range(200)
POLICIES = ("fcfs", "sjf", "srtf", "priority", "rr")
KINDS = [
    (f.key, level, form)
    for f in FAMILIES
    for level in ("medium", "hard")
    for form in f.forms(level)
]


def number(text: str) -> float:
    return float(text.replace("−", "-").replace(",", "."))


def first(pattern: str, text: str) -> float:
    return number(re.search(pattern, text)[1])


def average(values) -> float:
    return sum(values) / len(values)


# --- processor scheduling: the processor run one time unit at a time ------------------------

NUMBER = r"(\d+(?:,\d+)?)"
NAMED = {
    "fcfs": "fcfs",
    "sjf": "kesmeyen sjf",
    "srtf": "srtf",
    "priority": "kesmeyen öncelikli",
    "rr": "round robin",
}


def ticks(table: dict, policy: str, quantum: int = 0):
    """Who has the processor in each time unit, and when each process first ran and ended."""
    left = {n: b for n, (_, b, _) in table.items()}
    line, start, end, queue, running, used, now = [], {}, {}, [], None, 0, 0
    while len(end) < len(table):
        queue += [n for n, (a, _, _) in table.items() if a == now]
        if policy == "rr" and running and used == quantum:
            queue.append(running)
            running = None
        if policy == "srtf" and running:
            queue.append(running)
            running = None
        if running is None and queue:
            key = {
                "sjf": lambda n: table[n][1],
                "srtf": lambda n: (left[n], table[n][0]),
                "priority": lambda n: table[n][2],
            }.get(policy)
            running = min(queue, key=key) if key else queue[0]
            queue.remove(running)
            used = 0
        line.append(running)
        if running is None:  # only while trying values for an unknown running time
            now += 1
            continue
        start.setdefault(running, now)
        left[running] -= 1
        used += 1
        now += 1
        if not left[running]:
            end[running] = now
            running = None
    return line, start, end


def table_of_processes(prompt: str) -> dict:
    rows = re.findall(
        r"^(P\d): geliş (\d+), işlemci süresi (\d+|x)(?:, öncelik (\d+))?", prompt, re.M
    )
    return {n: (int(a), b if b == "x" else int(b), int(p or 0)) for n, a, b, p in rows}


def measures(table: dict, policy: str, quantum: int = 0) -> dict:
    line, start, end = ticks(table, policy, quantum)
    return {
        "line": line,
        "end": end,
        "wait": {n: end[n] - a - b for n, (a, b, _) in table.items()},
        "turnaround": {n: end[n] - a for n, (a, _, _) in table.items()},
        "response": {n: start[n] - a for n, (a, _, _) in table.items()},
    }


def expected_scheduling(key: str, form: str, prompt: str):
    table = table_of_processes(prompt)
    assert len(table) == 4
    got = re.search(r"[Zz]aman dilimi (\d+)", prompt)
    quantum = int(got[1]) if got else 0
    if form == "quanta":
        small, large = re.search(r"Zaman dilimi (\d+) ile (\d+)", prompt).groups()
        averages = [
            average(measures(table, "rr", int(q))["turnaround"].values()) for q in (small, large)
        ]
        return abs(averages[0] - averages[1])
    if form == "unknown":
        name = next(n for n, row in table.items() if row[1] == "x")
        target = first(r"Ortalama bekleme süresi " + NUMBER + " olduğuna", prompt)
        fits = []
        for x in range(1, 25):
            tried = table | {name: (table[name][0], x, table[name][2])}
            if abs(average(measures(tried, key, quantum)["wait"].values()) - target) < 1e-9:
                fits.append(x)
        assert len(fits) == 1, (fits, prompt)
        return fits[0]
    if form == "newcomer":
        at, burst = re.search(r"Sisteme (\d+)\. anda işlemci süresi (\d+)", prompt).groups()
        table["P5"] = (int(at), int(burst), 0)
    m = measures(table, key, quantum)
    assert None not in m["line"], ("the processor is never idle", prompt)
    if form in ("wait", "turnaround", "response"):
        return average(m[form].values())
    if form == "newcomer":
        return average(m["wait"].values())
    if form == "finish":
        return m["end"][re.search(r"(P\d) süreci hangi anda", prompt)[1]]
    if form in ("longest", "spread"):
        worst = max(m["wait"], key=m["wait"].get)
        assert list(m["wait"].values()).count(m["wait"][worst]) == 1 or form == "spread"
        return worst if form == "longest" else m["wait"][worst] - average(m["wait"].values())
    if form == "running":
        return m["line"][int(re.search(r"(\d+) ile \d+ anları", prompt)[1])]
    if form == "compare":
        others = [p for p in POLICIES if p != key and NAMED[p] in prompt.lower()]
        assert len(others) == 1, prompt
        other = measures(table, others[0], quantum)["wait"]
        return abs(average(m["wait"].values()) - average(other.values()))
    cost = first(NUMBER + " birim zaman alıyor", prompt)
    changes = [i for i in range(1, len(m["line"])) if m["line"][i] != m["line"][i - 1]]
    if form == "efficiency":
        return len(m["line"]) / (len(m["line"]) + cost * len(changes))
    assert form == "overhead"
    return average([end + cost * sum(c < end for c in changes) for end in m["end"].values()])


# --- probability ----------------------------------------------------------------------------


def expected_bayes(form: str, prompt: str) -> float:
    head, tail = re.split(r"(?:Hatalı parça|İstenmeyen e-posta|Geç teslim) oranları:", prompt)
    shares = {n: number(v) / 100 for n, v in re.findall(r"(\w) için %(\d+(?:,\d+)?)", head)}
    rates = {n: number(v) / 100 for n, v in re.findall(r"(\w) için %(\d+(?:,\d+)?)", tail)}
    assert sum(shares.values()) == pytest.approx(1)
    if form == "rate":
        one = re.search(r"; (\w) için bilinmiyor", prompt)[1]
        posterior = first(r"olma olasılığı (0,\d+)", prompt)
        # search for the rate that gives this posterior
        low, high = 0.0, 1.0
        rest = sum(shares[n] * rates[n] for n in rates)
        for _ in range(60):
            middle = (low + high) / 2
            mine = shares[one] * middle
            low, high = (middle, high) if mine / (mine + rest) < posterior else (low, middle)
        return low
    # a hundred thousand parts, counted
    made = {n: 100_000 * shares[n] for n in shares}
    bad = {n: made[n] * rates[n] for n in shares}
    if form == "total":
        return sum(bad.values()) / 100_000
    if form == "sound":
        return sum(made[n] - bad[n] for n in shares) / 100_000
    if form == "joint":
        return bad[re.search(r"hem (\w) \S+ (?:gelmiş|yollanmış)", prompt)[1]] / 100_000
    if form == "twice":
        one = re.search(r"(?:makinenin|sunucunun|firmanın) (\w) olma", prompt)[1]
        both = {n: bad[n] * rates[n] for n in shares}
        return both[one] / sum(both.values())
    one = re.search(r"Bu \S+ (\w) \S+ (?:gelme|gelmiş|yollanmış)", prompt)[1]
    if form == "good":
        return (made[one] - bad[one]) / sum(made[n] - bad[n] for n in shares)
    assert form == "posterior"
    return bad[one] / sum(bad.values())


@cache
def sequences(n: int) -> tuple:
    counts = [0] * (n + 1)
    for outcome in itertools.product((0, 1), repeat=n):
        counts[sum(outcome)] += 1
    return tuple(counts)


def expected_binomial(form: str, prompt: str) -> float:
    if form == "size":
        p = first(r"başarı olasılığı " + NUMBER + " ve", prompt)
        goal = first(r"görme olasılığının " + NUMBER, prompt)
        trials, none = 0, 1.0
        while 1 - none < goal:
            trials, none = trials + 1, none * (1 - p)
        return trials
    if "seçenekli" in prompt:
        m, n = (int(x) for x in re.search(r"(\d+) seçenekli (\d+) soruyu", prompt).groups())
        p = 1 / m
    else:
        p = first(r"olasılığı " + NUMBER if "atışlar" in prompt else NUMBER + " olasılıkla", prompt)
        n = int(re.search(r"(\d+) (?:ürün inceleniyor|atış kullanıyor)", prompt)[1])
    pmf = [sequences(n)[i] * p**i * (1 - p) ** (n - i) for i in range(n + 1)]
    if form == "spread":
        mean = sum(i * q for i, q in enumerate(pmf))
        return math.sqrt(sum((i - mean) ** 2 * q for i, q in enumerate(pmf)))
    if form == "between":
        low, high = re.search(r"En az (\d+), en çok (\d+)", prompt).groups()
        return sum(pmf[int(low) : int(high) + 1])
    k = int(re.search(r"(?:[Ee]n az|[Tt]am olarak) (\d+) (?!bir)", prompt)[1])
    if form == "at_least":
        return sum(pmf[k:])
    if form == "given":
        return pmf[k] / sum(pmf[1:])
    assert form == "exactly"
    return pmf[k]


def poisson(mean: float, k: int) -> float:
    """The same count as a binomial with very many very short moments."""
    moments = 2_000_000
    p = mean / moments
    term = math.exp(moments * math.log1p(-p))
    for i in range(k):
        term *= (moments - i) / (i + 1) * p / (1 - p)
    return term


def expected_poisson(form: str, prompt: str) -> float:
    if form == "rate":
        minutes = first(r"(\d+) dakikalık", prompt)
        none = first(r"gelmeme olasılığı (0,\d+)", prompt)
        return min(range(1, 80), key=lambda rate: abs(poisson(rate * minutes / 60, 0) - none))
    rate = first(r"saatte ortalama (\d+)", prompt)
    if form == "windows":
        early = first(r"İlk (\d+) dakikada", prompt)
        late = first(r"izleyen (\d+) dakikada", prompt)
        return poisson(rate * early / 60, 0) * (1 - poisson(rate * late / 60, 0))
    mean = rate * first(r"(\d+) dakikada", prompt) / 60
    if form == "some":
        return 1 - poisson(mean, 0)
    if form == "few":
        return poisson(mean, 0) + poisson(mean, 1)
    k = int(re.findall(r"(?:[Ee]n az|[Tt]am olarak) (\d+)", prompt)[-1])
    if form == "at_least":
        return 1 - sum(poisson(mean, i) for i in range(k))
    if form == "given":
        return poisson(mean, k) / (1 - poisson(mean, 0))
    assert form == "exactly"
    return poisson(mean, k)


def strips(f, low: float, high: float, count: int = 4000) -> float:
    step = (high - low) / count
    return sum(f(low + (i + 0.5) * step) for i in range(count)) * step


def lasting(mean: float, t: float, count: int = 4000) -> float:
    return 1 - strips(lambda x: math.exp(-x / mean) / mean, 0, t, count)


def expected_exponential(form: str, prompt: str) -> float:
    if form == "known":
        a, given, b = re.search(
            r"(\d+) aydan uzun çalışma olasılığı (0,\d+)\. (\d+) aydan", prompt
        ).groups()
        return number(given) ** (int(b) / int(a))
    if form == "system":
        one, two = (number(x) for x in re.search(r"(\d+) ve (\d+) ay", prompt).groups())
        t = first(r"(\d+) aydan uzun", prompt)
        p, q = lasting(one, t), lasting(two, t)
        return p * q if "ikisinin de" in prompt else p * q + p * (1 - q) + (1 - p) * q
    mean = first(r"ortalaması (\d+) ay", prompt)
    if form == "lasts":
        return lasting(mean, first(r"(?:En|en) az (\d+) ay", prompt))
    if form == "before":
        return 1 - lasting(mean, first(r"(\d+) aydan önce", prompt))
    if form == "span":
        a, b = (number(x) for x in re.search(r"Ömrün (\d+) ile (\d+) ay", prompt).groups())
        return lasting(mean, a) - lasting(mean, b)
    if form == "range":
        a = first(r"(\d+) aydan uzun çalıştığı", prompt)
        b = first(r"(\d+)\. aydan önce", prompt)
        return (lasting(mean, a) - lasting(mean, b)) / lasting(mean, a)
    assert form == "time"
    keep = first(r"%(\d+) kadarının", prompt) / 100
    low, high = 0.0, 500.0
    for _ in range(40):
        middle = (low + high) / 2
        low, high = (middle, high) if lasting(mean, middle, 1000) > keep else (low, middle)
    return low


def expected_uniform(form: str, prompt: str) -> float:
    a, b = (int(x) for x in re.search(r"\[(\d+), (\d+)\]", prompt).groups())
    width = 100
    points = [a + (i + 0.5) / width for i in range((b - a) * width)]
    if form == "moment":
        mean = average(points)
        return average([(x - mean) ** 2 for x in points])
    if form == "square":
        return average([x * x for x in points])
    if form == "time":
        keep = first(r"%(\d+) kadarı", prompt) / 100
        return a + round((1 - keep) * len(points)) / width
    if form == "beyond":
        c = first(r"(\d+) dakikadan uzun", prompt)
        return average([x > c for x in points])
    if form == "near":
        d = first(r"en çok (\d+) dakika uzakta", prompt)
        mean = average(points)
        return average([abs(x - mean) < d for x in points])
    if form == "conditional":
        c = first(r"(\d+) dakikadır", prompt)
        d = first(r"(\d+)\. dakikadan", prompt)
        return average([x < d for x in points if x > c])
    assert form == "between"
    c, d = (number(x) for x in re.search(r"(\d+) ile (\d+) dakika", prompt).groups())
    return average([c < x < d for x in points])


def expected_density(form: str, prompt: str) -> float:
    b = first(r"0 ≤ x ≤ (\d+)", prompt)
    shape = re.search(r"f\(x\) = C·(.+?), diğer", prompt)[1]
    g = {
        "x": lambda x: x,
        "x²": lambda x: x * x,
        "x³": lambda x: x * x * x,
        f"({b:g} − x)": lambda x: b - x,
        f"({b:g} − x)²": lambda x: (b - x) * (b - x),
        f"x({b:g} − x)": lambda x: x * (b - x),
        f"x²({b:g} − x)": lambda x: x * x * (b - x),
        "(x + 1)": lambda x: x + 1,
    }[shape]
    c = 1 / strips(g, 0, b)

    def mass(low, high):
        return strips(lambda x: c * g(x), low, high)

    if form == "constant":
        return c
    if form == "median":
        low, high = 0.0, b
        for _ in range(40):
            middle = (low + high) / 2
            low, high = (middle, high) if strips(g, 0, middle, 1000) * c < 0.5 else (low, middle)
        return low
    mean = strips(lambda x: x * c * g(x), 0, b)
    if form == "mean":
        return mean
    if form == "variance":
        return strips(lambda x: (x - mean) ** 2 * c * g(x), 0, b)
    if form == "beyond_mean":
        return mass(mean, b)
    if form == "between":
        low, high = re.search(r"P\(" + NUMBER + " < X < " + NUMBER, prompt).groups()
        return mass(number(low), number(high))
    if form == "conditional":
        a = first(r"X > " + NUMBER + " olduğu", prompt)
        d = first(r"P\(X > " + NUMBER, prompt)
        return mass(d, b) / mass(a, b)
    assert form == "above"
    return mass(first(r"P\(X > " + NUMBER, prompt), b)


def distribution(prompt: str) -> dict[int, float]:
    cells = dict(re.findall(r"P\(X=(\d)\) = (k|\d+(?:,\d+)?)", prompt))
    given = {int(v): number(p) for v, p in cells.items() if p != "k"}
    for v, p in cells.items():
        if p == "k":
            given[int(v)] = 1 - sum(given.values())
    assert all(p > 0 for p in given.values()) and sum(given.values()) == pytest.approx(1)
    return given


def expected_discrete(form: str, prompt: str) -> float:
    table = distribution(prompt)

    def mean(of):
        return sum(of(v) * p for v, p in table.items())

    if form == "mean":
        return mean(lambda v: v)
    if form == "square":
        return mean(lambda v: v * v)
    if form == "variance":
        return mean(lambda v: (v - mean(lambda w: w)) ** 2)
    if form == "scaled":
        a, b = (int(x) for x in re.search(r"Y = (\d+)X \+ (\d+)", prompt).groups())
        centre = mean(lambda v: a * v + b)
        return mean(lambda v: (a * v + b - centre) ** 2)
    m = int(re.search(r"X ≥ (\d)", prompt)[1])
    if form == "tail":
        return sum(p for v, p in table.items() if v >= m)
    assert form == "given"
    return sum(v * p for v, p in table.items() if v >= m) / sum(
        p for v, p in table.items() if v >= m
    )


def cases(ex, vx, ey, vy, rho: float = 0.0):
    """Two variables with two values each have these moments: ((x, y), probability)."""
    return [
        ((ex + s * math.sqrt(vx), ey + t * math.sqrt(vy)), (1 + s * t * rho) / 4)
        for s in (-1, 1)
        for t in (-1, 1)
    ]


def moments(rows, of) -> tuple[float, float]:
    mean = sum(of(*values) * p for values, p in rows)
    return mean, sum((of(*values) - mean) ** 2 * p for values, p in rows)


def expected_linear(form: str, prompt: str) -> float:
    if form == "second":
        ex, vx = first(r"E\[X\] = (\d+)", prompt), first(r"Var\(X\) = (\d+)", prompt)
        a, b = (int(x) for x in re.search(r"Y = (\d+)X \+ (\d+)", prompt).groups())
        return average([(a * (ex + s * math.sqrt(vx)) + b) ** 2 for s in (-1, 1)])
    a, sign, b, c = re.search(r"Z = (\d+)X (\+|−) (\d+)Y \+ (\d+)", prompt).groups()
    a, b, c = int(a), int(b) * (1 if sign == "+" else -1), int(c)

    def z(x, y):
        return a * x + b * y + c

    if form == "unknown":
        vx = first(r"Var\(X\) = (\d+)", prompt)
        total = first(r"Var\(Z\) = (\d+)", prompt)
        return min(range(1, 200), key=lambda vy: abs(moments(cases(0, vx, 0, vy), z)[1] - total))
    ex, ey = first(r"E\[X\] = (\d+)", prompt), first(r"E\[Y\] = (\d+)", prompt)
    vx, vy = first(r"Var\(X\) = (\d+)", prompt), first(r"Var\(Y\) = (\d+)", prompt)
    rho = 0.0
    if form == "covariance":
        rho = first(r"Cov\(X, Y\) = (-?\d+)", prompt.replace("−", "-")) / math.sqrt(vx * vy)
    mean, variance = moments(cases(ex, vx, ey, vy, rho), z)
    if form == "mean":
        return mean
    if form == "deviation":
        return math.sqrt(variance)
    if form == "moment":
        return variance + mean**2
    assert form in ("variance", "covariance")
    return variance


EXPECTED = {
    "bayes": expected_bayes,
    "binomial": expected_binomial,
    "poisson": expected_poisson,
    "exponential": expected_exponential,
    "uniform": expected_uniform,
    "density": expected_density,
    "moments": expected_density,
    "discrete": expected_discrete,
    "linear": expected_linear,
}
# the kinds that are hard because they run backwards, though the calculation is short
INVERSE = {"unknown", "size", "rate", "time", "conditional", "near", "square", "moment"}


def test_every_family_has_a_second_road():
    assert set(BY_KEY) == {*POLICIES, *EXPECTED}


def test_every_family_asks_in_several_ways():
    for family in FAMILIES:
        if family.key == "moments":  # deliberately only the mean and variance of a density
            continue
        least_hard, least_medium = (5, 3) if family.key in POLICIES else (3, 2)
        assert len(family.hard) >= least_hard, family.key
        assert len(family.medium) >= least_medium, family.key
        assert family.shows[1] in family.forms(family.shows[0]), family.key


@pytest.mark.parametrize("key,level,form", KINDS)
def test_the_answer_is_right_for_two_hundred_draws(key, level, form):
    for seed in SEEDS:
        problem = build(key, level, seed, form=form)
        if key in POLICIES:
            expected = expected_scheduling(key, form, problem.prompt)
        else:
            expected = EXPECTED[key](form, problem.prompt)
        if isinstance(expected, str):  # answered by the name of a process
            assert problem.answer == expected, (seed, problem.prompt)
        else:  # the answer is printed with four decimals
            assert number(problem.answer) == pytest.approx(expected, abs=2e-4), (
                seed,
                problem.prompt,
            )
            assert problem.steps[-1]["value"] == problem.answer, seed
            assert key == "linear" or all(number(o) >= 0 for o in problem.options), seed
        assert len(set(problem.options)) == 4 and problem.answer in problem.options, seed
        assert set(problem.notes) == set(problem.options) - {problem.answer}, seed
        if level == "hard" and form not in INVERSE and key not in POLICIES:
            assert len(problem.steps) >= (2 if key == "exponential" else 3), seed
        assert problem.form == form and all(step["say"] for step in problem.steps), seed
        assert not re.search(r"None|\bnan\b|\{|\}|\d\.\d", problem.prompt), problem.prompt


@pytest.mark.parametrize("key", [f.key for f in FAMILIES if f.key in POLICIES])
def test_a_schedule_is_drawn_above_the_steps_that_read_it(key):
    for level in ("medium", "hard"):
        for form in BY_KEY[key].forms(level):
            drawn = [s["gantt"] for s in build(key, level, 5, form=form).steps if "gantt" in s]
            assert drawn, form
            said = " ".join(s["say"] for s in build(key, level, 5, form=form).steps)
            for schedule in drawn:
                # what the strip shows, a screen reader is told in words
                assert all(f"{name} ({a}–{b})" in said for name, a, b in schedule), form
                assert schedule[0][1] == 0
                assert all(a[2] == b[1] for a, b in itertools.pairwise(schedule)), form


@pytest.mark.parametrize("key,level,form", KINDS)
def test_the_same_seed_gives_the_same_question_in_both_languages(key, level, form):
    turkish = build(key, level, 7, form=form)
    assert turkish == build(key, level, 7, form=form)
    english = build(key, level, 7, "English", form=form)
    assert english.prompt != turkish.prompt
    words = [english.prompt, *english.notes.values(), *(s["say"] for s in english.steps)]
    assert not re.search(r"[çğıöşüÇĞİÖŞÜ]", " ".join(words)), words


def keys(title: str, note: str = "") -> list[str]:
    return [f.key for f in families_of(title, note)]


def test_a_part_about_the_expected_value_gets_its_mean_and_variance():
    title = "Beklenen değer ve varyans"
    assert keys(title, "E[X] = ∫ x · f(x) dx ve Var(X) = E[X^2] − (E[X])^2") == ["moments"]
    assert keys(title, "E[X] = Σ x · P(X = x)") == ["discrete"]


def test_a_topic_gets_the_families_its_own_text_names():
    assert keys("Round Robin Çizelgeleme") == ["rr"]
    assert keys("Shortest Remaining Time First (SRTF)") == ["srtf"]
    assert keys("Bayes Teoremi") == ["bayes"]
    assert keys("Örnek 3", "Toplam olasılık kuralını kullanarak bulunuz.") == ["bayes"]
    assert keys("Üstel Dağılım") == ["exponential"]
    assert keys("CPU Zamanlama", "FCFS ve SJF algoritmaları karşılaştırılır.") == ["fcfs", "sjf"]
    assert keys("Beklenen Değer", "Bağımsız değişkenlerin toplamının varyansı") == ["linear"]


@pytest.mark.parametrize(
    "note",
    [
        "Bir değişkenin önceliği parantezle değiştirilir.",  # operator precedence
        "Binomial coefficient and Pascal's triangle.",
        "Verileri diske üstel artan bloklar halinde yazar.",
        "Fonksiyonel bağımlılık bir ilişkideki belirleyicileri anlatır.",
        "Kernel, donanım ile uygulamalar arasında durur.",
    ],
)
def test_a_note_about_something_else_gets_none(note):
    assert keys("Giriş", note) == []


def test_a_title_of_another_subject_is_not_overruled_by_its_text():
    assert keys("Normal Rastgele Değişken", "Binom dağılımına yaklaşım.") == []
    assert keys("Moment Üreten Fonksiyonlar", "Poisson ve binom için.") == []
