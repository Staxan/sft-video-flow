from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

SENSITIVITY = {
    "low": {"z": 3.0, "min_duration": 0.50, "min_points": 5},
    "standard": {"z": 2.0, "min_duration": 0.20, "min_points": 3},
    "high": {"z": 1.25, "min_duration": 0.10, "min_points": 2},
}


@dataclass(frozen=True)
class SensitivityConfig:
    name: str
    z_threshold: float
    min_duration: float
    min_points: int


def sensitivity_config(name: str = "standard") -> SensitivityConfig:
    values = SENSITIVITY.get(name, SENSITIVITY["standard"])
    return SensitivityConfig(
        name=name,
        z_threshold=values["z"],
        min_duration=values["min_duration"],
        min_points=values["min_points"],
    )


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def _mad(values: list[float], center: float) -> float:
    return _median([abs(value - center) for value in values])


def group_block_events(
    points: Iterable[dict[str, float]],
    video_duration: float,
    sensitivity: str = "standard",
    sample_rate: float = 30.0,
) -> list[dict[str, Any]]:
    """Turn frame-level blockdetect scores into reproducible candidate events.

    The result is deliberately a candidate signal, not a confirmed artifact.
    Robust z-scores avoid selecting a fixed percentile from every clean clip.
    """
    rows = sorted(
        (float(point["time"]), float(point["score"]))
        for point in points
        if point.get("time") is not None and point.get("score") is not None
    )
    if not rows or video_duration <= 0:
        return []
    config = sensitivity_config(sensitivity)
    values = [score for _, score in rows]
    center = _median(values)
    scale = max(_mad(values, center) * 1.4826, 0.015)
    threshold = center + config.z_threshold * scale
    active = [(time, score) for time, score in rows if score >= threshold]
    if not active:
        return []

    step = 1.0 / max(sample_rate, 1.0)
    groups: list[list[tuple[float, float]]] = []
    for row in active:
        if not groups or row[0] - groups[-1][-1][0] > max(step * 2.5, 0.12):
            groups.append([row])
        else:
            groups[-1].append(row)

    events: list[dict[str, Any]] = []
    for group in groups:
        start = max(0.0, group[0][0] - step / 2)
        end = min(video_duration, group[-1][0] + step / 2)
        duration = end - start
        if duration < config.min_duration or len(group) < config.min_points:
            continue
        peak_time, peak_score = max(group, key=lambda item: item[1])
        z_score = max(0.0, (peak_score - center) / scale)
        events.append(
            {
                "type": "blocking",
                "status": "candidate",
                "start": round(start, 3),
                "end": round(end, 3),
                "duration": round(duration, 3),
                "peak": round(peak_time, 3),
                "score": round(peak_score, 4),
                "z_score": round(z_score, 2),
                "points": len(group),
                "area_ratio": None,
                "on_main_subject": None,
                "reasons": ["blockdetect_peak"],
            }
        )
    return events


def temporal_ratio(events: Iterable[dict[str, Any]], video_duration: float) -> float:
    if video_duration <= 0:
        return 0.0
    intervals = sorted(
        (max(0.0, float(event["start"])), min(video_duration, float(event["end"])))
        for event in events
        if event.get("start") is not None and event.get("end") is not None
    )
    total = 0.0
    current_start: float | None = None
    current_end: float | None = None
    for start, end in intervals:
        if end <= start:
            continue
        if current_start is None or current_end is None:
            current_start, current_end = start, end
        elif start <= current_end:
            current_end = max(current_end, end)
        else:
            total += current_end - current_start
            current_start, current_end = start, end
    if current_start is not None and current_end is not None:
        total += current_end - current_start
    return round(min(1.0, total / video_duration), 6)


def rule_summary(events: list[dict[str, Any]], video_duration: float) -> dict[str, Any]:
    ratio = temporal_ratio(events, video_duration)
    area_ratios = [
        float(event["area_ratio"])
        for event in events
        if event.get("area_ratio") is not None
    ]
    peak_area_percent = round(max(area_ratios) * 100, 3) if area_ratios else 0.0
    covered_area_percent = round(sum(area_ratios) * 100, 3) if area_ratios else 0.0
    return {
        "candidate_events": len(events),
        "temporal_ratio": ratio,
        "temporal_percent": round(ratio * 100, 3),
        "peak_area_percent": peak_area_percent,
        "covered_area_percent": covered_area_percent,
        "exceeds_20_percent": ratio > 0.20,
        "exceeds_5_percent_area": peak_area_percent > 5.0,
        "area_rule": "requires_localized_area",
        "verdict": "candidate_only",
    }
