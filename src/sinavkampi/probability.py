"""Probability: the questions of the standard distributions and rules."""

import math
import random
from collections.abc import Callable

from sinavkampi.drafts import Draft, capital, listed_names, number_text, percent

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


def _causes(rng: random.Random, tr: bool):
    """Two or three sources with their shares and rates, and a story that fits them."""
    count = rng.choice((2, 3))
    names = ["A", "B", "C"][:count]
    cuts = sorted(rng.sample(range(2, 19), count - 1))
    shares = [round((b - a) * 0.05, 2) for a, b in zip([0, *cuts], [*cuts, 20], strict=True)]
    rates = [r / 100 for r in rng.sample(range(1, 13), count)]
    story = _CAUSES[rng.randrange(len(_CAUSES))]
    words = story[:5] if tr else story[5:]
    listed = lambda values: ", ".join(  # noqa: E731
        f"{n} için {percent(v, tr)}" if tr else f"{percent(v, tr)} for {n}"
        for n, v in zip(names, values, strict=True)
    )
    head = f"{words[0].format(who=listed_names(names, tr))} {words[1]}: {listed(shares)}."
    return names, shares, rates, words, listed, head


def _joint_steps(names, shares, rates, tr: bool, times: int = 1, good: bool = False):
    """One step for each source, then their total."""
    power = "^2" if times == 2 else ""
    steps = []
    for i, name in enumerate(names):
        rate = f"(1 - {rates[i]:g})" if good else f"{rates[i]:g}{power}"
        say = f"{name}: pay × olasılık" if tr else f"{name}: share × probability"
        steps.append((say, f"j_{name}", f"{shares[i]:g} * {rate}"))
    steps.append(
        ("Toplam olasılık" if tr else "Total probability", "T", " + ".join(f"j_{n}" for n in names))
    )
    return steps


def _bayes(posterior: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        names, shares, rates, words, listed, head = _causes(rng, tr)
        joint = [s * r for s, r in zip(shares, rates, strict=True)]
        total = sum(joint)
        one = rng.randrange(len(names))
        ask = words[3].format(one=names[one]) if posterior else words[4]
        prompt = f"{head} {words[2]}: {listed(rates)}. {ask}"
        steps = _joint_steps(names, shares, rates, tr)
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
                    sum(rates) / len(names),
                    "Oranların düz ortalamasını almak" if tr else "Averaging the rates",
                ),
                (sum(rates), "Oranları toplamak" if tr else "Adding the rates"),
                (max(joint), "Tek kaynağı hesaplamak" if tr else "Counting one source only"),
                (1 - total, "Tümleyeni vermek" if tr else "Giving the complement"),
            ]
        return Draft(prompt, steps, mistakes, probability=True)

    return make


_OBSERVED = (
    (("kusursuz", "sound"), ("iki parçanın ikisinin de hatalı", "two parts are both defective")),
    (
        ("istenmeyen olmadığı", "not junk"),
        ("iki e-postanın ikisinin de istenmeyen", "two messages are both junk"),
    ),
    (
        ("zamanında teslim edildiği", "on time"),
        ("iki gönderinin ikisinin de geç kaldığı", "two parcels are both late"),
    ),
)
_GOOD = (
    "Rastgele seçilen bir parçanın kusursuz olduğu görülüyor. Bu parçanın {one} makinesinden "
    "gelme olasılığı kaçtır?",
    "Rastgele seçilen bir e-postanın istenmeyen olmadığı görülüyor. Bu e-postanın {one} "
    "sunucusundan gelmiş olma olasılığı kaçtır?",
    "Rastgele seçilen bir gönderinin zamanında teslim edildiği görülüyor. Bu gönderinin {one} "
    "firmasıyla yollanmış olma olasılığı kaçtır?",
)
_GOOD_EN = (
    "A part picked at random is sound. What is the probability that it came from machine {one}?",
    "A message picked at random is not junk. What is the probability that it came through "
    "server {one}?",
    "A parcel picked at random arrives on time. What is the probability that courier {one} "
    "carried it?",
)
_TWICE = (
    "Aynı makineden gelen iki parçanın ikisi de hatalı çıkıyor. Bu makinenin {one} olma "
    "olasılığı kaçtır?",
    "Aynı sunucudan gelen iki e-postanın ikisi de istenmeyen çıkıyor. Bu sunucunun {one} olma "
    "olasılığı kaçtır?",
    "Aynı firmayla yollanan iki gönderinin ikisi de geç kalıyor. Bu firmanın {one} olma "
    "olasılığı kaçtır?",
)
_TWICE_EN = (
    "Two parts from the same machine are both defective. What is the probability that the "
    "machine is {one}?",
    "Two messages from the same server are both junk. What is the probability that the server "
    "is {one}?",
    "Two parcels sent with the same courier are both late. What is the probability that the "
    "courier is {one}?",
)


def _bayes_other(kind: str) -> Callable:
    """Posterior after a sound item, after two bad ones, or a rate worked back from it."""

    def make(rng: random.Random, tr: bool) -> Draft | None:
        names, shares, rates, words, listed, head = _causes(rng, tr)
        which = next(
            i for i, story in enumerate(_CAUSES) if story[0] == words[0] or story[5] == words[0]
        )
        one = rng.randrange(len(names))
        if kind == "good":
            ask = (_GOOD if tr else _GOOD_EN)[which].format(one=names[one])
            good = [s * (1 - r) for s, r in zip(shares, rates, strict=True)]
            steps = _joint_steps(names, shares, rates, tr, good=True)
            steps.append(("Bayes kuralı" if tr else "Bayes' rule", "", f"j_{names[one]} / T"))
            mistakes = [
                (shares[one], "Ön olasılığı cevap sanmak" if tr else "The prior"),
                (good[one], "Toplam olasılığa bölmemek" if tr else "Not dividing by the total"),
                (
                    shares[one]
                    * rates[one]
                    / sum(s * r for s, r in zip(shares, rates, strict=True)),
                    "Koşulun tersini kullanmak" if tr else "Using the opposite condition",
                ),
                (1 - rates[one], "Yalnız kaynağın oranını vermek" if tr else "The rate alone"),
            ]
            prompt = f"{head} {words[2]}: {listed(rates)}. {ask}"
        elif kind == "twice":
            ask = (_TWICE if tr else _TWICE_EN)[which].format(one=names[one])
            joint = [s * r * r for s, r in zip(shares, rates, strict=True)]
            single = [s * r for s, r in zip(shares, rates, strict=True)]
            steps = _joint_steps(names, shares, rates, tr, times=2)
            steps.append(("Bayes kuralı" if tr else "Bayes' rule", "", f"j_{names[one]} / T"))
            mistakes = [
                (
                    single[one] / sum(single),
                    "İkinci gözlemi saymamak" if tr else "One observation only",
                ),
                (joint[one], "Toplam olasılığa bölmemek" if tr else "Not dividing by the total"),
                (shares[one], "Ön olasılığı cevap sanmak" if tr else "The prior"),
                (
                    (single[one] / sum(single)) ** 2,
                    "Sonsal olasılığın karesini almak" if tr else "Squaring the posterior",
                ),
            ]
            prompt = f"{head} {words[2]}: {listed(rates)}. {ask}"
        else:  # the rate of one source, given how likely it is to be the one
            joint = [s * r for s, r in zip(shares, rates, strict=True)]
            posterior = round(joint[one] / sum(joint), 4)
            rest_value = sum(j for i, j in enumerate(joint) if i != one)
            worked = posterior * rest_value / (shares[one] * (1 - posterior))
            if abs(worked - rates[one]) > 4e-5:
                return None
            others = [n for i, n in enumerate(names) if i != one]
            told = ", ".join(
                f"{n} için {percent(rates[i], tr)}" if tr else f"{percent(rates[i], tr)} for {n}"
                for i, n in enumerate(names)
                if i != one
            )
            ask = (
                f"{words[2]}: {told}; {names[one]} için bilinmiyor. {words[3].split('.')[0]}; "
                "bunun "
                f"{names[one]} kaynaklı olma olasılığı {number_text(posterior, tr)}. {names[one]} "
                "için "
                f"oran (yüzde değil, ondalık olarak) kaçtır?"
                if tr
                else f"{words[2]}: {told}; unknown for {names[one]}. Given such an item, the "
                f"probability that {names[one]} is its source is {number_text(posterior, tr)}. "
                "What is "
                f"the rate for {names[one]}, as a decimal?"
            )
            prompt = f"{head} {ask}"
            rest = " + ".join(
                f"{shares[i]:g} * {rates[i]:g}" for i in range(len(names)) if i != one
            )
            steps = [
                (
                    "Öteki kaynaklardan gelen olasılık" if tr else "What the other sources give",
                    "R",
                    rest,
                ),
                (
                    "Aranan orana r diyelim; p bu kaynağın payı, R öteki kaynaklardan gelen "
                    "toplam. p·r / (p·r + R) = sonsal olasılık denklemini r için çöz"
                    if tr
                    else "Call the unknown rate r; p is the share of this source and R what the "
                    "others give. Solve p·r / (p·r + R) = posterior for r",
                    "r",
                    f"{posterior:g} * R / ({shares[one]:g} * (1 - {posterior:g}))",
                ),
            ]
            mistakes = [
                (posterior, "Sonsal olasılığı oran sanmak" if tr else "Posterior for the rate"),
                (
                    rates[one] * shares[one],
                    "Payı bölmeyi unutmak" if tr else "Leaving the share in",
                ),
                (
                    posterior * shares[one],
                    "Payla çarpıp bırakmak" if tr else "Multiplying by the share",
                ),
                (
                    rates[names.index(others[0])],
                    "Öteki oranı vermek" if tr else "Another source's rate",
                ),
                (rates[one] / 2, "Denklemi yanlış kurmak" if tr else "A wrong equation"),
            ]
        return Draft(prompt, steps, mistakes, probability=True)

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


def _counted(setup: str, tr: bool) -> tuple[str, str]:
    """What a story counts, and how it says that there was at least one."""
    if "seçenekli" in setup or "guesses" in setup:
        return (
            ("doğru yapılan soru sayısı", "En az bir soruyu doğru yaptığı")
            if tr
            else ("the number of right answers", "at least one answer was right")
        )
    if "üretim hattında" in setup or "production line" in setup:
        return (
            ("hatalı ürün sayısı", "En az bir ürünün hatalı olduğu")
            if tr
            else ("the number of defective items", "at least one item was defective")
        )
    return (
        ("isabet sayısı", "En az bir isabet olduğu")
        if tr
        else ("the number of scores", "the player scored at least once")
    )


def _trials(rng: random.Random, tr: bool):
    which = rng.randrange(len(_TRIALS))
    n = rng.randint(6, 12)
    m = rng.choice((4, 5))
    p = 1 / m if which == 0 else rng.choice((0.1, 0.15, 0.2, 0.25, 0.3, 0.4))
    q = round(1 - p, 4)
    story = _TRIALS[which]
    setup, event = story[:2] if tr else story[2:]
    pmf = lambda i, size=n: math.comb(size, i) * p**i * q ** (size - i)  # noqa: E731
    term = lambda i: f"comb({n},{i}) * {p:g}^{i} * {q:g}^{n - i}"  # noqa: E731
    return n, p, q, setup.format(n=n, m=m, p=number_text(p, tr)), event, pmf, term


def _probability_of(event: str, tr: bool) -> str:
    return f"{capital(event)} olasılığı kaçtır?" if tr else f"What is the probability of {event}?"


def _binomial(at_least: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        n, p, q, setup, event, pmf, term = _trials(rng, tr)
        k = 3 if at_least else rng.randint(2, 4)
        if at_least:
            what = event.format(k=f"en az {k}" if tr else f"at least {k}")
        else:
            what = event.format(k=f"tam olarak {k}" if tr else f"exactly {k}")
        if at_least:
            steps = [(f"P(X = {i})", f"p{i}", term(i)) for i in range(k)]
            say = f"Tümleyen: 1 − P(X < {k})" if tr else f"Complement: 1 − P(X < {k})"
            steps.append((say, "", "1 - (p0 + p1 + p2)"))
            below = sum(pmf(i) for i in range(k))
            mistakes = [
                (below, "Tümleyeni almayı unutmak" if tr else "Forgetting the complement"),
                (1 - below - pmf(k), "“En az” yerine “fazla” hesaplamak" if tr else "“More than”"),
                (pmf(k), "Yalnız tam o değeri hesaplamak" if tr else "Taking only that value"),
                (1 - pmf(0) - pmf(1), "Bir terimi atlamak" if tr else "Leaving a term out"),
            ]
        else:
            say = "Kaç farklı sırada olabilir" if tr else "In how many orders"
            steps = [
                (say, "c", f"comb({n},{k})"),
                (
                    "Binom formülü" if tr else "The binomial formula",
                    "",
                    f"c * {p:g}^{k} * {q:g}^{n - k}",
                ),
            ]
            mistakes = [
                (p**k * q ** (n - k), "Kombinasyonu unutmak" if tr else "No combinations"),
                (math.comb(n, k) * p**k, "Başarısızlıkları unutmak" if tr else "No failures"),
                (
                    sum(pmf(i) for i in range(k + 1)),
                    "Birikimli olasılık almak" if tr else "Cumulating",
                ),
                (
                    math.comb(n, k) * q**k * p ** (n - k),
                    "p ile q'yu karıştırmak" if tr else "p and q swapped",
                ),
            ]
        return Draft(f"{setup} {_probability_of(what, tr)}", steps, mistakes, probability=True)

    return make


def _binomial_given(rng: random.Random, tr: bool) -> Draft | None:
    _, _, _, setup, event, pmf, term = _trials(rng, tr)
    k = rng.randint(1, 3)
    what = event.format(k=f"tam olarak {k}" if tr else f"exactly {k}")
    once = _counted(setup, tr)[1]
    ask = (
        f"{once} biliniyor. Buna göre {what} olasılığı kaçtır?"
        if tr
        else f"It is known that {once}. What is then the probability of {what}?"
    )
    steps = [
        ("Hiç olmaması" if tr else "Never", "p0", term(0)),
        (f"P(X = {k})", "pk", term(k)),
        (
            "Koşullu olasılık: P(X = k) / P(X ≥ 1)" if tr else "Conditional: P(X = k) / P(X ≥ 1)",
            "",
            "pk / (1 - p0)",
        ),
    ]
    mistakes = [
        (pmf(k), "Koşulu hesaba katmamak" if tr else "Ignoring the condition"),
        (pmf(k) / pmf(0), "Yanlış olaya bölmek" if tr else "Dividing by the wrong event"),
        (pmf(k) * (1 - pmf(0)), "Bölmek yerine çarpmak" if tr else "Multiplying instead"),
        (pmf(k) / (1 - pmf(0) - pmf(1)), "“En az bir”i yanlış saymak" if tr else "Wrong condition"),
        (1 - pmf(0), "Koşulun olasılığını vermek" if tr else "The condition's probability"),
    ]
    return Draft(f"{setup} {ask}", steps, mistakes, probability=True)


def _binomial_between(rng: random.Random, tr: bool) -> Draft | None:
    _, _, _, setup, event, pmf, term = _trials(rng, tr)
    a = rng.randint(1, 3)
    b = a + 2
    what = event.format(k=f"en az {a}, en çok {b}" if tr else f"at least {a} and at most {b}")
    steps = [(f"P(X = {i})", f"p{i}", term(i)) for i in range(a, b + 1)]
    steps.append(("Topla" if tr else "Add them", "", " + ".join(f"p{i}" for i in range(a, b + 1))))
    inside = sum(pmf(i) for i in range(a, b + 1))
    mistakes = [
        (inside - pmf(a), "Alt sınırı dışarıda bırakmak" if tr else "Leaving out the lower end"),
        (inside - pmf(b), "Üst sınırı dışarıda bırakmak" if tr else "Leaving out the upper end"),
        (1 - inside, "Tümleyeni vermek" if tr else "The complement"),
        (pmf(a) + pmf(b), "Yalnız uçları toplamak" if tr else "Only the two ends"),
    ]
    return Draft(f"{setup} {_probability_of(what, tr)}", steps, mistakes, probability=True)


def _binomial_size(rng: random.Random, tr: bool) -> Draft | None:
    p = rng.choice((0.02, 0.04, 0.05, 0.08, 0.1, 0.12, 0.15, 0.18, 0.2, 0.25, 0.3, 0.35, 0.4))
    goal = rng.choice((0.5, 0.75, 0.8, 0.9, 0.95, 0.98, 0.99))
    need = math.log(1 - goal) / math.log(1 - p)
    if not 2 <= need <= 80 or abs(need - round(need)) < 0.02:
        return None
    n = math.ceil(need)
    ask = (
        f"Her denemede başarı olasılığı {number_text(p, tr)} ve denemeler bağımsız. En az bir "
        "başarı "
        f"görme olasılığının {number_text(goal, tr)} veya daha büyük olması için en az kaç deneme "
        "gerekir?"
        if tr
        else f"Each independent trial succeeds with probability {number_text(p, tr)}. What is the "
        "smallest "
        "number of trials that makes the probability of at least one success "
        f"{number_text(goal, tr)} or more?"
    )
    steps = [
        (
            f"1 − {1 - p:g}ⁿ ≥ {goal:g} olmalı; n için sınır"
            if tr
            else f"1 − {1 - p:g}ⁿ ≥ {goal:g}, so n has a lower limit",
            "",
            f"ln(1 - {goal:g}) / ln(1 - {p:g})",
        ),
        ("Yukarıya yuvarla" if tr else "Round up", "", f"{n}"),
    ]
    mistakes = [
        (float(n - 1), "Aşağıya yuvarlamak" if tr else "Rounding down"),
        (
            float(math.ceil(goal / p)),
            "Olasılıkları toplanır sanmak" if tr else "Adding probabilities",
        ),
        (float(n + 1), "Bir deneme fazla saymak" if tr else "One too many"),
        (float(n + 3), "Sınırı yanlış hesaplamak" if tr else "A wrong limit"),
    ]
    return Draft(ask, steps, mistakes)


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


def _arrivals(rng: random.Random, tr: bool):
    rate = rng.randint(3, 12)
    minutes = rng.choice((10, 15, 20, 30, 40, 45, 90))
    mean = rate * minutes / 60
    if not 0.5 <= mean <= 6:
        return None
    story = _ARRIVALS[rng.randrange(len(_ARRIVALS))]
    setup, thing = story[:2] if tr else story[2:]
    return rate, minutes, mean, setup.format(r=rate), thing


def _pmf(i: int, mu: float) -> float:
    return math.exp(-mu) * mu**i / math.factorial(i)


def _term(i: int, mu: str = "mu") -> str:
    return f"exp(-{mu}) * {mu}^{i} / factorial({i})"


def _scaled(rate: int, minutes: int, tr: bool, name: str = "mu"):
    say = "Ortalamayı süreye ölçekle" if tr else "Scale the mean to the time window"
    return (say, name, f"{rate} * {minutes} / 60")


def _poisson(at_least: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (drawn_up := _arrivals(rng, tr)):
            return None
        rate, minutes, mean, setup, thing = drawn_up
        k = rng.choice((2, 3)) if at_least else rng.randint(1, 4)
        if tr:
            ask = (
                f"{setup} (Poisson süreci). {minutes} dakikada "
                f"{'en az' if at_least else 'tam olarak'} {k} {thing} olasılığı kaçtır?"
            )
        else:
            ask = (
                f"{setup} (a Poisson process). What is the probability of "
                f"{'at least' if at_least else 'exactly'} {k} {thing} in {minutes} minutes?"
            )
        steps = [_scaled(rate, minutes, tr)]
        if at_least:
            steps += [(f"P(X = {i})", f"p{i}", _term(i)) for i in range(k)]
            below = " + ".join(f"p{i}" for i in range(k))
            steps.append(("Tümleyenini al" if tr else "Take the complement", "", f"1 - ({below})"))
            total = sum(_pmf(i, mean) for i in range(k))
            mistakes = [
                (total, "Tümleyeni almayı unutmak" if tr else "Forgetting the complement"),
                (
                    1 - total - _pmf(k, mean),
                    "“En az” yerine “fazla” hesaplamak" if tr else "“More than”",
                ),
                (
                    1 - sum(_pmf(i, rate) for i in range(k)),
                    "Ortalamayı ölçeklememek" if tr else "Unscaled mean",
                ),
                (
                    _pmf(k, mean),
                    "Yalnız tam o değeri hesaplamak" if tr else "Taking only that value",
                ),
            ]
        else:
            steps.append(("Poisson formülü" if tr else "The Poisson formula", "", _term(k)))
            mistakes = [
                (_pmf(k, rate), "Ortalamayı süreye ölçeklememek" if tr else "Unscaled mean"),
                (math.exp(-mean) * mean**k, "k! ile bölmeyi unutmak" if tr else "Forgetting k!"),
                (
                    sum(_pmf(i, mean) for i in range(k + 1)),
                    "Birikimli olasılık almak" if tr else "Cumulating",
                ),
                (_pmf(k - 1, mean), "k yerine k−1 kullanmak" if tr else "Using k − 1"),
            ]
        return Draft(ask, steps, mistakes, probability=True)

    return make


def _poisson_rate(rng: random.Random, tr: bool) -> Draft | None:
    rate = rng.randint(2, 15)
    minutes = rng.choice((5, 10, 15, 20, 30))
    none = round(math.exp(-rate * minutes / 60), 4)
    if not 0.02 <= none <= 0.8:
        return None
    ask = (
        f"Bir santrale gelen çağrılar Poisson sürecine uyuyor. {minutes} dakikalık bir aralıkta "
        f"hiç çağrı gelmeme olasılığı {number_text(none, tr)}. Saatte ortalama kaç çağrı gelir? "
        "(en yakın "
        f"tam sayı)"
        if tr
        else f"Calls arrive as a Poisson process. The probability of no call in {minutes} minutes "
        f"is {number_text(none, tr)}. How many calls come in an hour on average, to the nearest "
        "whole number?"
    )
    steps = [
        (
            "P(X = 0) = e^(−μ), buradan μ" if tr else "P(X = 0) = e^(−μ) gives μ",
            "mu",
            f"0 - ln({none:g})",
        ),
        ("Saate çevir" if tr else "Scale to an hour", "h", f"mu * 60 / {minutes}"),
        ("En yakın tam sayı" if tr else "The nearest whole number", "", f"{rate}"),
    ]
    mistakes = [
        (float(round(-math.log(none))) or 1.0, "Saate çevirmeyi unutmak" if tr else "No scaling"),
        (
            float(round((1 - none) * 60 / minutes)),
            "Tümleyeni ortalama sanmak" if tr else "Complement as mean",
        ),
        (float(rate + rng.choice((2, 3))), "Ölçeklemeyi yanlış yapmak" if tr else "Wrong scaling"),
        (float(rate * 2), "Süreyi iki katı almak" if tr else "Twice the window"),
        (float(max(rate - 2, 1)), "Logaritmayı yanlış almak" if tr else "Wrong logarithm"),
    ]
    return Draft(ask, steps, mistakes)


def _poisson_windows(rng: random.Random, tr: bool) -> Draft | None:
    rate = rng.randint(3, 12)
    first, second = rng.sample((10, 15, 20, 30), 2)
    if not (0.4 <= rate * first / 60 <= 4 and 0.4 <= rate * second / 60 <= 4):
        return None
    mu, nu = rate * first / 60, rate * second / 60
    setup = _ARRIVALS[0][0 if tr else 2].format(r=rate)
    ask = (
        f"{setup} (Poisson süreci). İlk {first} dakikada hiç çağrı gelmeyip onu izleyen {second} "
        f"dakikada en az bir çağrı gelme olasılığı kaçtır?"
        if tr
        else f"{setup} (a Poisson process). What is the probability of no call in the first "
        f"{first} "
        f"minutes and at least one in the {second} minutes after them?"
    )
    steps = [
        _scaled(rate, first, tr, "mu"),
        _scaled(rate, second, tr, "nu"),
        (
            "Ayrık aralıklar bağımsızdır" if tr else "Separate windows are independent",
            "",
            "exp(-mu) * (1 - exp(-nu))",
        ),
    ]
    mistakes = [
        (math.exp(-mu), "Yalnız ilk aralığı hesaplamak" if tr else "First window only"),
        (1 - math.exp(-nu), "Yalnız ikinci aralığı hesaplamak" if tr else "Second window only"),
        (
            min(math.exp(-mu) + 1 - math.exp(-nu), 1.0),
            "Çarpmak yerine toplamak" if tr else "Adding",
        ),
        (
            math.exp(-mu) * math.exp(-nu),
            "“En az bir”i “hiç” sanmak" if tr else "None for at least one",
        ),
        (
            math.exp(-nu) * (1 - math.exp(-mu)),
            "Aralıkların sırasını karıştırmak" if tr else "Windows swapped",
        ),
    ]
    return Draft(ask, steps, mistakes, probability=True)


def _poisson_given(rng: random.Random, tr: bool) -> Draft | None:
    if not (drawn_up := _arrivals(rng, tr)):
        return None
    rate, minutes, mean, setup, thing = drawn_up
    k = rng.randint(1, 3)
    once = {
        "çağrı gelme": "en az bir çağrı geldiği",
        "hata kaydı düşme": "en az bir hata kaydı düştüğü",
        "müşteri gelme": "en az bir müşteri geldiği",
    }
    ask = (
        f"{setup} (Poisson süreci). {minutes} dakikada {once[thing]} biliniyor. Tam olarak {k} "
        f"{thing} olasılığı kaçtır?"
        if tr
        else f"{setup} (a Poisson process). There was at least one in {minutes} minutes. What is "
        f"the probability of exactly {k} {thing}?"
    )
    steps = [
        _scaled(rate, minutes, tr),
        ("P(X = 0)", "p0", "exp(-mu)"),
        (f"P(X = {k})", "pk", _term(k)),
        ("Koşullu olasılık" if tr else "Conditional probability", "", "pk / (1 - p0)"),
    ]
    mistakes = [
        (_pmf(k, mean), "Koşulu hesaba katmamak" if tr else "Ignoring the condition"),
        (
            _pmf(k, mean) * (1 - _pmf(0, mean)),
            "Bölmek yerine çarpmak" if tr else "Multiplying instead",
        ),
        (1 - _pmf(0, mean), "Koşulun olasılığını vermek" if tr else "The condition's probability"),
        (
            _pmf(k, mean) / _pmf(0, mean),
            "Yanlış olaya bölmek" if tr else "Dividing by the wrong event",
        ),
        (_pmf(k, rate) / (1 - _pmf(0, rate)), "Ortalamayı ölçeklememek" if tr else "Unscaled mean"),
    ]
    return Draft(ask, steps, mistakes, probability=True)


def _exponential_medium(rng: random.Random, tr: bool) -> Draft:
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
    say = "P(X > t)"
    if given:
        say = (
            "Belleksizlik: geçmiş süre hesaba girmez"
            if tr
            else "Memorylessness: the past does not count"
        )
    steps = [
        ("Oran parametresi" if tr else "The rate", "λ", f"1 / {mean}"),
        (say, "", f"exp(-λ * {t})"),
    ]
    if given:
        forgot = (
            math.exp(-(t + given) / mean),
            "Belleksizliği kullanmamak" if tr else "No memorylessness",
        )
    else:
        forgot = (
            survive / mean,
            "Yoğunluk değerini olasılık sanmak" if tr else "Taking the density",
        )
    mistakes = [
        (1 - survive, "Tümleyeni hesaplamak" if tr else "Computing the complement"),
        forgot,
        (math.exp(-mean / t), "Üssü ters kurmak" if tr else "Turning the exponent over"),
        (t / (t + mean), "Üstel yerine oran kurmak" if tr else "Using a ratio"),
    ]
    return Draft(prompt, steps, mistakes, probability=True)


def _exponential_hard(rng: random.Random, tr: bool) -> Draft:
    first, second = rng.sample((4, 5, 6, 8, 10, 12, 15, 20), 2)
    t = rng.randint(3, 12)
    both = rng.random() < 0.5
    p, q = math.exp(-t / first), math.exp(-t / second)
    if both:
        how = "p * q"
        rule = (
            "Sistemin çalışması için ikisinin de sağlam olması gerekiyor."
            if tr
            else "The system needs both of them."
        )
    else:
        how = "1 - (1 - p) * (1 - q)"
        rule = (
            "Sistem, ikisinden en az biri sağlamsa çalışıyor."
            if tr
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
        ("İkisini birleştir" if tr else "Combine them", "", how),
    ]
    mistakes = [
        (
            1 - (1 - p) * (1 - q) if both else p * q,
            "“İkisi de” ile “en az biri”ni karıştırmak" if tr else "Both or either",
        ),
        ((p + q) / 2, "Olasılıkların ortalamasını almak" if tr else "Averaging"),
        (1 - p * q, "Tümleyeni yanlış yerde almak" if tr else "Wrong complement"),
        (math.exp(-t / (first + second)), "Ortalamaları toplamak" if tr else "Adding the means"),
    ]
    return Draft(prompt, steps, mistakes, probability=True)


def _exponential_known(rng: random.Random, tr: bool) -> Draft | None:
    mean = rng.choice((4, 5, 8, 10, 12, 15, 20))
    a = rng.randint(2, 10)
    b = a + rng.randint(3, 15)
    given = round(math.exp(-a / mean), 4)
    prompt = (
        f"Bir parçanın ömrü üstel dağılıma uyuyor ve {a} aydan uzun çalışma olasılığı "
        f"{number_text(given, tr)}. {b} aydan uzun çalışma olasılığı kaçtır?"
        if tr
        else f"A part's lifetime is exponential and it lasts more than {a} months with probability "
        f"{number_text(given, tr)}. What is the probability that it lasts more than {b} months?"
    )
    steps = [
        ("Verilenden oranı bul" if tr else "Find the rate", "λ", f"0 - ln({given:g}) / {a}"),
        (f"P(X > {b})", "", f"exp(-λ * {b})"),
    ]
    steps.insert(1, ("Ortalama ömür" if tr else "The mean lifetime", "m", "1 / λ"))
    mistakes = [
        (
            given * a / b,
            "Olasılığı süreyle doğru orantılı sanmak" if tr else "In proportion to time",
        ),
        (1 - math.exp(-b / mean), "Tümleyeni hesaplamak" if tr else "The complement"),
        (given ** (b - a), "Kuvveti yanlış almak" if tr else "Wrong power"),
        (math.exp(-(b - a) / mean), "Farkın süresini kullanmak" if tr else "Using the difference"),
        (given * given, "Olasılığın karesini almak" if tr else "Squaring"),
    ]
    return Draft(prompt, steps, mistakes, probability=True)


def _exponential_time(rng: random.Random, tr: bool) -> Draft | None:
    mean = rng.choice((5, 8, 10, 12, 20, 24, 36))
    keep = rng.choice((0.2, 0.25, 0.4, 0.6, 0.75, 0.9))
    _ = -mean * math.log(keep)
    prompt = (
        f"Bir cihazın ömrü ortalaması {mean} ay olan üstel dağılıma uyuyor. Üretici, cihazların "
        f"{percent(keep, tr)} kadarının hâlâ çalıştığı süreyi garanti süresi olarak açıklayacak. "
        "Bu "
        f"süre kaç aydır?"
        if tr
        else f"A device's lifetime is exponential with a mean of {mean} months. After how many "
        f"months are {percent(keep, tr)} of the devices still working?"
    )
    logs = (
        f"e^(−t/{mean}) = {number_text(keep, tr)} denkleminde iki tarafın doğal logaritması "
        f"−t/{mean} eder"
        if tr
        else f"Taking the natural logarithm of both sides of e^(−t/{mean}) = "
        f"{number_text(keep, tr)} gives −t/{mean}"
    )
    steps = [
        (logs, "L", f"ln({keep:g})"),
        ("t için çöz" if tr else "Solve for t", "", f"0 - {mean} * L"),
    ]
    mistakes = [
        (-mean * math.log(1 - keep), "Tümleyeni kullanmak" if tr else "Using the complement"),
        (mean * keep, "Ortalamayı oranla çarpmak" if tr else "Mean times the share"),
        (mean * (1 - keep), "Ortalamayı kalanla çarpmak" if tr else "Mean times the rest"),
        (mean * math.log(2), "Ortancayı vermek" if tr else "Giving the median"),
        (-math.log(keep) / mean, "Ortalamayı bölmek" if tr else "Dividing by the mean"),
    ]
    return Draft(prompt, steps, mistakes)


def _exponential_range(rng: random.Random, tr: bool) -> Draft | None:
    mean = rng.choice((5, 8, 10, 12, 20))
    a = rng.randint(2, 8)
    b = a + rng.randint(3, 12)
    value = 1 - math.exp(-(b - a) / mean)
    prompt = (
        f"Bir pompanın ömrü ortalaması {mean} ay olan üstel dağılıma uyuyor. {a} aydan uzun "
        f"çalıştığı biliniyor. {b}. aydan önce bozulma olasılığı kaçtır?"
        if tr
        else f"A pump's lifetime is exponential with a mean of {mean} months. It is known to have "
        f"lasted more than {a} months. What is the probability that it fails before month {b}?"
    )
    steps = [
        (f"P(X > {a})", "p", f"exp(-{a} / {mean})"),
        (f"P(X > {b})", "q", f"exp(-{b} / {mean})"),
        ("Koşullu olasılık" if tr else "Conditional probability", "", "(p - q) / p"),
    ]
    mistakes = [
        (math.exp(-a / mean) - math.exp(-b / mean), "Koşula bölmemek" if tr else "No division"),
        (1 - math.exp(-b / mean), "Koşulu hesaba katmamak" if tr else "Ignoring the condition"),
        (1 - value, "Tümleyeni vermek" if tr else "The complement"),
        (1 - math.exp(-a / mean), "Yanlış olayı hesaplamak" if tr else "The wrong event"),
    ]
    return Draft(prompt, steps, mistakes, probability=True)


def _bus(rng: random.Random, tr: bool):
    a = rng.choice((0, 1, 2, 3, 5, 8, 10, 15, 20))
    b = a + rng.choice((10, 12, 15, 18, 20, 24, 30, 36, 40, 45))
    c, d = sorted(rng.sample(range(a + 1, b), 2))
    head = (
        f"Bir otobüsü bekleme süresi (dakika) [{a}, {b}] aralığında düzgün dağılıyor. "
        if tr
        else f"The wait for a bus, in minutes, is uniform on [{a}, {b}]. "
    )
    return a, b, c, d, head


def _uniform(conditional: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft:
        a, b, c, d, prompt = _bus(rng, tr)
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
        return Draft(prompt, steps, mistakes, probability=True)

    return make


def _uniform_time(rng: random.Random, tr: bool) -> Draft:
    a, b, _, _, head = _bus(rng, tr)
    keep = rng.choice((0.1, 0.2, 0.25, 0.3, 0.4, 0.75))
    ask = (
        f"Yolcuların {percent(keep, tr)} kadarı kaç dakikadan uzun bekler?"
        if tr
        else f"{percent(keep, tr)} of the passengers wait longer than how many minutes?"
    )
    steps = [
        ("Aralığın uzunluğu" if tr else "Length of the range", "L", f"{b} - {a}"),
        (
            "P(X > t) = (b − t) / L denkleminden t" if tr else "Solve (b − t) / L for t",
            "",
            f"{b} - {keep:g} * L",
        ),
    ]
    mistakes = [
        (a + keep * (b - a), "Alttan saymak (P(X < t))" if tr else "Counting from below"),
        (b * keep, "Üst sınırı oranla çarpmak" if tr else "Upper bound times the share"),
        (b * (1 - keep), "Alt sınırı unutmak" if tr else "Forgetting the lower bound"),
        ((a + b) / 2, "Ortalamayı vermek" if tr else "Giving the mean"),
        (keep * (b - a), "Aralık içindeki uzunluğu vermek" if tr else "Only the length"),
    ]
    return Draft(head + ask, steps, mistakes)


def _uniform_variance(rng: random.Random, tr: bool) -> Draft:
    a, b, _, _, head = _bus(rng, tr)
    ask = (
        "Bekleme süresine X dersek E[X²] kaçtır?"
        if tr
        else "Calling the waiting time X, what is E[X²]?"
    )
    mean, variance = (a + b) / 2, (b - a) ** 2 / 12
    steps = [
        ("Ortalama" if tr else "The mean", "m", f"({a} + {b}) / 2"),
        (
            "Düzgün dağılımın varyansı" if tr else "Variance of the uniform",
            "v",
            f"({b} - {a})^2 / 12",
        ),
        ("E[X²] = Var(X) + (E[X])²", "", "v + m^2"),
    ]
    mistakes = [
        (mean * mean, "Varyansı eklemeyi unutmak" if tr else "Forgetting the variance"),
        (variance, "Varyansı vermek" if tr else "Giving the variance"),
        (mean * mean - variance, "Varyansı çıkarmak" if tr else "Subtracting the variance"),
        ((b * b - a * a) / 2, "Aralığa bölmemek" if tr else "Not dividing by the length"),
    ]
    return Draft(head + ask, steps, mistakes)


def _uniform_near(rng: random.Random, tr: bool) -> Draft | None:
    a, b, _, _, head = _bus(rng, tr)
    d = rng.randint(1, (b - a) // 2 - 1)
    ask = (
        f"Bekleme süresinin ortalamadan en çok {d} dakika uzakta olma olasılığı kaçtır?"
        if tr
        else f"What is the probability that the wait is within {d} minutes of its mean?"
    )
    steps = [
        ("Ortalama" if tr else "The mean", "m", f"({a} + {b}) / 2"),
        (
            "İstenen aralık [m − d, m + d]" if tr else "The range [m − d, m + d]",
            "L",
            f"(m + {d}) - (m - {d})",
        ),
        ("Toplam uzunluğa böl" if tr else "Divide by the whole length", "", f"L / ({b} - {a})"),
    ]
    value = 2 * d / (b - a)
    mistakes = [
        (value / 2, "Tek yanı saymak" if tr else "One side only"),
        (1 - value, "Tümleyeni vermek" if tr else "The complement"),
        (2 * d / b, "Alt sınırı unutmak" if tr else "Forgetting the lower bound"),
        ((2 * d + 1) / (b - a), "Uçları fazladan saymak" if tr else "Counting the ends"),
    ]
    return Draft(head + ask, steps, mistakes, probability=True)


# (the density as written, the same for the calculator, the same as code, and for the median the
# power n of x^n or, mirrored, of (b − x)^n)
_SHAPES = (
    ("x", "x", lambda x, b: x, (1, False)),
    ("x²", "x^2", lambda x, b: x * x, (2, False)),
    ("x³", "x^3", lambda x, b: x**3, (3, False)),
    ("({b} − x)", "({b} - x)", lambda x, b: b - x, (1, True)),
    ("({b} − x)²", "({b} - x)^2", lambda x, b: (b - x) ** 2, (2, True)),
    ("x({b} − x)", "x * ({b} - x)", lambda x, b: x * (b - x), None),
    ("x²({b} − x)", "x^2 * ({b} - x)", lambda x, b: x * x * (b - x), None),
    ("(x + 1)", "(x + 1)", lambda x, b: x + 1, None),
)


def _integral(f: Callable[[float], float], low: float, high: float) -> float:
    """Simpson's rule over 200 pieces: exact for the polynomials used here."""
    step = (high - low) / 200
    total = 0.0
    for i in range(200):
        a = low + i * step
        total += step / 6 * (f(a) + 4 * f(a + step / 2) + f(a + step))
    return total


def _density(ask: str) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft | None:
        b = rng.randint(1, 6)
        usable = [shape for shape in _SHAPES if ask != "median" or shape[3]]
        shown, inside, g, root = usable[rng.randrange(len(usable))]
        shown, inside = shown.format(b=b), inside.format(b=b)
        a = round(b * rng.choice((0.2, 0.25, 0.4, 0.5, 0.6)), 2)
        d = round(b * rng.choice((0.7, 0.75, 0.8, 0.9)), 2)
        c = 1 / _integral(lambda x: g(x, b), 0, b)
        mean = _integral(lambda x: x * c * g(x, b), 0, b)
        square = _integral(lambda x: x * x * c * g(x, b), 0, b)
        area = lambda low, high: _integral(lambda x: c * g(x, b), low, high)  # noqa: E731
        above = area(a, b)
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
        side = "Yanlış tarafın alanını almak" if tr else "Taking the other side"
        forgot = "C sabitini unutmak" if tr else "Forgetting C"
        uniform = "Dağılımı düzgün sanmak" if tr else "Treating it as uniform"
        probability = True
        if ask == "constant":
            question = "C sabiti kaçtır?" if tr else "What is the constant C?"
            probability = False
            mistakes = [
                (1 / c, "Tersini almayı unutmak" if tr else "Forgetting to invert"),
                (1 / b, uniform),
                (c / 2, "İntegralde katsayıyı kaçırmak" if tr else "A lost factor"),
                (c * 2, "İntegrali yarım almak" if tr else "Half the integral"),
            ]
        elif ask == "above":
            question = (
                f"P(X > {number_text(a, tr)}) kaçtır?"
                if tr
                else f"What is P(X > {number_text(a, tr)})?"
            )
            steps.append(
                (f"P(X > {number_text(a, tr)})", "", f"integral(C * {inside}, {a:g}, {b})")
            )
            mistakes = [
                (1 - above, side),
                (above / c, forgot),
                (c * g(a, b), "Yoğunluk değerini olasılık sanmak" if tr else "Taking the density"),
                ((b - a) / b, uniform),
            ]
        elif ask == "between":
            question = (
                f"P({number_text(a, tr)} < X < {number_text(d, tr)}) kaçtır?"
                if tr
                else f"What is P({number_text(a, tr)} < X < {number_text(d, tr)})?"
            )
            steps.append(
                (
                    f"P({number_text(a, tr)} < X < {number_text(d, tr)})",
                    "",
                    f"integral(C * {inside}, {a:g}, {d:g})",
                )
            )
            mistakes = [
                (area(0, d), "Alt sınırı unutmak" if tr else "Forgetting the lower bound"),
                (above, "Üst sınırı unutmak" if tr else "Forgetting the upper bound"),
                (area(a, d) / c, forgot),
                ((d - a) / b, uniform),
            ]
        elif ask == "conditional":
            question = (
                f"X > {number_text(a, tr)} olduğu biliniyorsa P(X > {number_text(d, tr)}) kaçtır?"
                if tr
                else f"Given X > {number_text(a, tr)}, what is P(X > {number_text(d, tr)})?"
            )
            steps += [
                (f"P(X > {number_text(d, tr)})", "u", f"integral(C * {inside}, {d:g}, {b})"),
                (f"P(X > {number_text(a, tr)})", "w", f"integral(C * {inside}, {a:g}, {b})"),
                ("Koşullu olasılık" if tr else "Conditional probability", "", "u / w"),
            ]
            mistakes = [
                (area(d, b), "Koşulu hesaba katmamak" if tr else "Ignoring the condition"),
                (area(a, d) / above, side),
                (area(d, b) * above, "Bölmek yerine çarpmak" if tr else "Multiplying instead"),
                ((b - d) / (b - a), uniform),
            ]
        elif ask == "median":
            power, mirrored = root
            k = power + 1
            share = 0.5 ** (1 / k)
            median = b * (1 - share) if mirrored else b * share
            question = (
                "X'in ortancası (P(X ≤ m) = 0,5 yapan m) kaçtır?"
                if tr
                else "What is the median of X, the m with P(X ≤ m) = 0.5?"
            )
            if mirrored:
                rule = f"F(m) = 1 − (1 − m/b)^{k}"
                expression = f"{b} * (1 - 0.5^(1 / {k}))"
            else:
                rule = f"F(m) = (m/b)^{k}"
                expression = f"{b} * 0.5^(1 / {k})"
            steps.append(
                (f"{rule} = 0,5 denklemini çöz" if tr else f"Solve {rule} = 0.5", "", expression)
            )
            probability = False
            mistakes = [
                (mean, "Ortalamayı ortanca sanmak" if tr else "Taking the mean"),
                (b / 2, "Aralığın ortasını almak" if tr else "The middle of the range"),
                (b - median, side),
                (b * 0.5, uniform),
                (b * 0.25, "Denklemi yanlış çözmek" if tr else "A wrong solution"),
            ]
        elif ask == "beyond_mean":
            question = "P(X > E[X]) kaçtır?" if tr else "What is P(X > E[X])?"
            steps += [mean_step, ("P(X > E[X])", "", f"integral(C * {inside}, m, {b})")]
            beyond = area(mean, b)
            mistakes = [
                (0.5, "Ortalamayı ortanca sanmak" if tr else "Taking the mean for the median"),
                (1 - beyond, side),
                ((b - mean) / b, uniform),
                (beyond / c, forgot),
            ]
        elif ask == "mean":
            question = "E[X] kaçtır?" if tr else "What is E[X]?"
            steps.append(mean_step)
            probability = False
            mistakes = [
                (square, "E[X²] vermek" if tr else "Giving E[X²]"),
                (mean / c, forgot),
                (b / 2, "Aralığın ortasını almak" if tr else "The middle of the range"),
                (
                    b - mean,
                    "Aralığın öteki ucundan ölçmek" if tr else "Measuring from the other end",
                ),
                (mean / b, "Aralığın uzunluğuna bölmek" if tr else "Dividing by the range"),
            ]
        else:
            question = "Var(X) kaçtır?" if tr else "What is Var(X)?"
            steps += [
                mean_step,
                ("E[X²]", "s", f"integral(C * x^2 * {inside}, 0, {b})"),
                ("Varyans" if tr else "The variance", "", "s - m^2"),
            ]
            variance = square - mean * mean
            probability = False
            mistakes = [
                (square, "(E[X])² çıkarmayı unutmak" if tr else "Not subtracting (E[X])²"),
                (square - mean, "Ortalamanın karesini almamak" if tr else "Not squaring the mean"),
                (math.sqrt(variance), "Standart sapmayı vermek" if tr else "Giving the deviation"),
                (mean, "Beklenen değeri vermek" if tr else "Giving the expected value"),
            ]
        return Draft(head + question, steps, mistakes, probability=probability)

    return make


def _table_of(rng: random.Random) -> tuple[list[int], list[float]]:
    values = list(range(rng.choice((0, 1)), 5))[:4]
    cuts = sorted(rng.sample(range(1, 10), 3))
    probabilities = [(b - a) / 10 for a, b in zip([0, *cuts], [*cuts, 10], strict=True)]
    return values, probabilities


def _hidden_table(rng: random.Random, tr: bool):
    """A distribution with one probability left as k, and the step that finds it."""
    values, ps = _table_of(rng)
    hidden = rng.randrange(4)
    table = ", ".join(
        f"P(X={v}) = {'k' if i == hidden else number_text(p, tr)}"
        for i, (v, p) in enumerate(zip(values, ps, strict=True))
    )
    others = " - ".join(f"{p:g}" for i, p in enumerate(ps) if i != hidden)
    head = (
        f"Kesikli X değişkeninin dağılımı: {table}. "
        if tr
        else f"The discrete variable X has {table}. "
    )
    written = [("k" if i == hidden else f"{p:g}") for i, p in enumerate(ps)]
    find = ("Olasılıkların toplamı 1" if tr else "Probabilities add to 1", "k", f"1 - {others}")
    return values, ps, written, head, find


def _discrete_medium(rng: random.Random, tr: bool) -> Draft:
    values, ps = _table_of(rng)
    table = ", ".join(f"P(X={v}) = {number_text(p, tr)}" for v, p in zip(values, ps, strict=True))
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
    return Draft(prompt, steps, mistakes)


def _discrete_hard(rng: random.Random, tr: bool) -> Draft:
    values, ps, written, head, find = _hidden_table(rng, tr)
    mean = sum(v * p for v, p in zip(values, ps, strict=True))
    square = sum(v * v * p for v, p in zip(values, ps, strict=True))
    steps = [
        find,
        ("E[X]", "m", " + ".join(f"{v} * {written[i]}" for i, v in enumerate(values))),
        ("E[X²]", "s", " + ".join(f"{v}^2 * {written[i]}" for i, v in enumerate(values))),
        ("Varyans" if tr else "The variance", "", "s - m^2"),
    ]
    variance = square - mean * mean
    mistakes = [
        (square, "(E[X])² çıkarmayı unutmak" if tr else "Not subtracting (E[X])²"),
        (square - mean, "Ortalamanın karesini almamak" if tr else "Not squaring the mean"),
        (math.sqrt(variance), "Standart sapmayı vermek" if tr else "Giving the deviation"),
        (mean, "Beklenen değeri vermek" if tr else "Giving the expected value"),
    ]
    return Draft(head + ("Var(X) kaçtır?" if tr else "What is Var(X)?"), steps, mistakes)


def _discrete_given(rng: random.Random, tr: bool) -> Draft | None:
    values, ps, written, head, find = _hidden_table(rng, tr)
    m = values[rng.choice((1, 2))]
    kept = [(v, p, written[i]) for i, (v, p) in enumerate(zip(values, ps, strict=True)) if v >= m]
    mass = sum(p for _, p, _ in kept)
    value = sum(v * p for v, p, _ in kept) / mass
    ask = f"E[X | X ≥ {m}] kaçtır?" if tr else f"What is E[X | X ≥ {m}]?"
    steps = [
        find,
        (f"P(X ≥ {m})", "q", " + ".join(w for _, _, w in kept)),
        (
            "Koşullu beklenen değer" if tr else "Conditional expectation",
            "",
            "(" + " + ".join(f"{v} * {w}" for v, _, w in kept) + ") / q",
        ),
    ]
    mistakes = [
        (value * mass, "Koşulun olasılığına bölmemek" if tr else "No division"),
        (
            sum(v * p for v, p in zip(values, ps, strict=True)),
            "Koşulu hesaba katmamak" if tr else "Ignoring the condition",
        ),
        (
            sum(v for v, _, _ in kept) / len(kept),
            "Değerlerin düz ortalamasını almak" if tr else "Plain average",
        ),
        (float(m), "Sınır değerini vermek" if tr else "Giving the bound"),
        (value + 0.5, "Toplamı yanlış almak" if tr else "A wrong sum"),
    ]
    return Draft(head + ask, steps, mistakes)


def _discrete_scaled(rng: random.Random, tr: bool) -> Draft:
    values, ps, written, head, find = _hidden_table(rng, tr)
    a, b = rng.randint(2, 4), rng.randint(1, 9)
    mean = sum(v * p for v, p in zip(values, ps, strict=True))
    variance = sum(v * v * p for v, p in zip(values, ps, strict=True)) - mean * mean
    ask = f"Y = {a}X + {b} için Var(Y) kaçtır?" if tr else f"For Y = {a}X + {b}, what is Var(Y)?"
    steps = [
        find,
        ("E[X]", "m", " + ".join(f"{v} * {written[i]}" for i, v in enumerate(values))),
        ("E[X²]", "s", " + ".join(f"{v}^2 * {written[i]}" for i, v in enumerate(values))),
        ("Var(aX + b) = a²·Var(X)", "", f"{a}^2 * (s - m^2)"),
    ]
    mistakes = [
        (a * variance, "Katsayının karesini almamak" if tr else "Not squaring the factor"),
        (a * a * variance + b, "Sabiti varyansa eklemek" if tr else "Adding the constant"),
        (variance, "Var(X)'i vermek" if tr else "Giving Var(X)"),
        (a * mean + b, "E[Y] hesaplamak" if tr else "Computing E[Y]"),
    ]
    return Draft(head + ask, steps, mistakes)


def _pair(rng: random.Random, tr: bool, *, independent: bool = True):
    ex, ey = rng.sample(range(2, 12), 2)
    vx, vy = rng.sample((1, 4, 9, 16, 25), 2)
    a, b = rng.randint(2, 4), rng.randint(2, 4)
    sign = rng.choice((1, -1))
    c = rng.randint(1, 9)
    mark = "+" if sign > 0 else "−"
    word = ("bağımsız" if tr else "independent") if independent else None
    if tr:
        head = (
            f"X ve Y {word + ' ' if word else ''}rastgele değişkenler: E[X] = {ex}, Var(X) = {vx}, "
            f"E[Y] = {ey}, Var(Y) = {vy}. "
        )
    else:
        head = (
            f"X and Y are {word or 'random variables'} with E[X] = {ex}, Var(X) = {vx}, "
            f"E[Y] = {ey}, Var(Y) = {vy}. "
        )
    z = f"Z = {a}X {mark} {b}Y + {c}"
    plus = "+" if sign > 0 else "-"
    return ex, ey, vx, vy, a, b, c, sign, plus, head, z


def _linear(spread: bool) -> Callable:
    def make(rng: random.Random, tr: bool) -> Draft:
        ex, ey, vx, vy, a, b, c, sign, plus, head, z = _pair(rng, tr)
        head += f"{z} olarak tanımlanıyor. " if tr else f"Let {z}. "
        if not spread:
            say = "Beklenen değer doğrusaldır" if tr else "Expectation is linear"
            steps = [(say, "", f"{a} * {ex} {plus} {b} * {ey} + {c}")]
            mistakes = [
                (a * ex + sign * b * ey, "Sabiti unutmak" if tr else "Forgetting the constant"),
                (a * ex - sign * b * ey + c, "İşareti karıştırmak" if tr else "Wrong sign"),
                (ex + sign * ey + c, "Katsayıları unutmak" if tr else "Forgetting the factors"),
                (a * a * ex + b * b * ey + c, "Katsayıların karesini almak" if tr else "Squaring"),
            ]
            return Draft(head + ("E[Z] kaçtır?" if tr else "What is E[Z]?"), steps, mistakes)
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
        if sign < 0:
            wrong = (
                math.sqrt(abs(a * a * vx - b * b * vy)),
                "Varyansları çıkarmak" if tr else "Subtracting variances",
            )
        else:
            wrong = (
                math.sqrt(total + c),
                "Sabiti varyansa eklemek" if tr else "Adding the constant",
            )
        mistakes = [
            (
                a * math.sqrt(vx) + b * math.sqrt(vy),
                "Standart sapmaları toplamak" if tr else "Adding deviations",
            ),
            wrong,
            (math.sqrt(a * vx + b * vy), "Katsayıların karesini almamak" if tr else "Not squaring"),
            (total, "Varyansı vermek" if tr else "Giving the variance"),
        ]
        question = (
            "Z'nin standart sapması kaçtır?" if tr else "What is the standard deviation of Z?"
        )
        return Draft(head + question, steps, mistakes)

    return make


def _covariance(rng: random.Random, tr: bool) -> Draft | None:
    _, _, vx, vy, a, b, c, sign, plus, head, z = _pair(rng, tr, independent=False)
    limit = int(math.sqrt(vx * vy))
    cov = rng.choice([v for v in range(-limit, limit + 1) if v]) if limit else 0
    if not cov:
        return None
    total = a * a * vx + b * b * vy + 2 * a * b * sign * cov
    if total <= 0:
        return None
    head += (
        f"Cov(X, Y) = {number_text(cov, tr).replace('-', '−')}. {z} için Var(Z) kaçtır?"
        if tr
        else f"Cov(X, Y) = {number_text(cov, tr).replace('-', '−')}. For {z}, what is Var(Z)?"
    )
    steps = [
        ("a²·Var(X)", "u", f"{a}^2 * {vx}"),
        ("b²·Var(Y)", "v", f"{b}^2 * {vy}"),
        (
            "2ab·Cov(X, Y), b'nin işaretiyle" if tr else "2ab·Cov(X, Y), with the sign of b",
            "w",
            f"{plus if sign < 0 else ''}2 * {a} * {b} * ({cov})",
        ),
        ("Topla" if tr else "Add them", "", "u + v + w"),
    ]
    independent = a * a * vx + b * b * vy
    mistakes = [
        (independent, "Kovaryansı unutmak" if tr else "Forgetting the covariance"),
        (
            independent - 2 * a * b * sign * cov,
            "Kovaryansın işaretini ters almak" if tr else "Wrong sign",
        ),
        (independent + a * b * sign * cov, "2 çarpanını unutmak" if tr else "Forgetting the 2"),
        (total + c, "Sabiti varyansa eklemek" if tr else "Adding the constant"),
    ]
    return Draft(head, steps, mistakes)


def _unknown_variance(rng: random.Random, tr: bool) -> Draft:
    _, _, vx, vy, a, b, _, _, _, _, z = _pair(rng, tr)
    total = a * a * vx + b * b * vy
    head = (
        f"X ve Y bağımsız rastgele değişkenler. Var(X) = {vx}, {z} ve Var(Z) = {total}. Var(Y) "
        "kaçtır?"
        if tr
        else f"X and Y are independent. Var(X) = {vx}, {z} and Var(Z) = {total}. What is Var(Y)?"
    )
    steps = [
        ("X'in payı: a²·Var(X)" if tr else "What X gives: a²·Var(X)", "u", f"{a}^2 * {vx}"),
        (
            "Var(Z) = a²·Var(X) + b²·Var(Y) denkleminden"
            if tr
            else "From Var(Z) = a²·Var(X) + b²·Var(Y)",
            "",
            f"({total} - u) / {b}^2",
        ),
    ]
    mistakes = [
        ((total - a * vx) / b, "Katsayıların karesini almamak" if tr else "Not squaring"),
        ((total + a * a * vx) / (b * b), "X'in payını eklemek" if tr else "Adding X's part"),
        (total - a * a * vx, "b²'ye bölmemek" if tr else "Not dividing by b²"),
        ((total - a * a * vx) / b, "b'ye bölmek" if tr else "Dividing by b"),
        (math.sqrt(vy), "Standart sapmayı vermek" if tr else "Giving the deviation"),
    ]
    return Draft(head, steps, mistakes)


def _second_moment(rng: random.Random, tr: bool) -> Draft:
    ex, ey, vx, vy, a, b, c, sign, plus, head, z = _pair(rng, tr)
    head += f"{z} için E[Z²] kaçtır?" if tr else f"For {z}, what is E[Z²]?"
    mean = a * ex + sign * b * ey + c
    variance = a * a * vx + b * b * vy
    steps = [
        ("E[Z]", "m", f"{a} * {ex} {plus} {b} * {ey} + {c}"),
        ("Var(Z)", "V", f"{a}^2 * {vx} + {b}^2 * {vy}"),
        ("E[Z²] = Var(Z) + (E[Z])²", "", "V + m^2"),
    ]
    mistakes = [
        (mean * mean, "Varyansı eklemeyi unutmak" if tr else "Forgetting the variance"),
        (variance, "Varyansı vermek" if tr else "Giving the variance"),
        (variance + mean, "Ortalamanın karesini almamak" if tr else "Not squaring the mean"),
        (abs(mean * mean - variance), "Varyansı çıkarmak" if tr else "Subtracting the variance"),
    ]
    return Draft(head, steps, mistakes)


# --- more single-result questions, so that a medium exam on one method has some variety ------


def _bayes_joint(rng: random.Random, tr: bool) -> Draft:
    names, shares, rates, words, listed, head = _causes(rng, tr)
    one = rng.randrange(len(names))
    thing = (
        "parçanın hem {n} makinesinden gelmiş hem de hatalı",
        "e-postanın hem {n} sunucusundan gelmiş hem de istenmeyen",
        "gönderinin hem {n} firmasıyla yollanmış hem de geç kalmış",
    )
    thing_en = (
        "part comes from machine {n} and is defective",
        "message came through server {n} and is junk",
        "parcel went with courier {n} and arrives late",
    )
    which = next(i for i, s in enumerate(_CAUSES) if words[0] in (s[0], s[5]))
    ask = (
        f"Rastgele seçilen bir {thing[which].format(n=names[one])} olma olasılığı kaçtır?"
        if tr
        else f"What is the probability that a {thing_en[which].format(n=names[one])}?"
    )
    steps = [
        (
            "Pay × koşullu olasılık" if tr else "Share × conditional probability",
            "",
            f"{shares[one]:g} * {rates[one]:g}",
        )
    ]
    total = sum(s * r for s, r in zip(shares, rates, strict=True))
    mistakes = [
        (rates[one], "Payla çarpmayı unutmak" if tr else "Forgetting the share"),
        (
            shares[one] * rates[one] / total,
            "Sonsal olasılığı hesaplamak" if tr else "Computing the posterior",
        ),
        (total, "Toplam olasılığı vermek" if tr else "Giving the total probability"),
        (shares[one], "Yalnız payı vermek" if tr else "The share alone"),
        (min(shares[one] + rates[one], 1.0), "Çarpmak yerine toplamak" if tr else "Adding"),
    ]
    return Draft(f"{head} {words[2]}: {listed(rates)}. {ask}", steps, mistakes, probability=True)


def _bayes_sound(rng: random.Random, tr: bool) -> Draft:
    names, shares, rates, words, listed, head = _causes(rng, tr)
    which = next(i for i, s in enumerate(_CAUSES) if words[0] in (s[0], s[5]))
    ask = (
        (
            "Rastgele seçilen bir parçanın kusursuz olma olasılığı kaçtır?",
            "Rastgele seçilen bir e-postanın istenmeyen olmama olasılığı kaçtır?",
            "Rastgele seçilen bir gönderinin zamanında teslim edilme olasılığı kaçtır?",
        )
        if tr
        else (
            "What is the probability that a part picked at random is sound?",
            "What is the probability that a message picked at random is not junk?",
            "What is the probability that a parcel picked at random arrives on time?",
        )
    )[which]
    joint = [s * r for s, r in zip(shares, rates, strict=True)]
    steps = _joint_steps(names, shares, rates, tr)
    steps.append(("Tümleyenini al" if tr else "Take the complement", "", "1 - T"))
    mistakes = [
        (sum(joint), "Tümleyeni almayı unutmak" if tr else "Forgetting the complement"),
        (
            1 - sum(rates) / len(rates),
            "Oranların düz ortalamasını almak" if tr else "Plain average",
        ),
        (1 - sum(rates), "Oranları toplamak" if tr else "Adding the rates"),
        (1 - max(joint), "Tek kaynağı hesaba katmak" if tr else "One source only"),
        (1 - min(rates) / 2, "Payları yanlış kullanmak" if tr else "Wrong shares"),
    ]
    return Draft(f"{head} {words[2]}: {listed(rates)}. {ask}", steps, mistakes, probability=True)


def _binomial_moments(rng: random.Random, tr: bool) -> Draft:
    n, p, q, setup, _, _, _ = _trials(rng, tr)
    counted = _counted(setup, tr)[0]
    ask = (
        f"X, {counted} olsun. X'in standart sapması kaçtır?"
        if tr
        else f"Let X be {counted}. What is the standard deviation of X?"
    )
    steps = [
        ("Var(X) = n·p·(1 − p)", "v", f"{n} * {p:g} * {q:g}"),
        ("Standart sapma" if tr else "Standard deviation", "", "sqrt(v)"),
    ]
    mistakes = [
        (n * p * q, "Varyansı vermek" if tr else "Giving the variance"),
        (n * p, "Beklenen değeri vermek" if tr else "Giving the mean"),
        (math.sqrt(n * p), "(1 − p) çarpanını unutmak" if tr else "Forgetting (1 − p)"),
        (math.sqrt(n * p * p), "p·p kullanmak" if tr else "Using p·p"),
        (math.sqrt(n * q), "p çarpanını unutmak" if tr else "Forgetting p"),
    ]
    return Draft(f"{setup} {ask}", steps, mistakes)


def _poisson_some(few: bool) -> Callable:
    """At least one, or at most one."""

    def make(rng: random.Random, tr: bool) -> Draft | None:
        if not (drawn_up := _arrivals(rng, tr)):
            return None
        rate, minutes, mean, setup, thing = drawn_up
        if tr:
            how = "en çok 1" if few else "en az 1"
            ask = f"{setup} (Poisson süreci). {minutes} dakikada {how} {thing} olasılığı kaçtır?"
        else:
            how = "at most 1" if few else "at least 1"
            ask = (
                f"{setup} (a Poisson process). What is the probability of {how} of the {thing} "
                f"in {minutes} minutes?"
            )
        steps = [_scaled(rate, minutes, tr)]
        zero, one = _pmf(0, mean), _pmf(1, mean)
        if few:
            steps.append(("P(X = 0) + P(X = 1)", "", "exp(-mu) + mu * exp(-mu)"))
            mistakes = [
                (zero, "P(X = 1)'i unutmak" if tr else "Leaving out P(X = 1)"),
                (one, "P(X = 0)'ı unutmak" if tr else "Leaving out P(X = 0)"),
                (1 - zero - one, "Tümleyeni vermek" if tr else "The complement"),
                (
                    _pmf(0, rate) + _pmf(1, rate),
                    "Ortalamayı ölçeklememek" if tr else "Unscaled mean",
                ),
                (1 - zero, "“En az bir”i hesaplamak" if tr else "At least one instead"),
            ]
        else:
            steps.append(
                ("Tümleyen: 1 − P(X = 0)" if tr else "Complement: 1 − P(X = 0)", "", "1 - exp(-mu)")
            )
            mistakes = [
                (zero, "Tümleyeni almayı unutmak" if tr else "Forgetting the complement"),
                (one, "Tam bir olayı hesaplamak" if tr else "Exactly one instead"),
                (1 - zero - one, "“En az 2” hesaplamak" if tr else "At least two instead"),
                (1 - _pmf(0, rate), "Ortalamayı ölçeklememek" if tr else "Unscaled mean"),
                (zero + one, "“En çok 1” hesaplamak" if tr else "At most one instead"),
            ]
        return Draft(ask, steps, mistakes, probability=True)

    return make


def _exponential_span(between: bool) -> Callable:
    """P(X < t), or P(a < X < b)."""

    def make(rng: random.Random, tr: bool) -> Draft:
        mean = rng.choice((4, 5, 8, 10, 12, 20))
        a = rng.randint(2, 8)
        b = a + rng.randint(3, 12)
        item = rng.choice(
            (
                ("Bir pilin", "A battery's"),
                ("Bir sensörün", "A sensor's"),
                ("Bir pompanın", "A pump's"),
            )
        )[0 if tr else 1]
        head = (
            f"{item} ömrü ortalaması {mean} ay olan üstel dağılıma uyuyor. "
            if tr
            else f"{item} lifetime is exponential with a mean of {mean} months. "
        )
        low, high = math.exp(-a / mean), math.exp(-b / mean)
        if between:
            ask = (
                f"Ömrün {a} ile {b} ay arasında olma olasılığı kaçtır?"
                if tr
                else f"What is the probability that it lasts between {a} and {b} months?"
            )
            steps = [
                (f"P(X > {a})", "p", f"exp(-{a} / {mean})"),
                (f"P(X > {b})", "q", f"exp(-{b} / {mean})"),
                ("Farkı al" if tr else "Subtract", "", "p - q"),
            ]
            mistakes = [
                (low, "Üst sınırı unutmak" if tr else "Forgetting the upper bound"),
                (1 - high, "Alt sınırı unutmak" if tr else "Forgetting the lower bound"),
                (
                    math.exp(-(b - a) / mean),
                    "Farkın süresini kullanmak" if tr else "Using the difference",
                ),
                (1 - (low - high), "Tümleyeni vermek" if tr else "The complement"),
            ]
        else:
            ask = (
                f"{b} aydan önce bozulma olasılığı kaçtır?"
                if tr
                else f"What is the probability that it fails before month {b}?"
            )
            steps = [
                (
                    "P(X < t) = 1 − e^(−t/ortalama)" if tr else "P(X < t) = 1 − e^(−t/mean)",
                    "",
                    f"1 - exp(-{b} / {mean})",
                )
            ]
            mistakes = [
                (high, "Tümleyeni almayı unutmak" if tr else "Forgetting the complement"),
                (high / mean, "Yoğunluk değerini vermek" if tr else "Taking the density"),
                (
                    1 - math.exp(-mean / b),
                    "Üssü ters kurmak" if tr else "Turning the exponent over",
                ),
                (b / (b + mean), "Üstel yerine oran kurmak" if tr else "Using a ratio"),
                (
                    min(b / (2 * mean), 1.0),
                    "Düzgün dağılım sanmak" if tr else "Treating it as uniform",
                ),
            ]
        return Draft(head + ask, steps, mistakes, probability=True)

    return make


def _uniform_beyond(rng: random.Random, tr: bool) -> Draft:
    a, b, c, _, head = _bus(rng, tr)
    ask = (
        f"{c} dakikadan uzun bekleme olasılığı kaçtır?"
        if tr
        else f"What is the probability of waiting more than {c} minutes?"
    )
    steps = [
        (
            "Kalan parçanın oranı" if tr else "The share that is left",
            "",
            f"({b} - {c}) / ({b} - {a})",
        )
    ]
    mistakes = [
        ((c - a) / (b - a), "Tümleyeni hesaplamak" if tr else "Computing the complement"),
        ((b - c) / b, "Aralığın alt ucunu unutmak" if tr else "Forgetting the lower end"),
        (c / b, "Oranı ters kurmak" if tr else "A wrong ratio"),
        (1 / (b - a), "Yoğunluk değerini vermek" if tr else "Taking the density"),
        (min((b - c + 1) / (b - a), 1.0), "Uçları fazladan saymak" if tr else "Counting the ends"),
    ]
    return Draft(head + ask, steps, mistakes, probability=True)


def _uniform_moment(rng: random.Random, tr: bool) -> Draft:
    a, b, _, _, head = _bus(rng, tr)
    ask = (
        "Bekleme süresine X dersek Var(X) kaçtır?"
        if tr
        else "Calling the waiting time X, what is Var(X)?"
    )
    steps = [
        (
            "Düzgün dağılımın varyansı: (b − a)² / 12"
            if tr
            else "Variance of the uniform: (b − a)² / 12",
            "",
            f"({b} - {a})^2 / 12",
        )
    ]
    width = b - a
    mistakes = [
        (width / 12, "Uzunluğun karesini almamak" if tr else "Not squaring"),
        (width / math.sqrt(12), "Standart sapmayı vermek" if tr else "Giving the deviation"),
        ((a + b) ** 2 / 12, "Fark yerine toplamı kullanmak" if tr else "Adding the ends"),
        ((a + b) / 2, "Ortalamayı vermek" if tr else "Giving the mean"),
        (width**2 / 2, "12 yerine 2'ye bölmek" if tr else "Dividing by 2"),
    ]
    return Draft(head + ask, steps, mistakes)


def _discrete_tail(rng: random.Random, tr: bool) -> Draft:
    values, ps = _table_of(rng)
    table = ", ".join(f"P(X={v}) = {number_text(p, tr)}" for v, p in zip(values, ps, strict=True))
    m = values[rng.choice((1, 2))]
    ask = f"P(X ≥ {m}) kaçtır?" if tr else f"What is P(X ≥ {m})?"
    head = (
        f"Kesikli X değişkeninin dağılımı: {table}. "
        if tr
        else f"The discrete variable X has {table}. "
    )
    total = sum(p for v, p in zip(values, ps, strict=True) if v >= m)
    at = ps[values.index(m)]
    steps = [
        (
            "İstenen olasılıkları topla" if tr else "Add the probabilities asked for",
            "",
            " + ".join(f"{p:g}" for v, p in zip(values, ps, strict=True) if v >= m),
        )
    ]
    mistakes = [
        (total - at, f"{m} değerini dışarıda bırakmak" if tr else f"Leaving out {m}"),
        (1 - total, "Tümleyeni vermek" if tr else "The complement"),
        (at, "Yalnız tek değeri almak" if tr else "One value only"),
        (1 - total + at, "“En çok” hesaplamak" if tr else "At most instead"),
        (ps[-1], "Yalnız son değeri almak" if tr else "The last value only"),
    ]
    return Draft(head + ask, steps, mistakes, probability=True)


def _discrete_square(rng: random.Random, tr: bool) -> Draft:
    values, ps = _table_of(rng)
    table = ", ".join(f"P(X={v}) = {number_text(p, tr)}" for v, p in zip(values, ps, strict=True))
    head = (
        f"Kesikli X değişkeninin dağılımı: {table}. "
        if tr
        else f"The discrete variable X has {table}. "
    )
    ask = "E[X²] kaçtır?" if tr else "What is E[X²]?"
    mean = sum(v * p for v, p in zip(values, ps, strict=True))
    steps = [
        (
            "Her değerin karesini olasılığıyla çarpıp topla" if tr else "Sum value² × probability",
            "",
            " + ".join(f"{v}^2 * {p:g}" for v, p in zip(values, ps, strict=True)),
        )
    ]
    mistakes = [
        (mean, "E[X] hesaplamak" if tr else "Computing E[X]"),
        (mean * mean, "Ortalamanın karesini almak" if tr else "Squaring the mean"),
        (
            sum(v * v for v in values) / 4,
            "Karelerin düz ortalamasını almak" if tr else "Plain average",
        ),
        (
            sum(v * p * p for v, p in zip(values, ps, strict=True)),
            "Olasılığın karesini almak" if tr else "Squaring the probability",
        ),
    ]
    return Draft(head + ask, steps, mistakes)


def _linear_variance(rng: random.Random, tr: bool) -> Draft:
    _, _, vx, vy, a, b, c, _, _, head, z = _pair(rng, tr)
    head += f"{z} için Var(Z) kaçtır?" if tr else f"For {z}, what is Var(Z)?"
    steps = [("a²·Var(X) + b²·Var(Y)", "", f"{a}^2 * {vx} + {b}^2 * {vy}")]
    total = a * a * vx + b * b * vy
    mistakes = [
        (a * vx + b * vy, "Katsayıların karesini almamak" if tr else "Not squaring"),
        (total + c, "Sabiti varyansa eklemek" if tr else "Adding the constant"),
        (abs(a * a * vx - b * b * vy), "Varyansları çıkarmak" if tr else "Subtracting variances"),
        (vx + vy, "Katsayıları unutmak" if tr else "Forgetting the factors"),
        (math.sqrt(total), "Standart sapmayı vermek" if tr else "Giving the deviation"),
    ]
    return Draft(head, steps, mistakes)


def _linear_square(rng: random.Random, tr: bool) -> Draft:
    mean, variance = rng.randint(2, 11), rng.choice((1, 4, 9, 16, 25))
    a, b = rng.randint(2, 5), rng.randint(1, 9)
    prompt = (
        f"E[X] = {mean} ve Var(X) = {variance}. Y = {a}X + {b} için E[Y²] kaçtır?"
        if tr
        else f"E[X] = {mean} and Var(X) = {variance}. For Y = {a}X + {b}, what is E[Y²]?"
    )
    steps = [
        ("E[Y]", "m", f"{a} * {mean} + {b}"),
        ("Var(Y) = a²·Var(X)", "v", f"{a}^2 * {variance}"),
        ("E[Y²] = Var(Y) + (E[Y])²", "", "v + m^2"),
    ]
    m, v = a * mean + b, a * a * variance
    mistakes = [
        (m * m, "Varyansı eklemeyi unutmak" if tr else "Forgetting the variance"),
        (v, "Varyansı vermek" if tr else "Giving the variance"),
        (v + m, "Ortalamanın karesini almamak" if tr else "Not squaring the mean"),
        (a * variance + m * m, "a'nın karesini almamak" if tr else "Not squaring a"),
    ]
    return Draft(prompt, steps, mistakes)


# (key, what a topic must say, the single-result kinds, the harder kinds, the one shown under a
# lesson)
PROBABILITY = (
    (
        "bayes",
        r"\bbayes|toplam olasilik|total probability",
        {"total": _bayes(False), "joint": _bayes_joint, "sound": _bayes_sound},
        {
            "posterior": _bayes(True),
            "good": _bayes_other("good"),
            "twice": _bayes_other("twice"),
            "rate": _bayes_other("rate"),
        },
        ("hard", "posterior"),
    ),
    (
        "binomial",
        r"\bbinom(?!ial coefficient| katsay)",
        {"exactly": _binomial(False), "between": _binomial_between, "spread": _binomial_moments},
        {
            "at_least": _binomial(True),
            "given": _binomial_given,
            "size": _binomial_size,
        },
        ("medium", "exactly"),
    ),
    (
        "poisson",
        r"\bpoisson",
        {"exactly": _poisson(False), "some": _poisson_some(False), "few": _poisson_some(True)},
        {
            "at_least": _poisson(True),
            "rate": _poisson_rate,
            "windows": _poisson_windows,
            "given": _poisson_given,
        },
        ("medium", "exactly"),
    ),
    (
        "exponential",
        r"ustel (rastgele degisken|dagilim)|exponential (random variable|distribution)|"
        r"belleksiz|memoryless",
        {
            "lasts": _exponential_medium,
            "before": _exponential_span(False),
            "span": _exponential_span(True),
        },
        {
            "system": _exponential_hard,
            "known": _exponential_known,
            "time": _exponential_time,
            "range": _exponential_range,
        },
        ("medium", "lasts"),
    ),
    (
        "uniform",
        r"duzgun (rastgele degisken|dagilim)|uniform (random variable|distribution)",
        {"between": _uniform(False), "beyond": _uniform_beyond, "moment": _uniform_moment},
        {
            "conditional": _uniform(True),
            "time": _uniform_time,
            "square": _uniform_variance,
            "near": _uniform_near,
        },
        ("medium", "between"),
    ),
    (
        "density",
        r"yogunluk fonksiyonu|probability density",
        {
            "above": _density("above"),
            "constant": _density("constant"),
            "between": _density("between"),
            "mean": _density("mean"),
        },
        {
            "beyond_mean": _density("beyond_mean"),
            "variance": _density("variance"),
            "median": _density("median"),
            "conditional": _density("conditional"),
        },
        ("medium", "above"),
    ),
    (
        # A part about the expected value that writes the integral without naming the density:
        # only its mean and variance are asked.
        "moments",
        r"∫\s*x\s*[·*.]?\s*f\s*\(\s*x",
        {"mean": _density("mean")},
        {"variance": _density("variance")},
        ("medium", "mean"),
    ),
    (
        "discrete",
        r"kutle fonksiyonu|probability mass|kesikli rastgele degisken|discrete random variable|"
        r"[∑σ]\s*x[ᵢi]?\s*[·*.]?\s*(p\s*\(|p[ᵢi_]|f\s*\()",
        {"mean": _discrete_medium, "tail": _discrete_tail, "square": _discrete_square},
        {"variance": _discrete_hard, "given": _discrete_given, "scaled": _discrete_scaled},
        ("hard", "variance"),
    ),
    (
        "linear",
        r"(bagimsiz|independent)[\s\S]{0,200}(varyans|variance)|"
        r"(varyans|variance)[\s\S]{0,200}(bagimsiz|independent)",
        {"mean": _linear(False), "variance": _linear_variance, "second": _linear_square},
        {
            "deviation": _linear(True),
            "covariance": _covariance,
            "unknown": _unknown_variance,
            "moment": _second_moment,
        },
        ("hard", "deviation"),
    ),
)
