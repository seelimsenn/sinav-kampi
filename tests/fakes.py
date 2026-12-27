"""A stand-in for the model, and a small original lecture note to ask about."""

import json
from collections.abc import Callable, Iterator

from sinavkampi.ollama import ModelUnavailable
from sinavkampi.types import Chunk, Hit, Page

Reply = dict | str | Exception | Callable[[str, str], dict | str]


class CutOff(str):
    """A reply that hit the length limit: the pieces arrive, then the client raises."""


class FakeModel:
    """Gives the prepared replies in order and remembers what it was asked."""

    def __init__(self, *replies: Reply) -> None:
        self.replies = list(replies)
        self.prompts: list[tuple[str, str]] = []
        self.schemas: list[dict] = []
        self.images: list[list[bytes]] = []
        self.readings: list[tuple[str, str]] = []  # second readings answered without a reply

    def stream_json(self, system: str, user: str, schema: dict, **options: object) -> Iterator[str]:
        if (fine := self._nothing_wrong(schema)) is not None:
            self.readings.append((system, user))
            yield fine
            return
        self.prompts.append((system, user))
        self.schemas.append(schema)
        self.images.append(list(options.get("images") or []))
        reply = self.replies.pop(0)
        if callable(reply):
            reply = reply(system, user)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)
        for i in range(0, len(text), 7):
            yield text[i : i + 7]
        if isinstance(reply, CutOff):
            raise ModelUnavailable("bad_output", "cut off")

    def _nothing_wrong(self, schema: dict) -> str | None:
        """The second readings find nothing unless a test prepares their reply. A translation
        comes back empty, so the sentences are judged as they are."""
        # what a detailed answer asks for afterwards: nothing is written unless a test prepares it
        if not self.replies and set(schema.get("properties", {})) in ({"whys"}, {"sentences"}):
            return "{}"
        if "sound" in schema.get("properties", {}):
            if self.replies and isinstance(self.replies[0], dict) and "sound" in self.replies[0]:
                return None
            return json.dumps({"sound": True})
        for key, verdict in (("translations", {}), ("reviews", {"false": False}), ("wordings", {})):
            if key not in schema.get("properties", {}):
                continue
            if self.replies and isinstance(self.replies[0], dict) and key in self.replies[0]:
                return None
            count = schema["properties"][key]["minItems"]
            entries = [{"n": n, **verdict} for n in range(1, count + 1)]
            return json.dumps({key: entries})
        return None

    def chat_json(self, system: str, user: str, schema: dict, **options: object) -> dict:
        return json.loads("".join(self.stream_json(system, user, schema, **options)))


_TEXTS = (
    "Önbelleğin çalışması\n\n"
    "İşlemci bir veriyi önce önbellekte arar. Veri oradaysa buna isabet, orada değilse ıska "
    "denir. Örnek sistemimizde blok boyutu 64 bayttır. İsabet süresi 4 çevrim, ıska oranı %5 ve "
    "ıska cezası 200 çevrim olursa ortalama erişim süresi 14 çevrim bulunur.",
    "Yazma ve yer değiştirme\n\n"
    "Geri yazma yönteminde değişen blok, ancak önbellekten atılırken ana belleğe yazılır. Bu "
    "yöntem bellek trafiğini azaltır, fakat bloğun değişip değişmediğini gösteren bir kirli bit "
    "gerektirir. LRU yöntemi en uzun süredir kullanılmayan bloğu çıkarır.",
    "Blokların yerleştirilmesi\n\n"
    "Tam ilişkili önbellekte bir blok herhangi bir satıra yerleşebilir. Çakışma ıskası, "
    "blokların aynı kümeye düşmesinden kaynaklanır ve tam ilişkili önbellekte oluşmaz. Zorunlu "
    "ıska ise bir bloğa ilk kez erişildiğinde olur.",
)


def sample_pages() -> list[Page]:
    return [Page(number, text, "text") for number, text in enumerate(_TEXTS, start=1)]


def sample_chunks() -> list[Chunk]:
    return [
        Chunk(page.number - 1, page.number, 0, len(page.text), page.text, page.text.split("\n")[0])
        for page in sample_pages()
    ]


def sample_hits(*page_numbers: int) -> list[Hit]:
    """Hits for the given pages in that order; all pages by default."""
    chunks = sample_chunks()
    return [Hit(chunks[number - 1], 1.0) for number in page_numbers or (1, 2, 3)]
