"""Central model parameters.

Every tunable threshold lives here so weight changes or gate adjustments never
require touching business logic. The payload carries a fingerprint of these
values (see param_fingerprint) so any published snapshot is reproducible.
"""
from __future__ import annotations

import hashlib
import json

# 六维权重（合计 100）
WEIGHTS = {"quality": 25, "growth": 20, "valuation": 20, "trend": 15, "risk": 10, "liquidity": 10}

# 评分与信号阈值
SIGNAL_SCORE_THRESHOLDS = (70, 80)
SIGNAL_SCORE_CHANGE = 5
RATING_BANDS = ((80, "重点研究"), (70, "值得关注"), (55, "中性观察"), (40, "谨慎"), (0, "回避"))

# 硬性过滤门槛
MIN_HISTORY_DAYS = 240
MIN_AVG_AMOUNT_20 = 20_000_000
MIN_COVERAGE = 0.75
MIN_PUBLISH_COUNT = 1000

# 推荐 / 组合约束
TOP_LIMIT = 30
TOP_INDUSTRY_CAP = 4
TOP_MIN_SCORE = 55
TOP_MIN_CONFIDENCE = 70

# 仓位规则：score/confidence 分档上限（%），波动率超过阈值时降档
POSITION_RULES = ((80, 80, 8), (70, 0, 5), (0, 0, 3))
POSITION_VOL_PENALTY_BANDS = ((0.40, 2), (0.30, 1))   # (年化波动 >= 阈值, 上限降几个百分点)
POSITION_FLOOR = 2

MODEL_VERSION = "cn-equity-v1.2"

_FINGERPRINT_KEYS = ("WEIGHTS", "SIGNAL_SCORE_THRESHOLDS", "SIGNAL_SCORE_CHANGE",
                     "MIN_HISTORY_DAYS", "MIN_AVG_AMOUNT_20", "TOP_LIMIT", "TOP_INDUSTRY_CAP")


def param_fingerprint() -> str:
    """Stable short hash of the parameters that shape published scores."""
    blob = json.dumps({key: globals()[key] for key in sorted(_FINGERPRINT_KEYS)},
                      ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]
