"""Multi-tier knowledge retrieval with exact heading lookup and Okapi BM25 scoring."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from orchestra.context.indexer import DocumentSection


@dataclass
class RetrievalResult:
    section: DocumentSection
    score: float
    reason: str


class BM25Index:
    """Lightweight, zero-dependency Okapi BM25 implementation with inverted index."""

    def __init__(self, corpus: List[DocumentSection], k1: float = 1.5, b: float = 0.75):
        self.corpus = corpus
        self.k1 = k1
        self.b = b
        self.doc_len: List[int] = []
        self.avg_doc_len: float = 0.0
        self.doc_freqs: Dict[str, int] = {}
        self.inverted_index: Dict[str, Dict[int, int]] = {}
        self._build_index()

    @staticmethod
    def tokenize(text: str) -> List[str]:
        return [w.lower() for w in re.findall(r"\w+", text) if len(w) > 1]

    def _build_index(self) -> None:
        total_len = 0
        for idx, doc in enumerate(self.corpus):
            # Heading + content + tags
            full_text = f"{doc.heading} {doc.content} {' '.join(doc.tags)} {' '.join(doc.entities)}"
            tokens = self.tokenize(full_text)
            l = len(tokens)
            self.doc_len.append(l)
            total_len += l

            # Inverted index & document frequencies
            token_counts: Dict[str, int] = {}
            for t in tokens:
                token_counts[t] = token_counts.get(t, 0) + 1

            for t, count in token_counts.items():
                self.doc_freqs[t] = self.doc_freqs.get(t, 0) + 1
                if t not in self.inverted_index:
                    self.inverted_index[t] = {}
                self.inverted_index[t][idx] = count

        self.avg_doc_len = (total_len / len(self.corpus)) if self.corpus else 1.0

    def score(self, query_tokens: List[str]) -> List[float]:
        num_docs = len(self.corpus)
        scores = [0.0] * num_docs

        for q in query_tokens:
            postings = self.inverted_index.get(q)
            if not postings:
                continue

            df = self.doc_freqs.get(q, 0)
            if df == 0:
                continue

            # Standard Robertson-Spärck Jones IDF
            idf = math.log((num_docs - df + 0.5) / (df + 0.5) + 1.0)

            for idx, tf in postings.items():
                denom = tf + self.k1 * (1.0 - self.b + self.b * (self.doc_len[idx] / self.avg_doc_len))
                score_term = idf * (tf * (self.k1 + 1.0)) / denom

                # Heading boost: extra weight if query matches section heading exactly
                doc = self.corpus[idx]
                if q in doc.heading.lower():
                    score_term *= 2.0

                scores[idx] += score_term

        return scores


class KnowledgeRetriever:
    """Retrieves relevant knowledge slices using heading matches and BM25 ranking."""

    def __init__(self, sections: List[DocumentSection]):
        self.sections = sections
        self.bm25 = BM25Index(sections) if sections else None

    def retrieve(
        self,
        query: str,
        max_results: int = 5,
        min_score: float = 0.1,
    ) -> List[RetrievalResult]:
        if not self.sections or not self.bm25:
            return []

        clean_query = query.strip()
        if not clean_query:
            return []

        # 1. Exact Heading Lookup
        exact_results: List[RetrievalResult] = []
        q_lower = clean_query.lower()

        for s in self.sections:
            if s.heading.lower() == q_lower:
                exact_results.append(
                    RetrievalResult(
                        section=s,
                        score=10.0,
                        reason=f"Exact heading match: '{s.heading}'",
                    )
                )

        if exact_results:
            return exact_results[:max_results]

        # 2. BM25 Ranking
        query_tokens = BM25Index.tokenize(clean_query)
        if not query_tokens:
            return []

        scores = self.bm25.score(query_tokens)
        scored_sections = [
            (self.sections[i], scores[i])
            for i in range(len(self.sections))
            if scores[i] >= min_score
        ]

        scored_sections.sort(key=lambda x: x[1], reverse=True)

        results: List[RetrievalResult] = []
        for sec, sc in scored_sections[:max_results]:
            results.append(
                RetrievalResult(
                    section=sec,
                    score=round(sc, 3),
                    reason=f"BM25 keyword match (score: {sc:.2f})",
                )
            )

        return results
