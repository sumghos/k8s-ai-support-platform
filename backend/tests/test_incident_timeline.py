from app.incident_timeline import IncidentTimelineBuilder
from app.root_cause_analyzer import RootCauseAnalyzer


def test_timeline_sorts_events_and_lifecycle_chronologically():
    builder = IncidentTimelineBuilder()

    data = {
        "pod": "api-pod",
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "state": "Running",
                    "restart_count": 1,
                    "started_at": "2026-12-27T10:05:05Z",
                    "last_termination": {
                        "reason": "Error",
                        "exit_code": 255,
                        "started_at": "2026-12-27T10:00:00Z",
                        "finished_at": "2026-12-27T10:05:00Z",
                    },
                }
            ]
        },
        "events": [
            {
                "type": "Normal",
                "reason": "Started",
                "message": "Started container backend",
                "last_timestamp": "2026-12-27T10:05:06Z",
            },
            {
                "type": "Warning",
                "reason": "Unhealthy",
                "message": "Liveness probe failed: timeout",
                "last_timestamp": "2026-12-27T10:04:50Z",
            },
            {
                "type": "Normal",
                "reason": "Scheduled",
                "message": "Successfully assigned api-pod",
                "last_timestamp": "2026-12-27T09:59:50Z",
            },
        ],
    }

    timeline = builder.build(data)

    assert timeline["status"] == "BUILT"
    assert timeline["pod"] == "api-pod"
    assert timeline["latest_termination"]["exit_code"] == 255

    timestamps = [entry["timestamp"] for entry in timeline["timeline"]]
    assert timestamps == [
        "2026-12-27T09:59:50Z",
        "2026-12-27T10:00:00Z",
        "2026-12-27T10:04:50Z",
        "2026-12-27T10:05:00Z",
        "2026-12-27T10:05:05Z",
        "2026-12-27T10:05:06Z",
    ]

    assert [e["reason"] for e in timeline["events_before_latest_termination"]] == [
        "Scheduled",
        "Unhealthy",
    ]
    assert [e["reason"] for e in timeline["events_after_latest_termination"]] == [
        "Started",
    ]
    assert [e["reason"] for e in timeline["historical_events"]] == ["Scheduled"]
    assert [e["reason"] for e in timeline["relevant_events"]] == [
        "Unhealthy",
        "Started",
    ]


def test_timeline_marks_old_events_before_window_historical_without_started_at():
    builder = IncidentTimelineBuilder(correlation_window_seconds=300)

    data = {
        "pod": "api-pod",
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "state": "Waiting",
                    "reason": "CrashLoopBackOff",
                    "restart_count": 4,
                    "last_termination": {
                        "reason": "Error",
                        "exit_code": 255,
                        "finished_at": "2026-12-27T10:30:00Z",
                    },
                }
            ]
        },
        "events": [
            {
                "type": "Warning",
                "reason": "Unhealthy",
                "message": "Liveness probe failed: connection refused",
                "last_timestamp": "2026-12-27T10:10:00Z",
            },
            {
                "type": "Warning",
                "reason": "BackOff",
                "message": "Back-off restarting failed container",
                "last_timestamp": "2026-12-27T10:30:10Z",
            },
            {
                "type": "Normal",
                "reason": "Pulled",
                "message": "Container image already present",
                "last_timestamp": None,
            },
        ],
    }

    timeline = builder.build(data)

    assert [e["reason"] for e in timeline["historical_events"]] == ["Unhealthy"]
    assert [e["reason"] for e in timeline["relevant_events"]] == ["BackOff"]
    assert [e["reason"] for e in timeline["unverified_events"]] == ["Pulled"]


def test_rca_ignores_historical_liveness_kill_and_does_not_claim_root_cause_for_exit_255():
    analyzer = RootCauseAnalyzer()

    data = {
        "pod": "api-pod",
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "state": "Waiting",
                    "reason": "CrashLoopBackOff",
                    "restart_count": 6,
                    "last_termination": {
                        "reason": "Error",
                        "exit_code": 255,
                        "started_at": "2026-12-27T10:20:00Z",
                        "finished_at": "2026-12-27T10:25:00Z",
                    },
                }
            ]
        },
        "events": [
            {
                "type": "Warning",
                "reason": "Unhealthy",
                "message": "Liveness probe failed: timeout",
                "last_timestamp": "2026-12-27T09:50:00Z",
            },
            {
                "type": "Normal",
                "reason": "Killing",
                "message": "Container backend failed liveness probe, will be restarted",
                "last_timestamp": "2026-12-27T09:50:05Z",
            },
            {
                "type": "Warning",
                "reason": "BackOff",
                "message": "Back-off restarting failed container",
                "last_timestamp": "2026-12-27T10:25:10Z",
            },
        ],
    }

    result = analyzer.analyze(data)

    assert result["confirmed_restart_triggers"] == []
    assert [s["type"] for s in result["historical_signals"]] == [
        "LIVENESS_PROBE_FAILURE",
        "LIVENESS_PROBE_FAILURE",
    ]
    assert [s["type"] for s in result["observed_signals"]] == [
        "CONTAINER_RESTARTS",
        "NONZERO_EXIT",
    ]
    assert result["underlying_root_causes"][0]["cause"] == "ROOT_CAUSE_UNDETERMINED"
    assert result["underlying_root_causes"][0]["investigation_required"] is True
    assert result["investigation_required"] is True
