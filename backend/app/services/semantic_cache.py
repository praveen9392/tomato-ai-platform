import hashlib
import json
import math
import re
import time
import uuid
from dataclasses import dataclass

from app.core.config import settings
from app.schemas.chat import ChatCompletionRequest, ChatCompletionResponse

_EMBEDDING_DIM = 128
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_NUMBER_RE = re.compile(r"\b\d+\b")


def compute_text_embedding(text: str) -> list[float]:
    """Compute a deterministic L2-normalized embedding vector for semantic similarity."""
    vec = [0.0] * _EMBEDDING_DIM
    lowered = text.lower().strip()
    if not lowered:
        return vec

    tokens = _TOKEN_RE.findall(lowered)
    features: list[str] = list(tokens)
    for token in tokens:
        if len(token) >= 3:
            for i in range(len(token) - 2):
                features.append(token[i : i + 3])

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % _EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two L2-normalized vectors."""
    return sum(x * y for x, y in zip(a, b, strict=True))


def _prompt_text(request: ChatCompletionRequest) -> str:
    parts = [f"{m.role}:{m.content or ''}" for m in request.messages]
    return "\n".join(parts)


def _params_signature(request: ChatCompletionRequest) -> str:
    payload = {
        "temperature": request.temperature,
        "tools": [t.model_dump() for t in request.tools] if request.tools else None,
        "tool_choice": request.tool_choice,
        "response_format": request.response_format,
    }
    return json.dumps(payload, sort_keys=True)


@dataclass
class _CacheEntry:
    embedding: list[float]
    model: str
    params_signature: str
    numeric_tokens: tuple[str, ...]
    response: ChatCompletionResponse
    expires_at: float


class SemanticCacheService:
    """Team-scoped in-memory semantic cache with configurable threshold and TTL."""

    def __init__(
        self,
        similarity_threshold: float | None = None,
        ttl_seconds: int | None = None,
    ) -> None:
        self.similarity_threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else settings.SEMANTIC_CACHE_THRESHOLD
        )
        self.ttl_seconds = (
            ttl_seconds if ttl_seconds is not None else settings.SEMANTIC_CACHE_TTL_SECONDS
        )
        self._entries: dict[uuid.UUID, list[_CacheEntry]] = {}
        self._team_counters: dict[str, list[int]] = {}
        self.hits: int = 0
        self.misses: int = 0
        self.max_entries_per_team = 256

    def _record_hit(self, team_id: uuid.UUID) -> None:
        self.hits += 1
        counter = self._team_counters.setdefault(str(team_id), [0, 0])
        counter[0] += 1

    def _record_miss(self, team_id: uuid.UUID) -> None:
        self.misses += 1
        counter = self._team_counters.setdefault(str(team_id), [0, 0])
        counter[1] += 1

    def _prune_expired(self, team_id: uuid.UUID, now: float) -> None:
        entries = self._entries.get(team_id)
        if not entries:
            return
        self._entries[team_id] = [e for e in entries if e.expires_at > now]

    def lookup(
        self,
        team_id: uuid.UUID,
        request: ChatCompletionRequest,
    ) -> ChatCompletionResponse | None:
        """Return a cached response for the given team if similarity >= threshold."""
        now = time.monotonic()
        self._prune_expired(team_id, now)
        entries = self._entries.get(team_id, [])
        if not entries:
            self._record_miss(team_id)
            return None

        prompt = _prompt_text(request)
        query_vec = compute_text_embedding(prompt)
        query_sig = _params_signature(request)
        query_nums = tuple(_NUMBER_RE.findall(prompt))
        best_score = -1.0
        best_entry: _CacheEntry | None = None

        for entry in entries:
            if (
                entry.model != request.model
                or entry.params_signature != query_sig
                or entry.numeric_tokens != query_nums
            ):
                continue
            score = cosine_similarity(query_vec, entry.embedding)
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry is not None and best_score >= self.similarity_threshold:
            self._record_hit(team_id)
            return best_entry.response.model_copy(deep=True)

        self._record_miss(team_id)
        return None

    def store(
        self,
        team_id: uuid.UUID,
        request: ChatCompletionRequest,
        response: ChatCompletionResponse,
    ) -> None:
        """Store a response in the team's semantic cache."""
        now = time.monotonic()
        self._prune_expired(team_id, now)
        prompt = _prompt_text(request)
        embedding = compute_text_embedding(prompt)
        entry = _CacheEntry(
            embedding=embedding,
            model=request.model,
            params_signature=_params_signature(request),
            numeric_tokens=tuple(_NUMBER_RE.findall(prompt)),
            response=response.model_copy(deep=True),
            expires_at=now + self.ttl_seconds,
        )
        entries = self._entries.setdefault(team_id, [])
        entries.append(entry)
        if len(entries) > self.max_entries_per_team:
            del entries[: len(entries) - self.max_entries_per_team]

    def metrics(self, team_id: uuid.UUID | None = None) -> dict[str, float | int]:
        """Return cache hit/miss metrics (global or scoped to one team)."""
        if team_id is not None:
            key = str(team_id)
            hits, misses = self._team_counters.get(key, [0, 0])
            entries_count = len(self._entries.get(team_id, []))
        else:
            hits, misses = self.hits, self.misses
            entries_count = sum(len(v) for v in self._entries.values())
        total = hits + misses
        hit_rate = round(hits / total, 4) if total > 0 else 0.0
        return {
            "hits": hits,
            "misses": misses,
            "total_lookups": total,
            "hit_rate": hit_rate,
            "entries_count": entries_count,
        }
