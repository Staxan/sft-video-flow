from sft_video_flow.artifact_analysis import (
    group_block_events,
    rule_summary,
    temporal_ratio,
)


def test_group_block_events_uses_temporal_clusters_not_percentile():
    points = [{"time": i / 10, "score": 1.0} for i in range(100)]
    points += [{"time": 5.0 + i / 10, "score": 1.2} for i in range(5)]
    events = group_block_events(points, video_duration=20.0, sensitivity="standard", sample_rate=10)
    assert len(events) == 1
    assert events[0]["type"] == "blocking"
    assert events[0]["status"] == "candidate"
    assert events[0]["start"] < 5.0 < events[0]["end"]
    assert events[0]["area_ratio"] is None


def test_short_spike_is_ignored_at_standard_sensitivity():
    points = [{"time": i / 10, "score": 1.0} for i in range(100)]
    points.append({"time": 5.0, "score": 2.0})
    assert group_block_events(points, 20.0, "standard", 10) == []


def test_temporal_ratio_merges_overlapping_events():
    events = [{"start": 1, "end": 3}, {"start": 2.5, "end": 5}, {"start": 8, "end": 9}]
    assert temporal_ratio(events, 10) == 0.5
    summary = rule_summary(events, 10)
    assert summary["temporal_percent"] == 50.0
    assert summary["exceeds_20_percent"] is True
    assert summary["area_rule"] == "requires_localized_area"
