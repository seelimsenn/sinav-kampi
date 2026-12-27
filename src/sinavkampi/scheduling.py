"""Processor scheduling: the schedules, worked out by code, and the questions about them."""

import random
from collections.abc import Callable
from dataclasses import dataclass, replace

from sinavkampi.calc import show
from sinavkampi.drafts import Draft, capital, number_text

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
            # Processes that are there together run in the order of their names under FCFS.
            unclear |= len(tied) > 1 and policy != "fcfs"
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


def _processes(rng: random.Random, *, together: bool = False) -> list[Process]:
    arrivals = [0, 0, 0, 0] if together else [0, *sorted(rng.sample(range(1, 9), 3))]
    bursts = rng.sample(range(2, 13), 4)
    priorities = rng.sample(range(1, 5), 4)
    return [Process(f"P{i + 1}", arrivals[i], bursts[i], priorities[i]) for i in range(4)]


def _table(processes: list[Process], policy: str, tr: bool, hidden: str = "") -> str:
    """One line a process, a paragraph of its own: the page draws it as a table."""
    rows = []
    for p in processes:
        burst = "x" if p.name == hidden else p.burst
        row = (
            f"{p.name}: geliş {p.arrival}, işlemci süresi {burst}"
            if tr
            else f"{p.name}: arrives at {p.arrival}, burst {burst}"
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


def _asked(processes, policy, quantum, tr: bool, ask: str, hidden: str = "") -> str:
    head = (
        f"Tek işlemcili bir sistemde süreçler {_policy(policy, quantum, tr)} ile çalıştırılıyor:"
        if tr
        else f"Processes run on one processor with {_policy(policy, quantum, tr)}:"
    )
    return f"{head}\n\n{_table(processes, policy, tr, hidden)}\n\n{capital(ask)}"


def _ends(segments) -> dict[str, int]:
    return {name: stop for name, _, stop in segments}


def _starts(segments) -> dict[str, int]:
    found: dict[str, int] = {}
    for name, start, _ in segments:
        found.setdefault(name, start)
    return found


def _per_process(processes, segments, tr: bool, what: str):
    """One step for each process: its waiting, turnaround or response time."""
    ends, starts = _ends(segments), _starts(segments)
    rule = {
        "wait": ("bekleme = bitiş − geliş − süre", "waiting = finish − arrival − burst"),
        "turnaround": ("tamamlanma = bitiş − geliş", "turnaround = finish − arrival"),
        "response": ("yanıt = ilk başlama − geliş", "response = first start − arrival"),
    }[what][0 if tr else 1]
    steps = []
    for i, p in enumerate(processes):
        expression = {
            "wait": f"{ends[p.name]} - {p.arrival} - {p.burst}",
            "turnaround": f"{ends[p.name]} - {p.arrival}",
            "response": f"{starts[p.name]} - {p.arrival}",
        }[what]
        say = f"{p.name}: {rule}"
        steps.append((say if i else f"{_order(segments, tr)}\n{say}", f"w{i + 1}", expression))
    return steps


def _mean_of(count: int) -> str:
    return "(" + "+".join(f"w{i + 1}" for i in range(count)) + f")/{count}"


def _times(processes, segments, what: str) -> float:
    ends, starts = _ends(segments), _starts(segments)
    values = [
        {
            "wait": ends[p.name] - p.arrival - p.burst,
            "turnaround": ends[p.name] - p.arrival,
            "response": starts[p.name] - p.arrival,
        }[what]
        for p in processes
    ]
    return sum(values) / len(values)


def _one(rng, policy: str, *, together: bool = False):
    """Processes with one clear schedule under the policy, or None."""
    processes, quantum = _processes(rng, together=together), rng.choice((2, 3, 4))
    found = _feasible(processes, [policy], quantum)
    return (processes, quantum, found[0]) if found else None


def _average(policy: str, what: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (drawn_up := _one(rng, policy)):
            return None
        processes, quantum, segments = drawn_up
        ask = {
            "wait": ("Ortalama bekleme süresi kaçtır?", "What is the average waiting time?"),
            "turnaround": (
                "Ortalama tamamlanma süresi (gelişten bitişe kadar) kaçtır?",
                "What is the average turnaround time (from arrival to completion)?",
            ),
            "response": (
                "Süreçlerin işlemciyi ilk kez alana kadar geçen ortalama yanıt süresi kaçtır?",
                "What is the average response time, until each process first runs?",
            ),
        }[what][0 if tr else 1]
        steps = _per_process(processes, segments, tr, what)
        steps.append(("Ortalamayı al" if tr else "Take the average", "", _mean_of(4)))
        other, _ = schedule(processes, "sjf" if policy == "fcfs" else "fcfs")
        mistakes = [
            (
                _times(processes, segments, "turnaround" if what != "turnaround" else "wait"),
                "Bekleme, tamamlanma ve yanıt süresini karıştırmak"
                if tr
                else "Mixing up waiting, turnaround and response time",
            ),
            (
                _times(processes, other, what),
                "Başka bir sıralama yöntemini uygulamak" if tr else "Applying another policy",
            ),
            (
                _times(processes, segments, what) + sum(p.arrival for p in processes) / 4,
                "Geliş zamanlarını çıkarmayı unutmak" if tr else "Forgetting the arrival times",
            ),
            (
                _times(processes, segments, what) * 4 / 3,
                "Süreç sayısını yanlış almak" if tr else "Dividing by the wrong count",
            ),
        ]
        return Draft(
            _asked(processes, policy, quantum, tr, ask), steps, mistakes, gantt={0: segments}
        )

    return make


def _finishes(policy: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (drawn_up := _one(rng, policy)):
            return None
        processes, quantum, segments = drawn_up
        p = rng.choice(processes[1:])
        end = _ends(segments)[p.name]
        ask = (
            f"{p.name} süreci hangi anda tamamlanır?"
            if tr
            else f"At what time does process {p.name} finish?"
        )
        busy = [s for s in segments if s[0] == p.name]
        steps = [
            (
                f"{_order(segments, tr)}\n{p.name} en son {busy[-1][1]}. anda işlemciye geçer "
                f"ve kalanını bitirir"
                if tr
                else f"{_order(segments, tr)}\n{p.name} last gets the processor at {busy[-1][1]} "
                f"and finishes the rest",
                "",
                f"{busy[-1][1]} + {busy[-1][2] - busy[-1][1]}",
            )
        ]
        other, _ = schedule(processes, "sjf" if policy == "fcfs" else "fcfs")
        mistakes = [
            (end - p.arrival, "Tamamlanma süresini vermek" if tr else "Giving the turnaround"),
            (_ends(other)[p.name], "Başka bir yöntemi uygulamak" if tr else "Another policy"),
            (p.arrival + p.burst, "Beklemeyi hesaba katmamak" if tr else "Ignoring the waiting"),
            (end - p.burst, "Başlama anını vermek" if tr else "Giving a start time"),
        ]
        return Draft(
            _asked(processes, policy, quantum, tr, ask), steps, mistakes, gantt={0: segments}
        )

    return make


def _longest(policy: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (drawn_up := _one(rng, policy)):
            return None
        processes, quantum, segments = drawn_up
        waited = waits(processes, segments)
        most = max(waited.values())
        worst = [name for name, value in waited.items() if value == most]
        if len(worst) != 1:
            return None
        ask = "Hangi süreç en uzun süre bekler?" if tr else "Which process waits the longest?"
        steps = _per_process(processes, segments, tr, "wait")
        others = [
            (
                name,
                f"{name} yalnız {value} birim bekler" if tr else f"{name} waits only {value}",
            )
            for name, value in waited.items()
            if name != worst[0]
        ]
        return Draft(
            _asked(processes, policy, quantum, tr, ask),
            steps,
            [],
            gantt={0: segments},
            choice=(worst[0], others),
        )

    return make


def _running(policy: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (drawn_up := _one(rng, policy)):
            return None
        processes, quantum, segments = drawn_up
        at = rng.randrange(processes[-1].arrival, segments[-1][2] - 1)
        now = next(name for name, start, end in segments if start <= at < end)
        ask = (
            f"{at} ile {at + 1} anları arasında işlemcide hangi süreç çalışır?"
            if tr
            else f"Which process runs between time {at} and time {at + 1}?"
        )
        steps = [
            (
                f"{_order(segments, tr)}\n{at}–{at + 1} aralığı {now} sürecine aittir."
                if tr
                else f"{_order(segments, tr)}\nThe stretch {at}–{at + 1} belongs to {now}.",
                "",
                "",
            )
        ]
        ends = _ends(segments)

        def why(p: Process) -> str:
            if ends[p.name] <= at:
                return (
                    f"{p.name} bu andan önce bitmiştir" if tr else f"{p.name} has finished by then"
                )
            if p.arrival > at:
                return f"{p.name} henüz gelmemiştir" if tr else f"{p.name} has not arrived yet"
            return f"{p.name} o sırada sırasını bekler" if tr else f"{p.name} is still waiting then"

        others = [(p.name, why(p)) for p in processes if p.name != now]
        return Draft(
            _asked(processes, policy, quantum, tr, ask),
            steps,
            [],
            gantt={0: segments},
            choice=(now, others),
        )

    return make


def _compare(policy: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        processes, quantum = _processes(rng), rng.choice((2, 3, 4))
        against = rng.choice([p for p in ("fcfs", "sjf", "srtf", "rr") if p != policy])
        found = _feasible(processes, [policy, against], quantum)
        if not found:
            return None
        averages = [_times(processes, s, "wait") for s in found]
        if abs(averages[0] - averages[1]) < 0.5:
            return None
        ranked = sorted(zip(averages, (policy, against), found, strict=True), reverse=True)
        steps, gantt = [], {}
        for at, (name, (_, used, segments)) in enumerate(zip(("A", "B"), ranked, strict=True)):
            waited = waits(processes, segments)
            each = ", ".join(f"{p.name}={waited[p.name]}" for p in processes)
            say = (
                f"{capital(_POLICY[used][0])}. {_order(segments, tr)}\nBeklemeler: {each}."
                if tr
                else f"{capital(_POLICY[used][1])}. {_order(segments, tr)}\nWaiting: {each}."
            )
            total = " + ".join(str(waited[p.name]) for p in processes)
            steps.append((say, name, f"({total})/4"))
            gantt[at] = segments
        steps.append(("Aradaki fark" if tr else "The difference", "", "A - B"))
        head = (
            "Tek işlemcili bir sistemde şu dört süreç var:"
            if tr
            else "Four processes share one processor:"
        )
        worse, good = _policy(ranked[0][1], quantum, tr), _policy(ranked[1][1], quantum, tr)
        ask = (
            f"{worse} yerine {good} kullanılırsa ortalama bekleme süresi kaç birim azalır?"
            if tr
            else f"By how much does the average waiting time drop if {good} is used "
            f"instead of {worse}?"
        )
        gap = ranked[0][0] - ranked[1][0]
        mistakes = [
            (ranked[0][0], "Farkı almayıp tek sonucu vermek" if tr else "One result only"),
            (ranked[1][0], "Yalnız daha iyi ortalamayı vermek" if tr else "The better average"),
            (gap * 4, "Toplam farkı süreç sayısına bölmemek" if tr else "Not dividing the total"),
            (gap / 2, "Farkı bir de ikiye bölmek" if tr else "Halving the difference"),
        ]
        shown = policy if policy == "priority" else against
        prompt = f"{head}\n\n{_table(processes, shown, tr)}\n\n{capital(ask)}"
        return Draft(prompt, steps, mistakes, gantt=gantt)

    return make


def _unknown_burst(policy: str) -> Callable:
    """The average is given and one running time is not: an inverse question."""

    def make(rng: random.Random, tr: bool) -> Draft | None:
        processes, quantum = _processes(rng), rng.choice((2, 3, 4))
        hidden = rng.randrange(3)  # the last one seldom changes anyone's waiting
        name, true = processes[hidden].name, processes[hidden].burst
        averages, chart = {}, []
        for x in range(1, 31):
            tried = [replace(p, burst=x) if p.name == name else p for p in processes]
            segments, unclear = schedule(tried, policy, quantum)
            if x == true:
                if unclear or sum(e - s for _, s, e in segments) != segments[-1][2]:
                    return None
                chart = segments
            averages[x] = _times(tried, segments, "wait")
        target = averages[true]
        if [x for x, value in averages.items() if abs(value - target) < 1e-9] != [true]:
            return None
        ask = (
            f"{name} sürecinin işlemci süresi (x) bilinmiyor. Ortalama bekleme süresi "
            f"{number_text(target, tr)} olduğuna göre x kaçtır?"
            if tr
            else f"The burst (x) of process {name} is unknown. The average waiting time is "
            f"{number_text(target, tr)}. What is x?"
        )
        waited = waits([replace(p, burst=true) if p.name == name else p for p in processes], chart)
        total = " + ".join(str(v) for v in waited.values())
        steps = [
            (
                (f"x yerine değer deneyip sıralamayı kur. x = {true} için: {_order(chart, tr)}")
                if tr
                else f"Try values for x and build the schedule. With x = {true}: "
                f"{_order(chart, tr)}",
                "",
                f"({total})/4",
            ),
            (
                "Ortalama verilenle aynı: aranan süre" if tr else "The average matches: x is",
                "",
                f"{true}",
            ),
        ]
        near = [true + d for d in rng.sample((-2, -1, 1, 2, 3), 5) if 1 <= true + d <= 15]
        mistakes = [
            (
                float(x),
                f"x = {x} için ortalama {show(averages[x])} çıkar"
                if tr
                else f"With x = {x} the average is {show(averages[x])}",
            )
            for x in near
        ]
        return Draft(
            _asked(processes, policy, quantum, tr, ask, hidden=name),
            steps,
            mistakes,
            gantt={0: chart},
        )

    return make


def _switch_setting(rng, policy: str, tr: bool):
    """All processes are there at the start, and every change of process costs time."""
    if not (drawn_up := _one(rng, policy, together=True)):
        return None
    processes, quantum, segments = drawn_up
    cost = rng.choice((0.5, 1, 2)) if policy != "rr" else rng.choice((0.5, 1))
    told = (
        "Her bağlam değiştirme (işlemcinin bir süreçten diğerine geçmesi) "
        f"{number_text(cost, tr)} birim "
        f"zaman alıyor; ilk süreç başlarken kayıp yok."
        if tr
        else f"Each context switch from one process to another takes {number_text(cost, tr)} "
        "units; "
        f"starting the first process costs nothing."
    )
    return processes, quantum, segments, cost, told


def _efficiency(policy: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (setting := _switch_setting(rng, policy, tr)):
            return None
        processes, quantum, segments, cost, told = setting
        busy, switches = sum(p.burst for p in processes), len(segments) - 1
        ask = (
            f"{told} İşlemci verimi (yararlı işte geçen sürenin toplam süreye oranı) kaçtır?"
            if tr
            else f"{told} What is the processor's efficiency, useful time over total time?"
        )
        steps = [
            (
                "Yararlı süre" if tr else "Useful time",
                "B",
                " + ".join(str(p.burst) for p in processes),
            ),
            (
                f"{_order(segments, tr)}\n{switches} kez süreç değişir; kayıp"
                if tr
                else f"{_order(segments, tr)}\nThere are {switches} switches; the time lost is",
                "L",
                f"{switches} * {cost:g}",
            ),
            ("Verim" if tr else "Efficiency", "", "B / (B + L)"),
        ]
        mistakes = [
            (
                busy / (busy + cost * (switches + 1)),
                "İlk başlamayı da saymak" if tr else "Counting the start",
            ),
            (
                cost * switches / (busy + cost * switches),
                "Kayıp oranını vermek" if tr else "Giving the lost share",
            ),
            (
                (busy - cost * switches) / busy,
                "Kaybı yararlı süreden düşmek" if tr else "Subtracting the loss",
            ),
            (
                busy / (busy + cost * 3),
                "Değişme sayısını yanlış saymak" if tr else "Miscounting switches",
            ),
            (busy / (busy + cost), "Tek bir değişme saymak" if tr else "One switch only"),
        ]
        return Draft(
            _asked(processes, policy, quantum, tr, ask),
            steps,
            mistakes,
            probability=True,
            gantt={1: segments},
        )

    return make


def _overhead(policy: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (setting := _switch_setting(rng, policy, tr)):
            return None
        processes, quantum, segments, cost, told = setting
        ends = _ends(segments)
        before = {name: max(i for i, s in enumerate(segments) if s[0] == name) for name in ends}
        ask = (
            f"{told} Buna göre ortalama tamamlanma süresi (gelişten bitişe kadar) kaçtır?"
            if tr
            else f"{told} What is the average turnaround time (from arrival to completion)?"
        )
        steps = []
        for i, p in enumerate(processes):
            say = (
                f"{p.name}: kayıpsız bitiş + kendinden önceki {before[p.name]} değişme"
                if tr
                else f"{p.name}: finish without loss + {before[p.name]} switches before it"
            )
            if not i:
                say = f"{_order(segments, tr)}\n{say}"
            steps.append((say, f"w{i + 1}", f"{ends[p.name]} + {before[p.name]} * {cost:g}"))
        steps.append(("Ortalamayı al" if tr else "Take the average", "", _mean_of(4)))
        plain = sum(ends.values()) / 4
        mistakes = [
            (plain, "Bağlam değiştirme süresini unutmak" if tr else "Forgetting the switches"),
            (
                plain + cost * (len(segments) - 1),
                "Bütün değişmeleri her sürece eklemek" if tr else "Charging all switches to each",
            ),
            (
                plain + cost,
                "Her sürece tek değişme eklemek" if tr else "One switch for each process",
            ),
            (
                _times(processes, segments, "wait"),
                "Bekleme süresini vermek" if tr else "Giving the waiting time",
            ),
        ]
        return Draft(
            _asked(processes, policy, quantum, tr, ask), steps, mistakes, gantt={0: segments}
        )

    return make


def _newcomer(policy: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        processes, quantum = _processes(rng), rng.choice((2, 3, 4))
        burst = rng.choice([b for b in range(1, 13) if b not in {p.burst for p in processes}])
        extra = Process("P5", rng.randrange(1, 10), burst, 0)
        if extra.arrival in {p.arrival for p in processes}:
            return None
        five = [*processes, extra]
        found = _feasible(five, [policy], quantum)
        if not found or not (old := _feasible(processes, [policy], quantum)):
            return None
        segments = found[0]
        if _times(processes, segments, "wait") == _times(processes, old[0], "wait"):
            return None  # the newcomer must change something for the others
        urgency = ""
        if policy == "priority":  # it was drawn with priority 0, the most urgent
            urgency = ", önceliği 0" if tr else " and priority 0"
        ask = (
            f"Sisteme {extra.arrival}. anda işlemci süresi {burst}{urgency} olan beşinci bir süreç "
            f"(P5) daha geliyor. Beş sürecin ortalama bekleme süresi kaç olur?"
            if tr
            else f"A fifth process (P5) with burst {burst}{urgency} arrives at time "
            f"{extra.arrival}. What is the average waiting time of the five?"
        )
        steps = _per_process(five, segments, tr, "wait")
        steps.append(("Ortalamayı al" if tr else "Take the average", "", _mean_of(5)))
        waited = waits(five, segments)
        mistakes = [
            (_times(processes, old[0], "wait"), "P5'i hesaba katmamak" if tr else "Leaving P5 out"),
            (
                (sum(waits(processes, old[0]).values()) + waited["P5"]) / 5,
                "Ötekilerin beklemesinin değişmediğini sanmak"
                if tr
                else "Keeping the others' waiting as it was",
            ),
            (sum(waited.values()) / 4, "Beş yerine dörde bölmek" if tr else "Dividing by four"),
            (_times(five, segments, "turnaround"), "Tamamlanmayı vermek" if tr else "Turnaround"),
        ]
        return Draft(
            _asked(processes, policy, quantum, tr, ask), steps, mistakes, gantt={0: segments}
        )

    return make


def _spread(policy: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (drawn_up := _one(rng, policy)):
            return None
        processes, quantum, segments = drawn_up
        waited = waits(processes, segments)
        ask = (
            "En çok bekleyen sürecin bekleme süresi, ortalama bekleme süresinden kaç birim "
            "fazladır?"
            if tr
            else "By how much does the longest waiting time exceed the average waiting time?"
        )
        steps = _per_process(processes, segments, tr, "wait")
        worst = max(waited, key=waited.get)
        steps += [
            ("Ortalama" if tr else "The average", "m", _mean_of(4)),
            (
                f"En çok bekleyen {worst}" if tr else f"{worst} waits the longest",
                "",
                f"w{[p.name for p in processes].index(worst) + 1} - m",
            ),
        ]
        average = sum(waited.values()) / 4
        mistakes = [
            (float(waited[worst]), "Farkı almamak" if tr else "Not subtracting"),
            (average, "Ortalamayı vermek" if tr else "Giving the average"),
            (
                float(waited[worst] - min(waited.values())),
                "En az bekleyenden farkını almak" if tr else "Subtracting the smallest",
            ),
            (waited[worst] - average / 2, "Ortalamayı yanlış almak" if tr else "Wrong average"),
        ]
        return Draft(
            _asked(processes, policy, quantum, tr, ask), steps, mistakes, gantt={0: segments}
        )

    return make


def _quanta(rng: random.Random, tr: bool) -> Draft | None:
    processes = _processes(rng)
    small, large = sorted(rng.sample((2, 3, 4, 5, 6), 2))
    one, two = _feasible(processes, ["rr"], small), _feasible(processes, ["rr"], large)
    if not one or not two:
        return None
    averages = [_times(processes, one[0], "turnaround"), _times(processes, two[0], "turnaround")]
    if abs(averages[0] - averages[1]) < 0.5:
        return None
    steps, gantt = [], {}
    for at, (name, quantum, segments) in enumerate((("A", small, one[0]), ("B", large, two[0]))):
        ends = _ends(segments)
        total = " + ".join(f"({ends[p.name]} - {p.arrival})" for p in processes)
        say = (
            f"Zaman dilimi {quantum}. {_order(segments, tr)}"
            if tr
            else f"Quantum {quantum}. {_order(segments, tr)}"
        )
        steps.append((say, name, f"({total})/4"))
        gantt[at] = segments
    steps.append(("Aradaki fark" if tr else "The difference", "", "abs(A - B)"))
    head = (
        "Tek işlemcili bir sistemde süreçler çevrimsel sıralı (Round Robin) çalıştırılıyor:"
        if tr
        else "Processes run on one processor with Round Robin:"
    )
    ask = (
        f"Zaman dilimi {small} ile {large} karşılaştırıldığında ortalama tamamlanma süreleri "
        f"(gelişten bitişe kadar) arasındaki fark kaç birimdir?"
        if tr
        else f"Comparing a quantum of {small} with one of {large}, how far apart are the average "
        f"turnaround times (from arrival to completion)?"
    )
    gap = abs(averages[0] - averages[1])
    mistakes = [
        (averages[0], "Tek dilimin sonucunu vermek" if tr else "One quantum only"),
        (averages[1], "Öteki dilimin sonucunu vermek" if tr else "The other quantum only"),
        (gap * 4, "Toplam farkı bölmemek" if tr else "Not dividing the total"),
        (gap / 2, "Farkı ikiye bölmek" if tr else "Halving the difference"),
    ]
    prompt = f"{head}\n\n{_table(processes, 'rr', tr)}\n\n{ask}"
    return Draft(prompt, steps, mistakes, gantt=gantt)


def scheduling(policy: str) -> tuple[dict[str, Callable], dict[str, Callable]]:
    medium = {
        "wait": _average(policy, "wait"),
        "turnaround": _average(policy, "turnaround"),
        "finish": _finishes(policy),
        "longest": _longest(policy),
        "running": _running(policy),
    }
    hard = {
        "compare": _compare(policy),
        "unknown": _unknown_burst(policy),
        "newcomer": _newcomer(policy),
        "spread": _spread(policy),
    }
    if policy == "srtf":  # with everyone there at the start it would be SJF
        hard["response"] = _average(policy, "response")
    else:
        hard["efficiency"] = _efficiency(policy)
        hard["overhead"] = _overhead(policy)
    if policy == "rr":
        hard["quanta"] = _quanta
        medium["response"] = _average(policy, "response")
    return medium, hard
