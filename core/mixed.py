"""Per-invocation candidate selection. Retrieval scores are never proof of equality."""

import re
from collections import Counter
from dataclasses import dataclass

from core.config import uuid_string
from core.errors import KnowledgeError

METHODS = ("hybrid_search", "full_text_search", "semantic_search")
LIMIT = 6


def _grams(text):
    folded = text.casefold()
    return (folded[i : i + 6] for i in range(len(folded) - 5))


def _regions(text):
    text = text.strip()
    if not text:
        raise KnowledgeError("invalid_text")
    if len(text) <= 24000:
        return (text,)
    mid = len(text) // 2
    return tuple(part for part in (text[:8000], text[mid - 4000 : mid + 4000].strip(), text[-8000:]) if part)


@dataclass(frozen=True)
class QueryPlan:
    queries: tuple[str, ...]
    rare: frozenset[str]

    def score(self, segment):
        return len(self.rare.intersection(_grams(segment[:4096])))


def plan(text):
    regions = _regions(text)
    freq = Counter(g for part in regions for g in _grams(part))
    rare = frozenset(g for g, n in freq.items() if n == 1)

    def weight(chunk):
        return sum(g in rare for g in _grams(chunk))

    def best_window(part):
        chunks = (part[i : i + 100].strip() for i in range(0, len(part), 20))
        return max(filter(None, chunks), key=weight, default=part[-100:])

    if len(regions) > 1:
        # Keep a slot for each region even if templates tie. Never join across gaps.
        queries = [best_window(part) for part in regions]
        if len(queries) < 3:
            queries.insert(1, regions[0][:200])
        queries[-1] = max((regions[-1][-100:], queries[-1]), key=weight)
    else:
        part = regions[0]
        window = best_window(part)
        phrases = (s.strip() for s in re.split(r"[\r\n。！？.!?；;]+", part))
        sentence = max(
            (s for s in phrases if 6 <= len(s) <= 200), key=lambda s: weight(s) / (len(s) + 30) ** 0.5, default=window
        )
        tokens = Counter(re.findall(r"[a-zA-Z0-9_-]{3,}|[\u4e00-\u9fff]{2,8}", part))
        focus = " ".join(t for t, n in tokens.items() if n == 1)
        middle = max(0, (len(part) - 200) // 2)
        choices = (sentence, focus, window, part[:200], part[middle : middle + 200], part[-200:])
        queries = list(dict.fromkeys(s.strip()[:200] for s in choices if s.strip()))
        # Even a single character must exercise every required retrieval method.
        queries = (queries + [part[:200]] * 3)[:3]
    return QueryPlan(tuple(q[:200].strip() for q in queries), rare)


def rank(finger, sources, pending, groups, recent, overlap=None):
    required = list(dict.fromkeys(finger + sources + pending))
    votes = Counter()
    for group in groups:
        for pos, i in enumerate(dict.fromkeys(group), 1):
            votes[i] += 1 / pos
    scores = overlap or {}
    ordered = sorted(votes, key=lambda i: (-scores.get(i, 0), -votes[i]))
    return list(dict.fromkeys(required + ordered + recent)), len(required) > LIMIT


def retrieve(client, target, text):
    query_plan = plan(text)
    scores = {}
    groups = []
    for method, query in zip(METHODS, query_plan.queries, strict=True):
        if not query:
            raise KnowledgeError("invalid_response")
        result = client._request(
            "POST",
            client._dataset_path(target) + "/retrieve",
            payload=dict(
                query=query,
                retrieval_model=dict(
                    search_method=method, top_k=4, reranking_enable=False, score_threshold_enabled=False
                ),
            ),
        )
        records = result.get("records")
        if result.get("error") or result.get("code") or not isinstance(records, list) or len(records) > 32:
            raise KnowledgeError("invalid_response")
        group = []
        for hit in records:
            segment = hit.get("segment") if isinstance(hit, dict) else None
            if not isinstance(segment, dict):
                raise KnowledgeError("invalid_response")
            i = uuid_string(segment.get("document_id"))
            body = segment.get("content")
            if (
                not i
                or client.config.api_key in i
                or segment.get("dataset_id", target) != target
                or not isinstance(body, str)
                or not body.strip()
            ):
                raise KnowledgeError("invalid_response")
            group.append(i)
            scores[i] = max(scores.get(i, 0), query_plan.score(body))
        groups.append(group)
        client.check_deadline()
    return groups, scores
