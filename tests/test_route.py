from sinavkampi.outline import Segment, Topic
from sinavkampi.route import asked_about, asks_example, example_text, route, wants_example
from sinavkampi.types import Chunk, Hit


def topic(number, title, page, kind="concept"):
    return Topic(number, title, kind, (Segment(page, 0, 100),))


TOPICS = [
    topic(0, "Geometrik Dağılım", 3),
    topic(1, "Örnek 1", 6, "example"),
    topic(2, "Örnek 4", 11, "example"),
    topic(3, "Geometrik ve Binom Dağılımı İlişkisi", 20),
]
HIT = [Hit(Chunk(0, 20, 0, 50, "metin"), 1.0)]


def test_an_example_named_by_its_number():
    for question in ("örnek 4 ü anlamadım açıkla", "4. örnek nasıl çözülür", "Örnek4 nedir"):
        assert route(question, TOPICS, 0, HIT).topics == (2,), question


def test_more_detail_stays_with_the_last_topic():
    for question in ("daha ayrıntılı açıkla", "anlamadım", "bir örnek daha ver", "peki neden?"):
        found = route(question, TOPICS, 2, HIT)
        assert (found.topics, found.follow_up) == ((2,), True), question


def test_a_request_for_another_example_is_recognised():
    for question in (
        "bir örnek daha ver",
        "Başka bir örnek çöz",
        "örnek verir misin?",
        "give me an example",
        "one more example",
    ):
        assert wants_example(question), question
    for question in (
        "örnek 4 ü anlamadım",
        "örnek uzay nedir",
        "bunu örnekle açıkla",
        "notta örnek verilmiş mi",
        "4. örnek nasıl çözülür",
    ):
        assert not wants_example(question), question


def test_an_example_inside_a_section_is_found_with_its_own_words():
    text = (
        "Düzgün dağılım\nÖrnek 4 (tramvay). Tramvay 12 dakikada bir gelir.\n"
        "Bekleme (12 − 9) / 12 = 0,25 olur.\nÖrnek 5 (masa). Başka bir soru.\n"
    )
    topics = [Topic(0, "Düzgün dağılım", "concept", (Segment(1, 0, len(text)),))]
    for question in ("örnek 4 ü anlamadım", "4. örneği anlat", "örnek4", "example 4"):
        assert asks_example(question), question
        found = example_text(question, topics, {1: text})
        assert found.startswith("Örnek 4") and "0,25" in found and "Örnek 5" not in found
    assert example_text("örnek 9 nedir", topics, {1: text}) == ""
    assert asks_example("bu örneği anlamadım") and not asks_example("bir örnek daha ver")


def test_this_example_takes_its_number_from_the_conversation():
    text = "Başlık\nÖrnek 3 (ilk). Birinci.\nÖrnek 4 (tramvay). İkinci.\n"
    topics = [Topic(0, "Düzgün dağılım", "concept", (Segment(1, 0, len(text)),))]

    def asked(question, follow_up, *earlier):
        return asked_about(question, follow_up, earlier, topics, topics, {1: text})[:7]

    assert asked("bu örneği anlamadım", True, "örnek 4 nedir") == "Örnek 4"
    assert asked("tekrar anlat", True, "örnek 4 nedir", "daha ayrıntılı") == "Örnek 4"
    assert asked("bu örneği anlamadım", False) == "Örnek 3"  # the first of the topic
    assert asked("tekrar anlat", True, "düzgün dağılım nedir") == ""
    assert asked("bir örnek daha ver", True, "örnek 4 nedir") == ""
    assert asked("örnek 9 nedir", False) == ""


def test_a_title_in_the_question_wins():
    found = route("geometrik dağılım nedir", TOPICS, 2, HIT)
    assert (found.topics, found.follow_up, found.named) == ((0,), False, True)
    assert route("binom ile geometrik dağılımın ilişkisi", TOPICS, 0, HIT).topics == (3,)


def test_anything_else_goes_to_the_search():
    found = route("yazı tura için hangi dağılım kullanılır", TOPICS, None, HIT)
    assert (found.topics, found.named) == ((3,), False)


def test_without_a_history_a_follow_up_is_searched_for():
    assert route("daha ayrıntılı açıkla", TOPICS, None, []).topics == ()


def test_part_of_the_open_topics_title_keeps_the_question_there():
    topics = [
        topic(0, "Olasılık aksiyomları", 3),
        topic(1, "Toplam olasılık ve Bayes teoremi", 7),
    ]
    hits = [Hit(Chunk(0, 3, 0, 50, "metin"), 1.0), Hit(Chunk(1, 7, 0, 50, "metin"), 0.9)]
    found = route("toplam olasılık kuralı ne işe yarar", topics, 1, hits)
    assert (found.topics, found.named) == ((1,), True)
    # A question about something else still searches, with the open topic first among equals.
    assert route("arıza kaç kez olur", topics, 1, hits).topics == (1, 0)


def test_an_example_written_inside_a_section_is_found_by_its_number():
    pages = {
        2: "Örnek 1'deki süre için devam.\r\nÖrnek 4'ü aşağıda göreceğiz.\r\n",
        3: "Düzgün dağılım\r\nÖrnek 4 (tramvay bekleme). Tramvay 12 dakikada bir gelir.\r\n",
        4: "Normal dağılım\r\nÖrnek 6 (reçel). Ortalama 370.\r\n",
    }
    topics = [
        Topic(n, title, "concept", (Segment(page, 0, len(pages[page])),))
        for n, (title, page) in enumerate(
            [("Beklenen değer", 2), ("Düzgün dağılım", 3), ("Normal dağılım", 4)]
        )
    ]
    for question in ("örnek 4 ü anlamadım açıkla", "4. örneği değil, 4. örnek nasıl"):
        assert route(question, topics, 2, HIT, pages).topics == (1,), question
    assert route("örnek 6 anlamadım", topics, 0, HIT, pages).topics == (2,)
    assert not route("örnek 9 anlamadım", topics, None, [], pages).topics
