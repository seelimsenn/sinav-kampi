"""Calculation questions that are built by code, without the model.

A family knows one standard method. It picks its numbers from a seed, states the question, works
the answer out step by step with the calculator, and computes the wrong options from mistakes
students really make. A topic gets a family only when its own text names the method, so a note
about something else gets none.
"""

import math
import random
import re
from collections.abc import Callable
from dataclasses import dataclass

from sinavkampi.calc import show
from sinavkampi.solution import drawn, solve
from sinavkampi.textnorm import fold


@dataclass(frozen=True)
class Problem:
    family: str
    prompt: str
    solved: list[dict]  # as solve() returns them
    answer: str
    options: tuple[str, ...]
    notes: dict[str, str]  # wrong option -> the mistake that leads to it

    @property
    def steps(self) -> list[dict]:
        return drawn(self.solved)


@dataclass(frozen=True)
class _Draft:
    prompt: str
    steps: list[tuple[str, str, str]]  # (sentence, name, expression)
    mistakes: list[tuple[float, str]]  # (the value it leads to, the mistake)
    probability: bool = False


@dataclass(frozen=True)
class Family:
    key: str
    pattern: re.Pattern  # of folded text: what a topic must say to get this family
    medium: Callable[[random.Random, bool], _Draft | None]
    hard: Callable[[random.Random, bool], _Draft | None]


def _n(value: float, tr: bool) -> str:
    """A number as the question states it."""
    text = f"{round(value, 6):g}"
    return text.replace(".", ",") if tr else text


def _pct(value: float, tr: bool) -> str:
    return f"%{_n(value * 100, tr)}" if tr else f"{_n(value * 100, tr)}%"


def _listed(items: list[str], tr: bool) -> str:
    return ", ".join(items[:-1]) + (" ve " if tr else " and ") + items[-1]


# --- processor scheduling ------------------------------------------------------------------


@dataclass(frozen=True)
class Process:
    name: str
    arrival: int
    burst: int
    priority: int


def schedule(processes: list[Process], policy: str, quantum: int = 0):
    """[(name, start, end)] on one processor, and whether a tie or a coincidence left a choice
    that textbooks settle differently."""
    left = {p.name: p.burst for p in processes}
    waiting = sorted(processes, key=lambda p: p.arrival)
    queue: list[Process] = []
    segments: list[tuple[str, int, int]] = []
    now, arrived, unclear = 0, 0, False

    def admit(until: int) -> None:
        nonlocal arrived
        while arrived < len(waiting) and waiting[arrived].arrival <= until:
            queue.append(waiting[arrived])
            arrived += 1

    key = {
        "fcfs": lambda p: p.arrival,
        "sjf": lambda p: p.burst,
        "srtf": lambda p: left[p.name],
        "priority": lambda p: p.priority,
    }
    admit(0)
    while any(left.values()):
        if not queue:
            now = waiting[arrived].arrival
            admit(now)
        if policy == "rr":
            current = queue.pop(0)
            run = min(quantum, left[current.name])
        else:
            best = min(key[policy](p) for p in queue)
            tied = [p for p in queue if key[policy](p) == best]
            unclear |= len(tied) > 1
            current = tied[0]
            queue.remove(current)
            run = left[current.name]
            if policy == "srtf" and arrived < len(waiting):
                run = min(run, waiting[arrived].arrival - now)
        end = now + run
        if segments and segments[-1][0] == current.name and segments[-1][2] == now:
            segments[-1] = (current.name, segments[-1][1], end)
        else:
            segments.append((current.name, now, end))
        left[current.name] -= run
        now = end
        if policy == "rr" and left[current.name]:
            # Who goes first, the one arriving now or the one just stopped, is a convention.
            unclear |= any(p.arrival == now for p in waiting)
        admit(now)
        if left[current.name]:
            queue.append(current)
    return segments, unclear


def waits(processes: list[Process], segments) -> dict[str, int]:
    end = {name: stop for name, _, stop in segments}
    return {p.name: end[p.name] - p.arrival - p.burst for p in processes}


_POLICY = {
    "fcfs": ("FCFS (ilk gelen ilk çalışır)", "FCFS (first come, first served)"),
    "sjf": ("kesmeyen SJF (en kısa iş önce)", "non-preemptive SJF (shortest job first)"),
    "srtf": ("SRTF (kalan süresi en kısa olan önce, kesmeli)", "preemptive SJF (SRTF)"),
    "priority": ("kesmeyen öncelikli sıralama", "non-preemptive priority scheduling"),
    "rr": ("çevrimsel sıralı (Round Robin)", "Round Robin"),
}


def _policy(policy: str, quantum: int, tr: bool) -> str:
    name = _POLICY[policy][0 if tr else 1]
    if policy == "rr":
        name = (
            f"zaman dilimi {quantum} olan {name}"
            if tr
            else f"{name} with a time quantum of {quantum}"
        )
    if policy == "priority":
        name += " (küçük sayı yüksek öncelik)" if tr else " (a lower number is more urgent)"
    return name


def _processes(rng: random.Random) -> list[Process]:
    arrivals = [0, *sorted(rng.sample(range(1, 9), 3))]
    bursts = rng.sample(range(2, 13), 4)
    priorities = rng.sample(range(1, 5), 4)
    return [Process(f"P{i + 1}", arrivals[i], bursts[i], priorities[i]) for i in range(4)]


def _table(processes: list[Process], policy: str, tr: bool) -> str:
    rows = []
    for p in processes:
        row = (
            f"{p.name}: geliş {p.arrival}, işlemci süresi {p.burst}"
            if tr
            else f"{p.name}: arrives at {p.arrival}, burst {p.burst}"
        )
        if policy == "priority":
            row += f", öncelik {p.priority}" if tr else f", priority {p.priority}"
        rows.append(row)
    return "\n".join(rows)


def _order(segments, tr: bool) -> str:
    chart = ", ".join(f"{name} ({start}–{end})" for name, start, end in segments)
    return f"Çalışma sırası: {chart}." if tr else f"Order of execution: {chart}."


def _feasible(processes: list[Process], policies: list[str], quantum: int):
    """The schedules, or None if the processor would idle or a convention would decide."""
    found = []
    for policy in policies:
        segments, unclear = schedule(processes, policy, quantum)
        busy = sum(end - start for _, start, end in segments)
        if unclear or busy != segments[-1][2]:
            return None
        found.append(segments)
    return found


def _scheduling(policy: str) -> tuple[Callable, Callable]:
    def medium(rng: random.Random, tr: bool) -> _Draft | None:
        processes, quantum = _processes(rng), rng.choice((2, 3, 4))
        found = _feasible(processes, [policy], quantum)
        if not found:
            return None
        segments = found[0]
        turnaround = rng.random() < 0.3 and policy != "fcfs"
        end = {name: stop for name, _, stop in segments}
        steps = []
        for i, p in enumerate(processes):
            if turnaround:
                say = (
                    f"{p.name}: tamamlanma = bitiş − geliş"
                    if tr
                    else f"{p.name}: turnaround = finish − arrival"
                )
                expression = f"{end[p.name]} - {p.arrival}"
            else:
                say = (
                    f"{p.name}: bekleme = bitiş − geliş − süre"
                    if tr
                    else f"{p.name}: waiting = finish − arrival − burst"
                )
                expression = f"{end[p.name]} - {p.arrival} - {p.burst}"
            if not i:
                say = f"{_order(segments, tr)} {say}"
            steps.append((say, f"w{i + 1}", expression))
        steps.append(("Ortalamayı al" if tr else "Take the average", "", "(w1+w2+w3+w4)/4"))
        if turnaround:
            what = "ortalama tamamlanma süresi" if tr else "the average turnaround time"
        else:
            what = "ortalama bekleme süresi" if tr else "the average waiting time"
        head = (
            f"Tek işlemcili bir sistemde dört süreç {_policy(policy, quantum, tr)} "
            f"ile çalıştırılıyor:"
            if tr
            else f"Four processes run on one processor with {_policy(policy, quantum, tr)}:"
        )
        ask = f"Buna göre {what} kaçtır?" if tr else f"What is {what}?"
        waited = waits(processes, segments)
        average = sum(waited.values()) / 4
        burst = sum(p.burst for p in processes) / 4
        other, _ = schedule(processes, "sjf" if policy == "fcfs" else "fcfs")
        mistakes = [
            (
                average if turnaround else average + burst,
                "Bekleme ile tamamlanma süresini karıştırmak"
                if tr
                else "Mixing up waiting and turnaround time",
            ),
            (
                sum(waits(processes, other).values()) / 4 + (burst if turnaround else 0),
                "Başka bir sıralama yöntemini uygulamak" if tr else "Applying another policy",
            ),
            (
                (sum(end.values()) / 4 - (0 if turnaround else burst)),
                "Geliş zamanlarını çıkarmayı unutmak" if tr else "Forgetting the arrival times",
            ),
        ]
        return _Draft(f"{head}\n{_table(processes, policy, tr)}\n{ask}", steps, mistakes)

    def hard(rng: random.Random, tr: bool) -> _Draft | None:
        processes, quantum = _processes(rng), rng.choice((2, 3, 4))
        against = rng.choice([p for p in ("fcfs", "sjf", "srtf", "rr") if p != policy])
        found = _feasible(processes, [policy, against], quantum)
        if not found:
            return None
        averages = [sum(waits(processes, s).values()) / 4 for s in found]
        if abs(averages[0] - averages[1]) < 0.5:
            return None
        better = [policy, against] if averages[0] < averages[1] else [against, policy]
        worse_first = sorted(zip(averages, (policy, against), found, strict=True), reverse=True)
        steps = []
        for name, (_, used, segments) in zip(("A", "B"), worse_first, strict=True):
            waited = waits(processes, segments)
            each = ", ".join(f"{p.name}={waited[p.name]}" for p in processes)
            say = (
                f"{_POLICY[used][0]}. {_order(segments, tr)} Beklemeler: {each}."
                if tr
                else f"{_POLICY[used][1]}. {_order(segments, tr)} Waiting: {each}."
            )
            total = " + ".join(str(waited[p.name]) for p in processes)
            steps.append((say, name, f"({total})/4"))
        steps.append(("Aradaki fark" if tr else "The difference", "", "A - B"))
        head = (
            "Tek işlemcili bir sistemde şu dört süreç var:"
            if tr
            else "Four processes share one processor:"
        )
        worse, good = _policy(better[1], quantum, tr), _policy(better[0], quantum, tr)
        ask = (
            f"{worse} yerine {good} kullanılırsa ortalama bekleme süresi kaç birim azalır?"
            if tr
            else f"By how much does the average waiting time drop if {good} is used "
            f"instead of {worse}?"
        )
        gap = abs(averages[0] - averages[1])
        mistakes = [
            (
                sum(waits(processes, worse_first[0][2]).values()) / 4,
                "Farkı almayıp tek yöntemin sonucunu vermek"
                if tr
                else "Giving one result, not the difference",
            ),
            (
                sum(waits(processes, worse_first[1][2]).values()) / 4,
                "Yalnız daha iyi yöntemin ortalamasını vermek"
                if tr
                else "Giving only the better average",
            ),
            (
                gap * 4,
                "Toplam farkı süreç sayısına bölmemek"
                if tr
                else "Not dividing the total difference by the number of processes",
            ),
        ]
        ask = ask[0].upper() + ask[1:]
        return _Draft(f"{head}\n{_table(processes, policy, tr)}\n{ask}", steps, mistakes)

    return medium, hard


# --- probability ---------------------------------------------------------------------------

_CAUSES = (
    (
        "Bir fabrikada parçaları {who} makineleri üretiyor.",
        "Üretim payları",
        "Hatalı parça oranları",
        "Rastgele seçilen bir parçanın hatalı olduğu görülüyor. Bu parçanın {one} "
        "makinesinden gelme olasılığı kaçtır?",
        "Rastgele seçilen bir parçanın hatalı olma olasılığı kaçtır?",
        "In a factory the parts are made by machines {who}.",
        "Shares of production",
        "Rates of defective parts",
        "A part picked at random turns out to be defective. What is the probability that it "
        "came from machine {one}?",
        "What is the probability that a part picked at random is defective?",
    ),
    (
        "Bir şirkete e-postalar {who} sunucularından geliyor.",
        "Gelen e-postalardaki payları",
        "İstenmeyen e-posta oranları",
        "Rastgele seçilen bir e-postanın istenmeyen olduğu görülüyor. Bu e-postanın {one} "
        "sunucusundan gelmiş olma olasılığı kaçtır?",
        "Rastgele seçilen bir e-postanın istenmeyen olma olasılığı kaçtır?",
        "A company receives its e-mail through servers {who}.",
        "Shares of the mail",
        "Rates of junk mail",
        "A message picked at random is junk. What is the probability that it came through "
        "server {one}?",
        "What is the probability that a message picked at random is junk?",
    ),
    (
        "Bir mağaza kargolarını {who} firmalarıyla gönderiyor.",
        "Gönderilerdeki payları",
        "Geç teslim oranları",
        "Rastgele seçilen bir gönderinin geç teslim edildiği görülüyor. Bu gönderinin {one} "
        "firmasıyla yollanmış olma olasılığı kaçtır?",
        "Rastgele seçilen bir gönderinin geç teslim edilme olasılığı kaçtır?",
        "A shop sends its parcels with couriers {who}.",
        "Shares of the parcels",
        "Rates of late delivery",
        "A parcel picked at random arrives late. What is the probability that courier {one} "
        "carried it?",
        "What is the probability that a parcel picked at random arrives late?",
    ),
)


def _bayes(posterior: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> _Draft | None:
        count = rng.choice((2, 3))
        names = ["A", "B", "C"][:count]
        cuts = sorted(rng.sample(range(2, 19), count - 1))
        shares = [(b - a) * 0.05 for a, b in zip([0, *cuts], [*cuts, 20], strict=True)]
        shares = [round(s, 2) for s in shares]
        rates = [r / 100 for r in rng.sample(range(1, 13), count)]
        joint = [s * r for s, r in zip(shares, rates, strict=True)]
        total = sum(joint)
        story = _CAUSES[rng.randrange(len(_CAUSES))]
        words = story[:5] if tr else story[5:]
        one = rng.randrange(count)
        listed = lambda values: ", ".join(  # noqa: E731
            f"{n} için {_pct(v, tr)}" if tr else f"{_pct(v, tr)} for {n}"
            for n, v in zip(names, values, strict=True)
        )
        prompt = (
            f"{words[0].format(who=_listed(names, tr))} {words[1]}: {listed(shares)}. "
            f"{words[2]}: {listed(rates)}. "
            f"{words[3].format(one=names[one]) if posterior else words[4]}"
        )
        steps = [
            (
                f"{name}: pay × oran" if tr else f"{name}: share × rate",
                f"j_{name}",
                f"{shares[i]:g} * {rates[i]:g}",
            )
            for i, name in enumerate(names)
        ]
        steps.append(
            (
                "Toplam olasılık" if tr else "Total probability",
                "T",
                " + ".join(f"j_{n}" for n in names),
            )
        )
        if posterior:
            steps.append(("Bayes kuralı" if tr else "Bayes' rule", "", f"j_{names[one]} / T"))
            mistakes = [
                (shares[one], "Ön olasılığı cevap sanmak" if tr else "Answering with the prior"),
                (
                    rates[one] / sum(rates),
                    "Üretim paylarını hesaba katmamak" if tr else "Ignoring the shares",
                ),
                (joint[one], "Toplam olasılığa bölmemek" if tr else "Not dividing by the total"),
                (rates[one], "Koşulu ters okumak" if tr else "Reading the condition backwards"),
            ]
        else:
            mistakes = [
                (
                    sum(rates) / count,
                    "Oranların düz ortalamasını almak" if tr else "Averaging the rates",
                ),
                (sum(rates), "Oranları toplamak" if tr else "Adding the rates"),
                (max(joint), "Tek kaynağı hesaplamak" if tr else "Counting one source only"),
                (1 - total, "Tümleyeni vermek" if tr else "Giving the complement"),
            ]
        return _Draft(prompt, steps, mistakes, probability=True)

    return make


_TRIALS = (
    (
        "Bir öğrenci her biri {m} seçenekli {n} soruyu tamamen rastgele işaretliyor.",
        "{k} soruyu doğru yapma",
        "A student guesses all of {n} questions, each with {m} options.",
        "getting {k} right",
    ),
    (
        "Bir üretim hattında her ürün, diğerlerinden bağımsız olarak {p} olasılıkla hatalıdır. "
        "{n} ürün inceleniyor.",
        "{k} ürünün hatalı olma",
        "Each item of a production line is defective with probability {p}, independently of "
        "the others. {n} items are inspected.",
        "finding {k} defective",
    ),
    (
        "Bir basketbolcunun her atışta isabet olasılığı {p} ve atışlar birbirinden bağımsız. "
        "Oyuncu {n} atış kullanıyor.",
        "{k} isabet",
        "A player scores each shot with probability {p}, independently. The player takes "
        "{n} shots.",
        "{k} scores",
    ),
)


def _binomial(at_least: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> _Draft | None:
        which = rng.randrange(len(_TRIALS))
        n = rng.randint(6, 12)
        m = rng.choice((4, 5))
        p = 1 / m if which == 0 else rng.choice((0.1, 0.15, 0.2, 0.25, 0.3, 0.4))
        k = 3 if at_least else rng.randint(2, 4)
        q = round(1 - p, 4)
        pmf = lambda i: math.comb(n, i) * p**i * q ** (n - i)  # noqa: E731
        story = _TRIALS[which]
        setup, event = story[:2] if tr else story[2:]
        setup = setup.format(n=n, m=m, p=_n(p, tr))
        if at_least:
            what = event.format(k=f"en az {k}" if tr else f"at least {k}")
        else:
            what = event.format(k=f"tam olarak {k}" if tr else f"exactly {k}")
        ask = (
            f"{what[0].upper()}{what[1:]} olasılığı kaçtır?"
            if tr
            else f"What is the probability of {what}?"
        )
        term = lambda i: f"comb({n},{i}) * {p:g}^{i} * {q:g}^{n - i}"  # noqa: E731
        if at_least:
            steps = [(f"P(X = {i})", f"p{i}", term(i)) for i in range(k)]
            steps.append(
                (
                    f"Tümleyen: 1 − P(X < {k})" if tr else f"Complement: 1 − P(X < {k})",
                    "",
                    "1 - (p0 + p1 + p2)",
                )
            )
            below = sum(pmf(i) for i in range(k))
            mistakes = [
                (below, "Tümleyeni almayı unutmak" if tr else "Forgetting the complement"),
                (
                    1 - below - pmf(k),
                    "“En az” yerine “fazla” hesaplamak" if tr else "Taking “more than”",
                ),
                (pmf(k), "Yalnız tam o değeri hesaplamak" if tr else "Taking only that value"),
                (1 - pmf(0) - pmf(1), "Bir terimi atlamak" if tr else "Leaving a term out"),
            ]
        else:
            steps = [
                (
                    "Kaç farklı sırada olabilir" if tr else "In how many orders",
                    "c",
                    f"comb({n},{k})",
                ),
                (
                    "Binom formülü" if tr else "The binomial formula",
                    "",
                    f"c * {p:g}^{k} * {q:g}^{n - k}",
                ),
            ]
            mistakes = [
                (
                    p**k * q ** (n - k),
                    "Kombinasyonu unutmak" if tr else "Forgetting the combinations",
                ),
                (
                    math.comb(n, k) * p**k,
                    "Başarısızlıkları unutmak" if tr else "Forgetting the failures",
                ),
                (
                    sum(pmf(i) for i in range(k + 1)),
                    "Birikimli olasılık almak" if tr else "Cumulating",
                ),
                (
                    math.comb(n, k) * q**k * p ** (n - k),
                    "p ile q'yu karıştırmak" if tr else "Swapping p and q",
                ),
            ]
        return _Draft(f"{setup} {ask}", steps, mistakes, probability=True)

    return make


_ARRIVALS = (
    (
        "Bir çağrı merkezine saatte ortalama {r} çağrı geliyor",
        "çağrı gelme",
        "A call centre gets {r} calls an hour on average",
        "calls",
    ),
    (
        "Bir web sunucusuna saatte ortalama {r} hata kaydı düşüyor",
        "hata kaydı düşme",
        "A web server logs {r} errors an hour on average",
        "errors",
    ),
    (
        "Bir gişeye saatte ortalama {r} müşteri geliyor",
        "müşteri gelme",
        "A ticket desk gets {r} customers an hour on average",
        "customers",
    ),
)


def _poisson(at_least: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> _Draft | None:
        rate = rng.randint(3, 12)
        minutes = rng.choice((10, 15, 20, 30, 40, 45, 90))
        mean = rate * minutes / 60
        if not 0.5 <= mean <= 6:
            return None
        story = _ARRIVALS[rng.randrange(len(_ARRIVALS))]
        setup, thing = story[:2] if tr else story[2:]
        k = rng.choice((2, 3)) if at_least else rng.randint(1, 4)
        pmf = lambda i, mu=mean: math.exp(-mu) * mu**i / math.factorial(i)  # noqa: E731
        if tr:
            ask = (
                f"{setup.format(r=rate)} (Poisson süreci). {minutes} dakikada "
                f"{'en az' if at_least else 'tam olarak'} {k} {thing} olasılığı kaçtır?"
            )
        else:
            ask = (
                f"{setup.format(r=rate)} (a Poisson process). What is the probability of "
                f"{'at least' if at_least else 'exactly'} {k} {thing} in {minutes} minutes?"
            )
        steps = [
            (
                "Ortalamayı süreye ölçekle" if tr else "Scale the mean to the time window",
                "mu",
                f"{rate} * {minutes} / 60",
            )
        ]
        term = lambda i: f"exp(-mu) * mu^{i} / factorial({i})"  # noqa: E731
        if at_least:
            steps += [(f"P(X = {i})", f"p{i}", term(i)) for i in range(k)]
            below = " + ".join(f"p{i}" for i in range(k))
            steps.append(("Tümleyenini al" if tr else "Take the complement", "", f"1 - ({below})"))
            total = sum(pmf(i) for i in range(k))
            mistakes = [
                (total, "Tümleyeni almayı unutmak" if tr else "Forgetting the complement"),
                (
                    1 - total - pmf(k),
                    "“En az” yerine “fazla” hesaplamak" if tr else "Taking “more than”",
                ),
                (
                    1 - sum(pmf(i, rate) for i in range(k)),
                    "Ortalamayı süreye ölçeklememek" if tr else "Not scaling the mean",
                ),
                (pmf(k), "Yalnız tam o değeri hesaplamak" if tr else "Taking only that value"),
            ]
        else:
            steps.append(("Poisson formülü" if tr else "The Poisson formula", "", term(k)))
            mistakes = [
                (pmf(k, rate), "Ortalamayı süreye ölçeklememek" if tr else "Not scaling the mean"),
                (math.exp(-mean) * mean**k, "k! ile bölmeyi unutmak" if tr else "Forgetting k!"),
                (
                    sum(pmf(i) for i in range(k + 1)),
                    "Birikimli olasılık almak" if tr else "Cumulating",
                ),
                (pmf(k - 1), "k yerine k−1 kullanmak" if tr else "Using k − 1"),
            ]
        return _Draft(ask, steps, mistakes, probability=True)

    return make


def _exponential_medium(rng: random.Random, tr: bool) -> _Draft:
    mean = rng.choice((4, 5, 8, 10, 12, 20))
    t = rng.choice([x for x in range(2, 25) if 0.3 * mean <= x <= 2 * mean])
    given = rng.choice((0, 3, 6))
    survive = math.exp(-t / mean)
    item = rng.choice(
        (("Bir pilin", "A battery's"), ("Bir sensörün", "A sensor's"), ("Bir pompanın", "A pump's"))
    )[0 if tr else 1]
    before = ""
    if given:
        before = (
            f" Şu ana kadar {given} ay çalıştığı biliniyor."
            if tr
            else f" It is known to have worked for {given} months."
        )
    prompt = (
        f"{item} ömrü ortalaması {mean} ay olan üstel dağılıma uyuyor.{before} "
        f"{'Bundan sonra en' if given else 'En'} az {t} ay {'daha ' if given else ''}"
        f"çalışma olasılığı kaçtır?"
        if tr
        else f"{item} lifetime is exponential with a mean of {mean} months.{before} What is the "
        f"probability that it works for at least {t} {'more ' if given else ''}months?"
    )
    steps = [
        ("Oran parametresi" if tr else "The rate", "λ", f"1 / {mean}"),
        (
            "Belleksizlik: geçmiş süre hesaba girmez"
            if tr and given
            else "Memorylessness: the past does not count"
            if given
            else "P(X > t)",
            "",
            f"exp(-λ * {t})",
        ),
    ]
    mistakes = [
        (1 - survive, "Tümleyeni hesaplamak" if tr else "Computing the complement"),
        (
            math.exp(-(t + given) / mean) if given else survive / mean,
            "Belleksizliği kullanmamak"
            if tr and given
            else "Ignoring memorylessness"
            if given
            else "Yoğunluk değerini olasılık sanmak"
            if tr
            else "Taking the density",
        ),
        (math.exp(-mean / t), "Üssü ters kurmak" if tr else "Turning the exponent over"),
        (t / (t + mean), "Üstel yerine oran kurmak" if tr else "Using a ratio"),
    ]
    return _Draft(prompt, steps, mistakes, probability=True)


def _exponential_hard(rng: random.Random, tr: bool) -> _Draft:
    first, second = rng.sample((4, 5, 6, 8, 10, 12, 15, 20), 2)
    t = rng.randint(3, 12)
    both = rng.random() < 0.5
    p, q = math.exp(-t / first), math.exp(-t / second)
    how = (
        ("Sistemin çalışması için ikisinin de sağlam olması gerekiyor.", "p * q")
        if both
        else ("Sistem, ikisinden en az biri sağlamsa çalışıyor.", "1 - (1 - p) * (1 - q)")
    )
    rule = (
        how[0]
        if tr
        else "The system needs both of them."
        if both
        else "The system works as long as at least one of them does."
    )
    prompt = (
        f"İki bağımsız parçanın ömürleri üstel dağılıma uyuyor; ortalamaları {first} ve "
        f"{second} ay. {rule} Sistemin {t} aydan uzun çalışma olasılığı kaçtır?"
        if tr
        else f"The lifetimes of two independent parts are exponential with means of {first} and "
        f"{second} months. {rule} What is the probability that the system lasts more than "
        f"{t} months?"
    )
    steps = [
        ("Birinci parça" if tr else "First part", "p", f"exp(-{t} / {first})"),
        ("İkinci parça" if tr else "Second part", "q", f"exp(-{t} / {second})"),
        ("İkisini birleştir" if tr else "Combine them", "", how[1]),
    ]
    mistakes = [
        (
            1 - (1 - p) * (1 - q) if both else p * q,
            "“İkisi de” ile “en az biri”ni karıştırmak" if tr else "Mixing up both and either",
        ),
        ((p + q) / 2, "Olasılıkların ortalamasını almak" if tr else "Averaging"),
        (1 - p * q, "Tümleyeni yanlış yerde almak" if tr else "Wrong complement"),
        (math.exp(-t / (first + second)), "Ortalamaları toplamak" if tr else "Adding the means"),
    ]
    return _Draft(prompt, steps, mistakes, probability=True)


def _uniform(conditional: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> _Draft:
        a = rng.choice((0, 2, 5, 10))
        b = a + rng.choice((10, 15, 20, 30, 40))
        c, d = sorted(rng.sample(range(a + 1, b), 2))
        prompt = (
            f"Bir otobüsü bekleme süresi (dakika) [{a}, {b}] aralığında düzgün dağılıyor. "
            if tr
            else f"The wait for a bus, in minutes, is uniform on [{a}, {b}]. "
        )
        if conditional:
            prompt += (
                f"{c} dakikadır bekleyen birinin otobüsünün {d}. dakikadan önce gelme "
                f"olasılığı kaçtır?"
                if tr
                else f"Someone has already waited {c} minutes. What is the probability that the "
                f"bus comes before minute {d}?"
            )
            steps = [
                (f"P({c} < X < {d})", "p", f"({d} - {c}) / ({b} - {a})"),
                (f"P(X > {c})", "q", f"({b} - {c}) / ({b} - {a})"),
                ("Koşullu olasılık" if tr else "Conditional probability", "", "p / q"),
            ]
            mistakes = [
                ((d - c) / (b - a), "Koşulu hesaba katmamak" if tr else "Ignoring the condition"),
                ((d - a) / (b - a), "P(X < d) almak" if tr else "Taking P(X < d)"),
                ((b - d) / (b - c), "Tümleyeni hesaplamak" if tr else "Computing the complement"),
                (d / b, "Aralığın alt ucunu unutmak" if tr else "Forgetting the lower end"),
            ]
        else:
            prompt += (
                f"Bekleme süresinin {c} ile {d} dakika arasında olma olasılığı kaçtır?"
                if tr
                else f"What is the probability of waiting between {c} and {d} minutes?"
            )
            steps = [
                ("Aralığın uzunluğu" if tr else "Length of the range", "L", f"{b} - {a}"),
                ("İstenen parçanın oranı" if tr else "The share asked for", "", f"({d} - {c}) / L"),
            ]
            mistakes = [
                (
                    1 - (d - c) / (b - a),
                    "Tümleyeni hesaplamak" if tr else "Computing the complement",
                ),
                ((d - a) / (b - a), "Alt sınırı unutmak" if tr else "Forgetting the lower bound"),
                ((d - c) / b, "Aralığın alt ucunu unutmak" if tr else "Forgetting the lower end"),
                ((b - c) / (b - a), "Üst sınırı unutmak" if tr else "Forgetting the upper bound"),
            ]
        return _Draft(prompt, steps, mistakes, probability=True)

    return make


# (the density as written, the same for the calculator, the same as code)
_SHAPES = (
    ("x", "x", lambda x, b: x),
    ("x²", "x^2", lambda x, b: x * x),
    ("({b} − x)", "({b} - x)", lambda x, b: b - x),
    ("x({b} − x)", "x * ({b} - x)", lambda x, b: x * (b - x)),
)


def _integral(f: Callable[[float], float], low: float, high: float) -> float:
    """Simpson's rule: exact for the polynomials used here."""
    h = (high - low) / 2
    return h / 3 * (f(low) + 4 * f(low + h) + f(high))


def _integral4(f: Callable[[float], float], low: float, high: float) -> float:
    step = (high - low) / 200
    return sum(_integral(f, low + i * step, low + (i + 1) * step) for i in range(200))


def _density(ask: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> _Draft:
        b = rng.choice((1, 2, 3, 4))
        shown, inside, g = _SHAPES[rng.randrange(len(_SHAPES))]
        shown, inside = shown.format(b=b), inside.format(b=b)
        a = round(b * rng.choice((0.25, 0.5, 0.6, 0.75)), 2)
        area = _integral4(lambda x: g(x, b), 0, b)
        c = 1 / area
        mean = _integral4(lambda x: x * c * g(x, b), 0, b)
        square = _integral4(lambda x: x * x * c * g(x, b), 0, b)
        above = _integral4(lambda x: c * g(x, b), a, b)
        head = (
            f"X sürekli rastgele değişkeninin yoğunluk fonksiyonu 0 ≤ x ≤ {b} için "
            f"f(x) = C·{shown}, diğer yerlerde 0'dır. "
            if tr
            else f"The continuous random variable X has density f(x) = C·{shown} for "
            f"0 ≤ x ≤ {b} and 0 elsewhere. "
        )
        steps = [
            ("Toplam alan" if tr else "The total area", "I", f"integral({inside}, 0, {b})"),
            ("Alan 1 olmalı" if tr else "The area must be 1", "C", "1 / I"),
        ]
        mean_step = (
            "Beklenen değer E[X]" if tr else "The expected value E[X]",
            "m",
            f"integral(C * x * {inside}, 0, {b})",
        )
        if ask == "above":
            question = f"P(X > {_n(a, tr)}) kaçtır?" if tr else f"What is P(X > {_n(a, tr)})?"
            steps.append((f"P(X > {_n(a, tr)})", "", f"integral(C * {inside}, {a:g}, {b})"))
            mistakes = [
                (1 - above, "Yanlış tarafın alanını almak" if tr else "Taking the other side"),
                (above / c, "C sabitini unutmak" if tr else "Forgetting C"),
                (c * g(a, b), "Yoğunluk değerini olasılık sanmak" if tr else "Taking the density"),
                ((b - a) / b, "Dağılımı düzgün sanmak" if tr else "Treating it as uniform"),
            ]
        elif ask == "beyond_mean":
            question = "P(X > E[X]) kaçtır?" if tr else "What is P(X > E[X])?"
            steps += [mean_step, ("P(X > E[X])", "", f"integral(C * {inside}, m, {b})")]
            beyond = _integral4(lambda x: c * g(x, b), mean, b)
            mistakes = [
                (0.5, "Ortalamayı ortanca sanmak" if tr else "Taking the mean for the median"),
                (1 - beyond, "Yanlış tarafın alanını almak" if tr else "Taking the other side"),
                ((b - mean) / b, "Dağılımı düzgün sanmak" if tr else "Treating it as uniform"),
                (beyond / c, "C sabitini unutmak" if tr else "Forgetting C"),
            ]
        else:
            question = "Var(X) kaçtır?" if tr else "What is Var(X)?"
            steps += [
                mean_step,
                ("E[X²]", "s", f"integral(C * x^2 * {inside}, 0, {b})"),
                ("Varyans" if tr else "The variance", "", "s - m^2"),
            ]
            variance = square - mean * mean
            mistakes = [
                (square, "(E[X])² çıkarmayı unutmak" if tr else "Not subtracting (E[X])²"),
                (square - mean, "Ortalamanın karesini almamak" if tr else "Not squaring the mean"),
                (math.sqrt(variance), "Standart sapmayı vermek" if tr else "Giving the deviation"),
                (mean, "Beklenen değeri vermek" if tr else "Giving the expected value"),
            ]
        return _Draft(head + question, steps, mistakes, probability=ask != "variance")

    return make


def _table_of(rng: random.Random) -> tuple[list[int], list[float]]:
    values = list(range(rng.choice((0, 1)), 5))[:4]
    cuts = sorted(rng.sample(range(1, 10), 3))
    probabilities = [(b - a) / 10 for a, b in zip([0, *cuts], [*cuts, 10], strict=True)]
    return values, probabilities


def _discrete_medium(rng: random.Random, tr: bool) -> _Draft:
    values, ps = _table_of(rng)
    table = ", ".join(f"P(X={v}) = {_n(p, tr)}" for v, p in zip(values, ps, strict=True))
    mean = sum(v * p for v, p in zip(values, ps, strict=True))
    prompt = (
        f"Kesikli X değişkeninin dağılımı: {table}. E[X] kaçtır?"
        if tr
        else f"The discrete variable X has {table}. What is E[X]?"
    )
    total = " + ".join(f"{v} * {p:g}" for v, p in zip(values, ps, strict=True))
    steps = [
        ("Her değeri olasılığıyla çarpıp topla" if tr else "Sum value × probability", "", total)
    ]
    mistakes = [
        (sum(values) / 4, "Değerlerin düz ortalamasını almak" if tr else "Plain average"),
        (mean / 4, "Toplamı bir de 4'e bölmek" if tr else "Dividing by 4 again"),
        (
            sum(v * v * p for v, p in zip(values, ps, strict=True)),
            "E[X²] hesaplamak" if tr else "Computing E[X²]",
        ),
        (values[ps.index(max(ps))], "En olası değeri vermek" if tr else "Giving the mode"),
    ]
    return _Draft(prompt, steps, mistakes)


def _discrete_hard(rng: random.Random, tr: bool) -> _Draft:
    values, ps = _table_of(rng)
    hidden = rng.randrange(4)
    table = ", ".join(
        f"P(X={v}) = {'k' if i == hidden else _n(p, tr)}"
        for i, (v, p) in enumerate(zip(values, ps, strict=True))
    )
    mean = sum(v * p for v, p in zip(values, ps, strict=True))
    square = sum(v * v * p for v, p in zip(values, ps, strict=True))
    prompt = (
        f"Kesikli X değişkeninin dağılımı: {table}. Var(X) kaçtır?"
        if tr
        else f"The discrete variable X has {table}. What is Var(X)?"
    )
    others = " - ".join(f"{p:g}" for i, p in enumerate(ps) if i != hidden)
    written = lambda i: "k" if i == hidden else f"{ps[i]:g}"  # noqa: E731
    steps = [
        ("Olasılıkların toplamı 1" if tr else "Probabilities add to 1", "k", f"1 - {others}"),
        ("E[X]", "m", " + ".join(f"{v} * {written(i)}" for i, v in enumerate(values))),
        ("E[X²]", "s", " + ".join(f"{v}^2 * {written(i)}" for i, v in enumerate(values))),
        ("Varyans" if tr else "The variance", "", "s - m^2"),
    ]
    variance = square - mean * mean
    mistakes = [
        (square, "(E[X])² çıkarmayı unutmak" if tr else "Not subtracting (E[X])²"),
        (square - mean, "Ortalamanın karesini almamak" if tr else "Not squaring the mean"),
        (math.sqrt(variance), "Standart sapmayı vermek" if tr else "Giving the deviation"),
        (mean, "Beklenen değeri vermek" if tr else "Giving the expected value"),
    ]
    return _Draft(prompt, steps, mistakes)


def _linear(spread: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> _Draft:
        ex, ey = rng.sample(range(2, 12), 2)
        vx, vy = rng.sample((1, 4, 9, 16, 25), 2)
        a, b = rng.randint(2, 4), rng.randint(2, 4)
        sign = rng.choice((1, -1))
        c = rng.randint(1, 9)
        mark = "+" if sign > 0 else "−"
        head = (
            f"X ve Y bağımsız rastgele değişkenler: E[X] = {ex}, Var(X) = {vx}, E[Y] = {ey}, "
            f"Var(Y) = {vy}. Z = {a}X {mark} {b}Y + {c} olarak tanımlanıyor. "
            if tr
            else f"X and Y are independent with E[X] = {ex}, Var(X) = {vx}, E[Y] = {ey}, "
            f"Var(Y) = {vy}. Let Z = {a}X {mark} {b}Y + {c}. "
        )
        plus = "+" if sign > 0 else "-"
        if not spread:
            steps = [
                (
                    "Beklenen değer doğrusaldır" if tr else "Expectation is linear",
                    "",
                    f"{a} * {ex} {plus} {b} * {ey} + {c}",
                )
            ]
            mistakes = [
                (a * ex + sign * b * ey, "Sabiti unutmak" if tr else "Forgetting the constant"),
                (a * ex - sign * b * ey + c, "İşareti karıştırmak" if tr else "Wrong sign"),
                (ex + sign * ey + c, "Katsayıları unutmak" if tr else "Forgetting the factors"),
                (
                    a * a * ex + b * b * ey + c,
                    "Katsayıların karesini almak" if tr else "Squaring the factors",
                ),
            ]
            return _Draft(head + ("E[Z] kaçtır?" if tr else "What is E[Z]?"), steps, mistakes)
        steps = [
            ("a²·Var(X)", "u", f"{a}^2 * {vx}"),
            (
                "b²·Var(Y): eksi işareti de kareye girer"
                if tr
                else "b²·Var(Y): a minus is squared too",
                "v",
                f"{b}^2 * {vy}",
            ),
            (
                "Bağımsız oldukları için varyanslar toplanır; sabit etkilemez"
                if tr
                else "Independent, so the variances add; the constant does not count",
                "V",
                "u + v",
            ),
            ("Standart sapma" if tr else "Standard deviation", "", "sqrt(V)"),
        ]
        total = a * a * vx + b * b * vy
        mistakes = [
            (
                a * math.sqrt(vx) + b * math.sqrt(vy),
                "Standart sapmaları toplamak" if tr else "Adding deviations",
            ),
            (
                math.sqrt(abs(a * a * vx + sign * b * b * vy))
                if sign < 0
                else math.sqrt(total + c),
                "Varyansları çıkarmak"
                if tr and sign < 0
                else "Subtracting variances"
                if sign < 0
                else "Sabiti varyansa eklemek"
                if tr
                else "Adding the constant",
            ),
            (math.sqrt(a * vx + b * vy), "Katsayıların karesini almamak" if tr else "Not squaring"),
            (total, "Varyansı vermek" if tr else "Giving the variance"),
        ]
        question = (
            "Z'nin standart sapması kaçtır?" if tr else "What is the standard deviation of Z?"
        )
        return _Draft(head + question, steps, mistakes)

    return make


def _either(*makers: Callable) -> Callable:
    def make(rng: random.Random, tr: bool) -> _Draft | None:
        return makers[rng.randrange(len(makers))](rng, tr)

    return make


def _family(key: str, pattern: str, medium: Callable, hard: Callable) -> Family:
    return Family(key, re.compile(pattern), medium, hard)


FAMILIES: tuple[Family, ...] = (
    _family("fcfs", r"\bfcfs\b|first.come|ilk gelen", *_scheduling("fcfs")),
    _family("sjf", r"\bsjf\b|shortest.job|en kisa is\b|en kisa is once", *_scheduling("sjf")),
    _family(
        "srtf", r"\bsrtf\b|shortest.remaining|en kisa kalan|preemptive sjf", *_scheduling("srtf")
    ),
    _family(
        "priority",
        r"priority scheduling|oncelikli (cizelgele|siralama|planlama|zamanlama)|oncelik tabanli",
        *_scheduling("priority"),
    ),
    _family("rr", r"round.robin|cevrimsel sirali|dongusel sirali", *_scheduling("rr")),
    _family("bayes", r"\bbayes|toplam olasilik|total probability", _bayes(False), _bayes(True)),
    _family("binomial", r"\bbinom(?!ial coefficient| katsay)", _binomial(False), _binomial(True)),
    _family("poisson", r"\bpoisson", _poisson(False), _poisson(True)),
    _family(
        "exponential",
        r"ustel (rastgele degisken|dagilim)|exponential (random variable|distribution)|"
        r"belleksiz|memoryless",
        _exponential_medium,
        _exponential_hard,
    ),
    _family(
        "uniform",
        r"duzgun (rastgele degisken|dagilim)|uniform (random variable|distribution)",
        _uniform(False),
        _uniform(True),
    ),
    _family(
        "density",
        r"yogunluk fonksiyonu|probability density",
        _density("above"),
        _either(_density("beyond_mean"), _density("variance")),
    ),
    _family(
        "discrete",
        r"kutle fonksiyonu|probability mass|kesikli rastgele degisken|discrete random variable",
        _discrete_medium,
        _discrete_hard,
    ),
    _family(
        "linear",
        r"(bagimsiz|independent)[\s\S]{0,200}(varyans|variance)|"
        r"(varyans|variance)[\s\S]{0,200}(bagimsiz|independent)",
        _linear(False),
        _linear(True),
    ),
)
BY_KEY = {family.key: family for family in FAMILIES}


# A title that names a subject of its own with no family: what its text merely mentions (the
# binomial that a normal distribution approximates) is not what it is about.
_OTHER_SUBJECT = re.compile(
    r"\bnormal\b|geometri|geometric|gamma|weibull|moment|markov|chebyshev|cebisev|"
    r"merkezi limit|central limit|negati[fv]"
)


def families_of(title: str, note: str) -> list[Family]:
    """The methods a topic is about: those its title names, or else those its text names."""
    named = [f for f in FAMILIES if f.pattern.search(fold(title))]
    if named or _OTHER_SUBJECT.search(fold(title)):
        return named
    body = fold(note)
    return [f for f in FAMILIES if f.pattern.search(body)]


def build(key: str, level: str, seed: int, language: str = "Turkish") -> Problem:
    """A problem of the family, the same one for the same seed."""
    family = BY_KEY[key]
    rng = random.Random(f"{key}:{level}:{seed}")
    tr = language == "Turkish"
    for _ in range(500):
        draft = (family.hard if level == "hard" else family.medium)(rng, tr)
        if draft is None:
            continue
        steps = [{"say": say, "name": name, "expression": e} for say, name, e in draft.steps]
        solved = solve(steps)
        if solved is None:
            continue
        value = solved[-1]["value"]
        if problem := _options(key, draft, solved, value, rng):
            return problem
    raise RuntimeError(f"no {level} problem of {key} for seed {seed}")


def _options(key, draft: _Draft, solved, value: float, rng) -> Problem | None:
    right = show(value)
    if draft.probability and not 0.01 <= value <= 0.99:
        return None
    chosen: list[tuple[float, str, str]] = []
    for wrong, why in draft.mistakes:
        text = show(wrong)
        apart = 0.02 * max(abs(value), 0.05 if draft.probability else 0.5)
        if draft.probability and not 0.001 <= wrong <= 1:  # nobody would pick these
            continue
        if not math.isfinite(wrong) or (wrong < 0 <= value):
            continue
        if any(abs(wrong - other) < apart for other in (value, *(w for w, _, _ in chosen))):
            continue
        if text != right:
            chosen.append((wrong, text, why))
        if len(chosen) == 3:
            break
    if len(chosen) < 3:
        return None
    options = [right, *(text for _, text, _ in chosen)]
    rng.shuffle(options)
    return Problem(
        key, draft.prompt, solved, right, tuple(options), {t: why for _, t, why in chosen}
    )
