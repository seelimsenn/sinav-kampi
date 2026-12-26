from sinavkampi.outline import outline, text_of
from sinavkampi.types import Page

BODY = (
    "Bu dağılım belli bir olay gerçekleşene kadar geçen süreyi anlatmak için kullanılan "
    "sürekli bir dağılımdır."
)


def page(number, *paragraphs):
    return Page(number, "\n\n".join(paragraphs), "text")


def test_slides_with_the_same_title_are_one_topic():
    pages = [
        page(1, "Ders adı"),
        page(2, "İçerik", "Üstel dağılım ve Poisson ilişkisi"),
        page(3, "Üstel Dağılım", BODY),
        page(4, "Örnek 1", "Ortalaması 4 ay olan bir vananın 5 ayı aşma olasılığı nedir?"),
        page(
            5,
            "Örnek 1",
            "Ortalaması 4 ay olan bir vananın 5 ayı aşma olasılığı nedir?",
            "P(T > 8) = e^(−5/4) = 0,2865",
        ),
    ]
    topics = outline(pages, slides=True)
    assert [(t.title, t.kind, t.pages) for t in topics] == [
        ("Üstel Dağılım", "concept", [3]),
        ("Örnek 1", "example", [4, 5]),
    ]
    # The second slide of the example repeats the question; it is read once.
    assert [p for p, _ in text_of(topics[1], pages)] == [4, 4, 5]


def test_a_slide_without_a_title_belongs_to_the_one_before():
    pages = [page(1, "Üstel Dağılım", BODY), page(2, "f(x) = λ e^(−λx), x ≥ 0.")]
    assert [t.pages for t in outline(pages, slides=True)] == [[1, 2]]


def test_running_text_is_split_at_numbered_headings_only():
    pages = [
        page(1, "1 Örnek uzay", BODY, "Ara başlık", BODY, "2 Olaylar", BODY),
        page(2, BODY, "0 1 2 3 4 günlük sayı", "3 Koşullu olasılık", BODY),
    ]
    topics = outline(pages, slides=False)
    assert [(t.title, t.pages) for t in topics] == [
        ("1 Örnek uzay", [1]),
        ("2 Olaylar", [1, 2]),
        ("3 Koşullu olasılık", [2]),
    ]


def test_a_very_short_note_still_has_topics():
    pages = [Page(1, "Yazma\n\nDeğişen blok sonradan yazılır.", "text")]
    assert [topic.title for topic in outline(pages, slides=True)] == ["Yazma"]
