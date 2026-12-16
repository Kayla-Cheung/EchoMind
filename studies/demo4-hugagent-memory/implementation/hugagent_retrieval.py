"""Local embedding backends and vector-space top-k selection algorithms (Vanilla, MMR, Contrastive-MMR).

Supports two backends:
  - 'sbert': local SentenceTransformer (default 'sentence-transformers/all-MiniLM-L6-v2' on safe CPU)
  - 'tfidf': pure-Python stdlib TF-IDF cosine vectors (zero external downloads; ideal for offline unit tests/CI)
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall((text or "").lower())


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [x / norm for x in vec]


def format_qa_for_embedding(qa: dict[str, Any]) -> str:
    return f"Q: {qa.get('question', '')}\nA: {qa.get('answer', '')}"


def format_query_for_embedding(item: dict[str, Any]) -> str:
    q = str(item.get("task_question") or "")
    reason = str(item.get("reason_text") or "")
    if reason:
        return f"{q} {reason}".strip()
    return q.strip()


@dataclass
class RetrievalResult:
    strategy: str
    k: int
    embedder_name: str
    selected_indices: list[int]  # ordered ascending by query similarity (highest closest to query)
    selected_scores: list[float]
    mean_query_relevance: float
    intra_set_redundancy: float  # mean off-diagonal pairwise cosine similarity
    boundary_index: int | None = None

    def provenance(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "k": self.k,
            "embedder": self.embedder_name,
            "selected_indices": self.selected_indices,
            "selected_memory_ids": [f"M{idx + 1:02d}" for idx in self.selected_indices],
            "selected_scores": [round(s, 4) for s in self.selected_scores],
            "mean_query_relevance": round(self.mean_query_relevance, 4),
            "intra_set_redundancy": round(self.intra_set_redundancy, 4),
            "boundary_memory_id": f"M{self.boundary_index + 1:02d}" if self.boundary_index is not None else None,
        }


class LocalEmbedder:
    """Unified interface returning L2-normalized dense float vectors."""

    def __init__(
        self,
        backend: str = "sbert",
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: str = "cpu",
    ) -> None:
        self.backend = backend
        self.model_name = model_name if backend == "sbert" else "stdlib-tfidf-cosine-v1"
        self.device = device
        self._sbert = None

        if backend == "sbert":
            from sentence_transformers import SentenceTransformer

            self._sbert = SentenceTransformer(model_name, device=device)
        elif backend != "tfidf":
            raise ValueError(f"Unsupported embedder backend: {backend}")

    def encode_bank_and_queries(
        self,
        doc_texts: list[str],
        query_texts: list[str],
    ) -> tuple[list[list[float]], list[list[float]]]:
        """Encode documents and queries into a shared L2-normalized vector space."""
        if self.backend == "sbert":
            assert self._sbert is not None
            d_arr = self._sbert.encode(
                doc_texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            q_arr = self._sbert.encode(
                query_texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            return [row.tolist() for row in d_arr], [row.tolist() for row in q_arr]

        # Pure-stdlib TF-IDF cosine vectors (fit IDF on docs + queries of this bank)
        all_toks = [_tokenize(t) for t in doc_texts] + [_tokenize(t) for t in query_texts]
        vocab: dict[str, int] = {}
        df: Counter[str] = Counter()
        for toks in all_toks:
            for tok in set(toks):
                df[tok] += 1
                if tok not in vocab:
                    vocab[tok] = len(vocab)
        n_total = max(1, len(all_toks))
        idf = [0.0] * len(vocab)
        for tok, idx in vocab.items():
            idf[idx] = math.log((1.0 + n_total) / (1.0 + df[tok])) + 1.0

        def vec_of(toks: list[str]) -> list[float]:
            v = [0.0] * len(vocab)
            counts = Counter(toks)
            for tok, cnt in counts.items():
                idx = vocab.get(tok)
                if idx is not None:
                    v[idx] = (1.0 + math.log(cnt)) * idf[idx]
            return _l2_normalize(v)

        d_vecs = [vec_of(_tokenize(t)) for t in doc_texts]
        q_vecs = [vec_of(_tokenize(t)) for t in query_texts]
        return d_vecs, q_vecs


def mean_pairwise_cosine(doc_vecs: list[list[float]], indices: list[int]) -> float:
    n = len(indices)
    if n < 2:
        return 0.0
    total = 0.0
    pairs = 0
    for i in range(n):
        vi = doc_vecs[indices[i]]
        for j in range(i + 1, n):
            total += _dot(vi, doc_vecs[indices[j]])
            pairs += 1
    return total / pairs if pairs else 0.0


def _order_ascending_by_relevance(indices: list[int], sims: list[float]) -> tuple[list[int], list[float]]:
    """Sort ascending by relevance so the highest-relevance memory sits closest to the query."""
    ordered = sorted(indices, key=lambda idx: (sims[idx], idx))
    return ordered, [sims[idx] for idx in ordered]


def retrieve_memories(
    query_vec: list[float],
    doc_vecs: list[list[float]],
    *,
    strategy: str,
    k: int = 5,
    mmr_lambda: float = 0.6,
    boundary_novelty_weight: float = 0.7,
    embedder_name: str = "unknown",
) -> RetrievalResult:
    """Select top-k indices from doc_vecs using vanilla_topk, mmr, or contrastive_mmr."""
    n_docs = len(doc_vecs)
    if n_docs == 0:
        return RetrievalResult(strategy, k, embedder_name, [], [], 0.0, 0.0, None)

    k_eff = min(max(1, k), n_docs)
    sims = [_dot(dv, query_vec) for dv in doc_vecs]

    if strategy == "vanilla_topk":
        ranked = sorted(range(n_docs), key=lambda i: (-sims[i], i))[:k_eff]
        ordered, scores = _order_ascending_by_relevance(ranked, sims)
        return RetrievalResult(
            strategy=strategy,
            k=k_eff,
            embedder_name=embedder_name,
            selected_indices=ordered,
            selected_scores=scores,
            mean_query_relevance=sum(scores) / len(scores),
            intra_set_redundancy=mean_pairwise_cosine(doc_vecs, ordered),
            boundary_index=None,
        )

    if strategy in ("mmr", "contrastive_mmr"):
        doc_sim = [[_dot(doc_vecs[i], doc_vecs[j]) for j in range(n_docs)] for i in range(n_docs)]
        mmr_target = k_eff if (strategy == "mmr" or n_docs <= k_eff or k_eff < 2) else (k_eff - 1)
        selected: list[int] = []
        candidates = list(range(n_docs))
        for _ in range(mmr_target):
            if not selected:
                best = max(candidates, key=lambda i: (sims[i], -i))
            else:
                best = max(
                    candidates,
                    key=lambda i: (
                        mmr_lambda * sims[i] - (1.0 - mmr_lambda) * max(doc_sim[i][j] for j in selected),
                        -i,
                    ),
                )
            selected.append(best)
            candidates.remove(best)

        boundary_idx: int | None = None
        if strategy == "contrastive_mmr" and len(selected) < k_eff and candidates:
            dim = len(doc_vecs[0])
            centroid = _l2_normalize([sum(doc_vecs[i][d] for i in range(n_docs)) / n_docs for d in range(dim)])
            w_nov = boundary_novelty_weight
            w_rel = 1.0 - w_nov
            boundary_idx = max(
                candidates,
                key=lambda i: (w_nov * (1.0 - _dot(doc_vecs[i], centroid)) + w_rel * sims[i], -i),
            )
            selected.append(boundary_idx)

        ordered, scores = _order_ascending_by_relevance(selected, sims)
        return RetrievalResult(
            strategy=strategy,
            k=k_eff,
            embedder_name=embedder_name,
            selected_indices=ordered,
            selected_scores=scores,
            mean_query_relevance=sum(scores) / len(scores),
            intra_set_redundancy=mean_pairwise_cosine(doc_vecs, ordered),
            boundary_index=boundary_idx,
        )

    raise ValueError(f"Unsupported retrieval strategy: {strategy}")
