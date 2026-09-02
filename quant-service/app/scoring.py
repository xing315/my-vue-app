from __future__ import annotations

from dataclasses import dataclass
from math import floor

from .config import POSITION_FLOOR, POSITION_RULES, POSITION_VOL_PENALTY_BANDS, RATING_BANDS, WEIGHTS

__all__ = ["WEIGHTS", "ScoreResult", "rating_for", "score_stock", "suggested_position", "board_lot_quantity"]

@dataclass(frozen=True)
class ScoreResult:
    score: int
    rating: str
    confidence: int
    excluded: bool

def rating_for(score: int) -> str:
    for threshold, name in RATING_BANDS:
        if score >= threshold: return name
    return RATING_BANDS[-1][1]

def score_stock(dimensions: dict[str, float], completeness: float = 1.0,
                exclusion_reasons: list[str] | None = None) -> ScoreResult:
    missing = set(WEIGHTS) - set(dimensions)
    completeness = max(0.0, min(1.0, completeness - len(missing) * 0.1))
    raw = sum(max(0.0, min(1.0, dimensions.get(k, 0))) * w for k, w in WEIGHTS.items())
    excluded = bool(exclusion_reasons)
    score = min(39, round(raw)) if excluded else round(raw)
    confidence = round(completeness * 100)
    if confidence < 60: score = min(score, 54)
    return ScoreResult(score, rating_for(score), confidence, excluded)

def suggested_position(score: int, confidence: int, volatility: float,
                       excluded: bool = False) -> tuple[int, int]:
    if excluded or score < 55 or confidence < 60: return (0, 0)
    upper = 0
    for min_score, min_confidence, cap in POSITION_RULES:
        if score >= min_score and confidence >= min_confidence:
            upper = cap
            break
    if volatility is not None and volatility > 0:
        for threshold, penalty in POSITION_VOL_PENALTY_BANDS:
            if volatility >= threshold:
                upper = max(POSITION_FLOOR, upper - penalty)
                break
    return (max(POSITION_FLOOR, upper - 2), upper)

def board_lot_quantity(budget: float, price: float, position: tuple[int, int]) -> int:
    if budget <= 0 or price <= 0 or position[1] == 0: return 0
    return floor((budget * (sum(position) / 2 / 100) / price) / 100) * 100
