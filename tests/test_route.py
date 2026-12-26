from sinavkampi.outline import Segment, Topic
from sinavkampi.route import route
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
