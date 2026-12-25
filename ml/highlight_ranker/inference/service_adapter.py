from __future__ import annotations

from dataclasses import dataclass
import pandas as pd

from ml.highlight_ranker.inference.ranker_v1 import HighlightRankerV1, baseline_heuristic_v1


@dataclass
class RankedCandidate:
    candidate_id: str
    score: float
    backend: str


def rank_candidates(candidates: pd.DataFrame, use_xgb: bool = False) -> list[RankedCandidate]:
    if candidates.empty:
        return []
    if not use_xgb:
        scores = baseline_heuristic_v1(candidates)
        backend = "baseline_heuristic_v1"
    else:
        ranker = HighlightRankerV1.load()
        scores = ranker.score(candidates)
        backend = ranker.backend

    ids = candidates["candidate_id"].astype(str).tolist()
    out = [RankedCandidate(candidate_id=cid, score=float(s), backend=backend) for cid, s in zip(ids, scores)]
    out.sort(key=lambda r: r.score, reverse=True)
    return out