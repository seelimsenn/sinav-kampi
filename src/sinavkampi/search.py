"""Search over the passages of one document: keywords (BM25), meaning, or both."""

import math
from collections import Counter
from collections.abc import Sequence

import numpy as np

from sinavkampi.textnorm import search_terms
from sinavkampi.types import Chunk, Hit, SearchMode

K1 = 1.2
B = 0.75
RRF_CONSTANT = 60
MIN_PREFIX = 4  # "küme" also finds "kümeler", but "zar" does not find "zarf"

# (chunk position, score), best first
_Ranking = list[tuple[int, float]]


def _normalise(vectors: np.ndarray) -> np.ndarray:
    vectors = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(vectors, axis=-1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


def _same_word(one: str, other: str) -> bool:
    """Equal, or the shorter term is the beginning of the longer one."""
    if one == other:
        return True
    short, long = sorted((one, other), key=len)
    return len(short) >= MIN_PREFIX and not short.isdigit() and long.startswith(short)


class SearchIndex:
    """`vectors` holds one row per chunk, or is None when the document is not embedded."""

    def __init__(self, chunks: Sequence[Chunk], vectors: np.ndarray | None):
        self.chunks = list(chunks)
        if vectors is not None and len(vectors) != len(self.chunks):
            raise ValueError("need exactly one vector per chunk")
        self.vectors = None if vectors is None else _normalise(vectors)
        self._counts = [Counter(search_terms(f"{c.heading} {c.text}")) for c in self.chunks]
        self._lengths = [sum(counts.values()) for counts in self._counts]
        self._mean_length = sum(self._lengths) / max(len(self._lengths), 1)
        self._terms = sorted({term for counts in self._counts for term in counts})

    def _sorted(self, scores: dict[int, float]) -> _Ranking:
        return sorted(scores.items(), key=lambda item: (-item[1], self.chunks[item[0]].id))

    def _keyword_ranking(self, query: str) -> _Ranking:
        scores: dict[int, float] = {}
        total = len(self.chunks)
        for term in set(search_terms(query)):
            forms = [known for known in self._terms if _same_word(term, known)]
            totals = {
                position: count
                for position, counts in enumerate(self._counts)
                if (count := sum(counts[form] for form in forms))
            }
            idf = math.log(1 + (total - len(totals) + 0.5) / (len(totals) + 0.5))
            for position, count in totals.items():
                length = 1 - B + B * self._lengths[position] / self._mean_length
                gain = idf * count * (K1 + 1) / (count + K1 * length)
                scores[position] = scores.get(position, 0.0) + gain
        return self._sorted(scores)

    def _meaning_ranking(self, query_vector: np.ndarray | None) -> _Ranking:
        if self.vectors is None or query_vector is None or not self.chunks:
            return []
        similarity = self.vectors @ _normalise(query_vector)
        return self._sorted(dict(enumerate(similarity.tolist())))

    def keyword(self, query: str, k: int) -> list[Hit]:
        ranking = self._keyword_ranking(query)[:k]
        return [
            Hit(self.chunks[position], score, keyword_rank=rank)
            for rank, (position, score) in enumerate(ranking, start=1)
        ]

    def meaning(self, query_vector: np.ndarray, k: int) -> list[Hit]:
        ranking = self._meaning_ranking(query_vector)[:k]
        return [
            Hit(self.chunks[position], score, meaning_rank=rank)
            for rank, (position, score) in enumerate(ranking, start=1)
        ]

    def combined(self, query: str, query_vector: np.ndarray | None, k: int) -> list[Hit]:
        """Reciprocal rank fusion of the two full rankings."""
        rankings = (self._keyword_ranking(query), self._meaning_ranking(query_vector))
        ranks = [{p: rank for rank, (p, _) in enumerate(r, start=1)} for r in rankings]
        scores: dict[int, float] = {}
        for ranking in ranks:
            for position, rank in ranking.items():
                scores[position] = scores.get(position, 0.0) + 1 / (RRF_CONSTANT + rank)
        return [
            Hit(self.chunks[p], score, ranks[0].get(p), ranks[1].get(p))
            for p, score in self._sorted(scores)[:k]
        ]

    def search(
        self, query: str, mode: SearchMode, k: int, query_vector: np.ndarray | None = None
    ) -> list[Hit]:
        if mode == "keyword":
            return self.keyword(query, k)
        if mode == "meaning":
            return self.meaning(query_vector, k)
        return self.combined(query, query_vector, k)
