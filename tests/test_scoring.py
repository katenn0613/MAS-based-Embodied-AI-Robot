from scripts.score_vision import score


def test_score_counts_failure_and_preserves_first_start():
    def event(turn, kind, **payload):
        return dict(correlation_id=turn, type=kind, payload=payload)

    trials = score(
        [
            event("a", "intent.detected", needs_vision=True),
            event("a", "vision.updated", objects=["马克杯"]),
            event("a", "action.started", startup_ms=2500),
            event("a", "action.started", startup_ms=2800),
            event("b", "intent.detected", needs_vision=True),
            event("b", "planning.failed", reason="timeout"),
        ],
        ["杯子|马克杯", "剪刀"],
    )
    assert trials[0]["hit"] and trials[0]["startup_ms"] == 2500
    assert not trials[1]["hit"] and trials[1]["startup_ms"] is None
