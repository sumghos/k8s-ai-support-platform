from app.root_cause_analyzer import RootCauseAnalyzer


def test_container_crash_root_cause():
    analyzer = RootCauseAnalyzer()

    data = {
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "restart_count": 5,
                    "exit_code": 1,
                }
            ]
        }
    }

    result = analyzer.analyze(data)

    assert result["status"] == "ANALYZED"
    assert result["root_cause_count"] == 1
    assert result["investigation_required"] is True

    signal_types = [s["type"] for s in result["observed_signals"]]
    assert signal_types == ["CONTAINER_RESTARTS", "NONZERO_EXIT"]

    finding = result["underlying_root_causes"][0]
    assert finding["cause"] == "ROOT_CAUSE_UNDETERMINED"
    assert finding["investigation_required"] is True
    assert result["root_causes"] == result["underlying_root_causes"]
    assert (
        "Inspect previous container logs and termination details to identify why the process exited."
        in result["recommendations"]
    )


def test_specific_termination_reason_identifies_root_cause():
    analyzer = RootCauseAnalyzer()

    data = {
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "restart_count": 3,
                    "last_termination": {
                        "reason": "StartError",
                        "exit_code": 128,
                    },
                }
            ]
        }
    }

    result = analyzer.analyze(data)

    assert result["underlying_root_causes"] == [
        {
            "cause": "UNSUCCESSFUL_CONTAINER_TERMINATION",
            "confidence": "MEDIUM",
            "evidence": ["Exit code: 128", "Termination reason: StartError"],
            "investigation_required": True,
        }
    ]


def test_health_probe_failure_root_cause():
    analyzer = RootCauseAnalyzer()

    data = {
        "events": [
            {
                "type": "Warning",
                "reason": "Unhealthy",
                "message": "Readiness probe failed: connection refused",
            },
            {
                "type": "Warning",
                "reason": "Unhealthy",
                "message": "Liveness probe failed: timeout",
            },
        ]
    }

    result = analyzer.analyze(data)

    assert result["status"] == "ANALYZED"
    assert result["investigation_required"] is True
    assert result["confirmed_restart_triggers"] == []
    assert [s["type"] for s in result["observed_signals"]] == [
        "READINESS_PROBE_FAILURE",
        "LIVENESS_PROBE_FAILURE",
    ]
    assert result["observed_signals"][0]["evidence_count"] == 1
    assert result["underlying_root_causes"][0]["cause"] == "ROOT_CAUSE_UNDETERMINED"
    assert result["underlying_root_causes"][0]["investigation_required"] is True
    assert (
        "Review readiness probe configuration and application dependencies."
        in result["recommendations"]
    )
    assert (
        "Review liveness probe thresholds, timeouts, application responsiveness and resource pressure."
        in result["recommendations"]
    )


def test_liveness_probe_failure_with_restart_correlation():
    analyzer = RootCauseAnalyzer()

    data = {
        "diagnosis": {
            "containers": [
                {"name": "backend", "restart_count": 8, "ready": False}
            ]
        },
        "events": [
            {
                "type": "Warning",
                "reason": "Unhealthy",
                "message": "Liveness probe exceeded 2-second timeout",
            },
            {
                "type": "Normal",
                "reason": "Killing",
                "message": "Container backend failed liveness probe, will be restarted",
            },
        ],
    }

    result = analyzer.analyze(data)

    assert result["investigation_required"] is True
    assert len(result["confirmed_restart_triggers"]) == 1
    trigger = result["confirmed_restart_triggers"][0]
    assert trigger["trigger"] == "LIVENESS_PROBE_FAILURE"
    assert trigger["confidence"] == "HIGH"
    assert trigger["evidence"][0]["reason"] == "Killing"

    signal_types = [s["type"] for s in result["observed_signals"]]
    assert "CONTAINER_RESTARTS" in signal_types
    assert "LIVENESS_PROBE_FAILURE" in signal_types
    assert result["underlying_root_causes"][0]["cause"] == "ROOT_CAUSE_UNDETERMINED"


def test_generic_probe_and_startup_restart_and_infra_warnings():
    analyzer = RootCauseAnalyzer()

    data = {
        "events": [
            {
                "type": "Warning",
                "reason": "Unhealthy",
                "message": "HTTP probe failed with statuscode: 500",
            },
            {
                "type": "Normal",
                "reason": "Killing",
                "message": "Container backend failed startup probe, will be restarted",
            },
            {
                "type": "Warning",
                "reason": "FailedToUpdateEndpoint",
                "message": "Unauthorized to update endpoints",
            },
        ],
        "resource_analysis": {
            "findings": [
                {"container": "backend", "issue": "HIGH_CPU_USAGE", "value": "700m"}
            ]
        },
        "errors": [{"operation": "get_pod_logs", "message": "timeout"}],
    }

    result = analyzer.analyze(data)

    assert [t["trigger"] for t in result["confirmed_restart_triggers"]] == [
        "STARTUP_PROBE_FAILURE"
    ]
    signal_types = [s["type"] for s in result["observed_signals"]]
    assert "HEALTH_PROBE_FAILURE" in signal_types
    assert "HIGH_CPU_USAGE" in signal_types
    cpu_signal = next(s for s in result["observed_signals"] if s["type"] == "HIGH_CPU_USAGE")
    assert "700m" in cpu_signal["message"]
    assert [w["type"] for w in result["infrastructure_warnings"]] == [
        "KUBERNETES_INFRASTRUCTURE_WARNING",
        "DIAGNOSTIC_COLLECTION_ERROR",
    ]
    assert (
        "Review startup, liveness and readiness probe configuration and application response times."
        in result["recommendations"]
    )


def test_memory_exhaustion_root_cause():
    analyzer = RootCauseAnalyzer()

    data = {
        "analysis": {
            "findings": [
                {
                    "issue": "OOM_KILLED",
                    "message": "Container exceeded memory limit",
                }
            ]
        }
    }

    result = analyzer.analyze(data)

    assert result["status"] == "ANALYZED"
    assert result["root_cause_count"] == 1
    assert result["root_causes"][0]["cause"] == "MEMORY_EXHAUSTION"
    assert result["root_causes"][0]["confidence"] == "HIGH"
    assert result["root_causes"][0]["evidence"] == ["Container exceeded memory limit"]
    assert result["root_causes"][0]["investigation_required"] is True
    assert (
        "Review container memory limits and application memory usage."
        in result["recommendations"]
    )


def test_undetermined_root_cause():
    analyzer = RootCauseAnalyzer()

    data = {
        "diagnosis": {
            "containers": [
                {"name": "backend", "restart_count": 2, "exit_code": 0}
            ]
        },
        "analysis": {"findings": []},
        "events": [],
    }

    result = analyzer.analyze(data)

    assert result["status"] == "ANALYZED"
    assert result["root_cause_count"] == 1
    assert result["root_causes"][0]["cause"] == "ROOT_CAUSE_UNDETERMINED"
    assert result["root_causes"][0]["confidence"] == "LOW"
    assert result["root_causes"][0]["evidence"] == [
        "Available evidence does not establish the underlying failure."
    ]
    assert result["root_causes"][0]["investigation_required"] is True
    assert result["recommendations"] == []


def test_healthy_undetermined_does_not_require_investigation():
    analyzer = RootCauseAnalyzer()

    data = {
        "diagnosis": {
            "containers": [
                {"name": "backend", "restart_count": 0, "ready": True}
            ]
        },
        "analysis": {"findings": []},
        "events": [],
    }

    result = analyzer.analyze(data)

    assert result["root_causes"][0]["cause"] == "ROOT_CAUSE_UNDETERMINED"
    assert result["root_causes"][0]["investigation_required"] is False
    assert result["investigation_required"] is False


def test_multiple_root_causes_and_deduplicated_recommendations():
    analyzer = RootCauseAnalyzer()

    data = {
        "diagnosis": {
            "containers": [
                {"name": "api", "restart_count": 6, "exit_code": 137},
                {"name": "worker", "restart_count": 7, "exit_code": 1},
            ]
        },
        "events": [
            {"reason": "Unhealthy", "message": "Liveness probe failed"}
        ],
        "analysis": {
            "findings": [
                {"issue": "OOM_KILLED", "message": "OOMKilled detected"}
            ]
        },
    }

    result = analyzer.analyze(data)

    causes = [item["cause"] for item in result["root_causes"]]
    assert causes == ["MEMORY_EXHAUSTION"]
    assert result["root_cause_count"] == 1
    assert any(s["type"] == "NONZERO_EXIT" for s in result["observed_signals"])
    assert any(s["type"] == "LIVENESS_PROBE_FAILURE" for s in result["observed_signals"])
    assert len(result["recommendations"]) == 3


def test_crash_from_last_termination_and_rules_oom_code():
    analyzer = RootCauseAnalyzer()

    data = {
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "ready": False,
                    "restart_count": 5,
                    "state": "Waiting",
                    "reason": "CrashLoopBackOff",
                    "last_termination": {
                        "reason": "OOMKilled",
                        "exit_code": 137,
                    },
                }
            ]
        },
        "analysis": {
            "findings": [
                {
                    "code": "CONTAINER_OOM_KILLED",
                    "severity": "critical",
                    "message": "Container backend was terminated due to an out-of-memory event.",
                }
            ]
        },
        "events": [
            {"type": "Normal", "reason": "Scheduled", "message": None}
        ],
    }

    result = analyzer.analyze(data)

    causes = [item["cause"] for item in result["root_causes"]]
    assert causes == ["MEMORY_EXHAUSTION"]
    assert any("out-of-memory" in item for item in result["root_causes"][0]["evidence"])
