"""Every family is checked by a second road: the numbers are read back from the words of the
question, as a student reads them, and the result is worked out another way (the schedule one
time unit at a time, the binomial by listing every sequence, integrals by summing strips)."""

import itertools
import math
import re
from functools import cache

import pytest

from sinavkampi.families import BY_KEY, FAMILIES, build, families_of

SEEDS = range(200)
POLICIES = ("fcfs", "sjf", "srtf", "priority", "rr")


def number(text: str) -> float:
    return float(text.replace("−", "-").replace(",", "."))


def found(pattern: str, text: str) -> list[float]:
    return [number(x) for x in re.findall(pattern, text)]


def ticks(processes: dict, policy: str, quantum: int = 0) -> dict[str, int]:
    """Waiting times, found by running the processor one time unit at a time."""
    left = {n: b for n, (_, b, _) in processes.items()}
    end, queue, running, used, now = {}, [], None, 0, 0
    while len(end) < len(processes):
        queue += [n for n, (a, _, _) in processes.items() if a == now]
        if policy == "rr" and running and used == quantum:
            queue.append(running)
            running = None
        if policy == "srtf" and running:
            queue.append(running)
            running = None
        if running is None and queue:
            key = {
                "sjf": lambda n: processes[n][1],
                "srtf": lambda n: (left[n], processes[n][0]),
                "priority": lambda n: processes[n][2],
            }.get(policy)
            running = min(queue, key=key) if key else queue[0]
            queue.remove(running)
            used = 0
        assert running, "the processor is never idle"
        left[running] -= 1
        used += 1
        now += 1
        if not left[running]:
            end[running] = now
            running = None
    return {n: end[n] - a - b for n, (a, b, _) in processes.items()}


def processes_of(prompt: str) -> dict:
    rows = re.findall(
        r"^(P\d): geliş (\d+), işlemci süresi (\d+)(?:, öncelik (\d+))?", prompt, re.M
    )
    return {n: (int(a), int(b), int(p or 0)) for n, a, b, p in rows}


def quantum_of(prompt: str) -> int:
    got = re.search(r"[Zz]aman dilimi (\d+)", prompt)
    return int(got[1]) if got else 0


def average(values) -> float:
    return sum(values) / len(values)


def expected_scheduling(key: str, level: str, prompt: str) -> float:
    table, quantum = processes_of(prompt), quantum_of(prompt)
    assert len(table) == 4
    waited = ticks(table, key, quantum)
    if level == "medium":
        if "tamamlanma süresi" in prompt:
            return average([waited[n] + table[n][1] for n in table])
        return average(waited.values())
    named = {
        "fcfs": "FCFS",
        "sjf": "kesmeyen SJF",
        "srtf": "SRTF",
        "priority": "kesmeyen öncelikli",
        "rr": "Round Robin",
    }
    others = [p for p in POLICIES if p != key and named[p].lower() in prompt.lower()]
    assert len(others) == 1, prompt
    return abs(average(waited.values()) - average(ticks(table, others[0], quantum).values()))


def expected_bayes(level: str, prompt: str) -> float:
    head, tail = re.split(r"(?:Hatalı parça|İstenmeyen e-posta|Geç teslim) oranları:", prompt)
    shares = dict(re.findall(r"(\w) için %(\d+(?:,\d+)?)", head))
    rates = dict(re.findall(r"(\w) için %(\d+(?:,\d+)?)", tail))
    assert round(sum(map(number, shares.values()))) == 100
    # ten thousand parts, counted
    bad = {n: 100 * number(shares[n]) * number(rates[n]) / 100 for n in shares}
    if level == "medium":
        return sum(bad.values()) / 10_000
    one = re.search(r"Bu \S+ (\w) \S+ (?:gelme|gelmiş|yollanmış)", prompt)[1]
    return bad[one] / sum(bad.values())


@cache
def sequences(n: int) -> tuple:
    counts = [0] * (n + 1)
    for outcome in itertools.product((0, 1), repeat=n):
        counts[sum(outcome)] += 1
    return tuple(counts)


def expected_binomial(level: str, prompt: str) -> float:
    if "seçenekli" in prompt:
        m, n = (
            int(x) for x in re.search(r"her biri (\d+) seçenekli (\d+) soruyu", prompt).groups()
        )
        p = 1 / m
    else:
        p = number(
            re.search(r"olasılığı (\d+(?:,\d+)?)|(\d+(?:,\d+)?) olasılıkla", prompt).group(1, 2)[0]
            or re.search(r"(\d+(?:,\d+)?) olasılıkla", prompt)[1]
        )
        n = int(re.search(r"(\d+) (?:ürün inceleniyor|atış kullanıyor)", prompt)[1])
    k = int(re.search(r"(?:[Ee]n az|[Tt]am olarak) (\d+)", prompt)[1])
    wanted = range(k, n + 1) if level == "hard" else [k]
    return sum(sequences(n)[i] * p**i * (1 - p) ** (n - i) for i in wanted)


def expected_poisson(level: str, prompt: str) -> float:
    rate = int(re.search(r"saatte ortalama (\d+)", prompt)[1])
    minutes = int(re.search(r"(\d+) dakikada", prompt)[1])
    k = int(re.search(r"(?:[Ee]n az|[Tt]am olarak) (\d+)", prompt)[1])
    # the same count as a binomial with very many very short moments
    moments = 2_000_000
    p = rate * minutes / 60 / moments
    term, below, at = math.exp(moments * math.log1p(-p)), 0.0, 0.0
    for i in range(k + 1):
        if i == k:
            at = term
        else:
            below += term
        term *= (moments - i) / (i + 1) * p / (1 - p)
    return 1 - below if level == "hard" else at


def strips(f, low: float, high: float, count: int = 4000) -> float:
    step = (high - low) / count
    return sum(f(low + (i + 0.5) * step) for i in range(count)) * step


def expected_exponential(level: str, prompt: str) -> float:
    if level == "medium":
        mean = number(re.search(r"ortalaması (\d+) ay", prompt)[1])
        t = number(re.search(r"(?:En|en) az (\d+) ay", prompt)[1])
        return 1 - strips(lambda x: math.exp(-x / mean) / mean, 0, t)
    first, second = (number(x) for x in re.search(r"(\d+) ve (\d+) ay", prompt).groups())
    t = number(re.search(r"(\d+) aydan uzun", prompt)[1])
    p = 1 - strips(lambda x: math.exp(-x / first) / first, 0, t)
    q = 1 - strips(lambda x: math.exp(-x / second) / second, 0, t)
    if "ikisinin de" in prompt:
        return p * q
    return p * q + p * (1 - q) + (1 - p) * q


def expected_uniform(level: str, prompt: str) -> float:
    a, b = found(r"\d+", re.search(r"\[(\d+, \d+)\]", prompt)[1])
    width = 1000
    points = [a + (i + 0.5) / width for i in range(int((b - a) * width))]
    if level == "hard":
        c = number(re.search(r"(\d+) dakikadır", prompt)[1])
        d = number(re.search(r"(\d+)\. dakikadan", prompt)[1])
        waiting = [x for x in points if x > c]
        return sum(x < d for x in waiting) / len(waiting)
    c, d = (number(x) for x in re.search(r"(\d+) ile (\d+) dakika", prompt).groups())
    return sum(c < x < d for x in points) / len(points)


def expected_density(level: str, prompt: str) -> float:
    b = number(re.search(r"0 ≤ x ≤ (\d+)", prompt)[1])
    shape = re.search(r"f\(x\) = C·(.+?), diğer", prompt)[1]
    g = {
        "x": lambda x: x,
        "x²": lambda x: x * x,
        f"({b:g} − x)": lambda x: b - x,
        f"x({b:g} − x)": lambda x: x * (b - x),
    }[shape]
    c = 1 / strips(g, 0, b)
    mean = strips(lambda x: x * c * g(x), 0, b)
    if "Var(X)" in prompt:
        return strips(lambda x: (x - mean) ** 2 * c * g(x), 0, b)
    edge = (
        mean
        if "P(X > E[X])" in prompt
        else number(re.search(r"P\(X > (\d+(?:,\d+)?)\)", prompt)[1])
    )
    return strips(lambda x: c * g(x), edge, b)


def table_of(prompt: str) -> dict[int, float]:
    cells = dict(re.findall(r"P\(X=(\d)\) = (k|\d+(?:,\d+)?)", prompt))
    given = {int(v): number(p) for v, p in cells.items() if p != "k"}
    for v, p in cells.items():
        if p == "k":
            given[int(v)] = 1 - sum(given.values())
    assert all(p > 0 for p in given.values())
    return given


def expected_discrete(level: str, prompt: str) -> float:
    table = table_of(prompt)
    mean = sum(v * p for v, p in table.items())
    if level == "medium":
        return mean
    return sum((v - mean) ** 2 * p for v, p in table.items())


def expected_linear(level: str, prompt: str) -> float:
    ex, vx, ey, vy = found(r"(?:E\[[XY]\]|Var\([XY]\)) = (\d+)", prompt)
    a, sign, b, c = re.search(r"Z = (\d+)X (\+|−) (\d+)Y \+ (\d+)", prompt).groups()
    a, b, c = int(a), int(b) * (1 if sign == "+" else -1), int(c)
    # two independent variables with two values each have these moments; list all four cases
    values = [
        a * (ex + s * math.sqrt(vx)) + b * (ey + t * math.sqrt(vy)) + c
        for s in (-1, 1)
        for t in (-1, 1)
    ]
    mean = average(values)
    if level == "medium":
        return mean
    return math.sqrt(average([(z - mean) ** 2 for z in values]))


EXPECTED = {
    "bayes": expected_bayes,
    "binomial": expected_binomial,
    "poisson": expected_poisson,
    "exponential": expected_exponential,
    "uniform": expected_uniform,
    "density": expected_density,
    "discrete": expected_discrete,
    "linear": expected_linear,
}


def test_every_family_has_a_second_road():
    assert set(BY_KEY) == {*POLICIES, *EXPECTED}


@pytest.mark.parametrize("level", ["medium", "hard"])
@pytest.mark.parametrize("key", [f.key for f in FAMILIES])
def test_the_answer_is_right_for_two_hundred_draws(key, level):
    for seed in SEEDS:
        problem = build(key, level, seed)
        if key in POLICIES:
            expected = expected_scheduling(key, level, problem.prompt)
        else:
            expected = EXPECTED[key](level, problem.prompt)
        # the answer is printed with four decimals
        assert number(problem.answer) == pytest.approx(expected, abs=2e-4), (seed, problem.prompt)
        assert len(set(problem.options)) == 4 and problem.answer in problem.options, seed
        assert set(problem.notes) == set(problem.options) - {problem.answer}, seed
        assert key == "linear" or all(number(o) >= 0 for o in problem.options), seed
        assert len(problem.steps) >= (3 if level == "hard" and key != "uniform" else 1), seed
        assert not re.search(r"None|nan|\{|\}|\d\.\d", problem.prompt), problem.prompt


@pytest.mark.parametrize("key", [f.key for f in FAMILIES])
def test_the_same_seed_gives_the_same_question_in_both_languages(key):
    for level in ("medium", "hard"):
        turkish = build(key, level, 7)
        assert turkish == build(key, level, 7)
        english = build(key, level, 7, "English")
        assert english.prompt != turkish.prompt
        assert not re.search(r"[çğıöşü]", english.prompt)


def keys(title: str, note: str = "") -> list[str]:
    return [f.key for f in families_of(title, note)]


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
