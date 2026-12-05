
from app.diagnostic_rules import DiagnosticRules


def test_healthy_pod():
    rules = DiagnosticRules()

    pod_details = {
        "phase": "Running",
        "containers": [
            {
                "name": "backend",
                "ready": True,
                "restart_count": 0,
                "state": "running",
            }
        ],
    }

    result = rules.analyze(
        pod_name="backend-pod",
        pod_details=pod_details,
        diagnosis={"issues": []},
        events=[],
    )

    assert result["finding_count"] == 0


def test_crash_loop_backoff():
    rules = DiagnosticRules()

    pod_details = {
        "phase": "Running",
        "containers": [
            {
                "name": "backend",
                "ready": False,
                "restart_count": 5,
                "state": "waiting",
                "reason": "CrashLoopBackOff",
            }
        ],
    }

    result = rules.analyze(
        pod_name="backend-pod",
        pod_details=pod_details,
        diagnosis={"issues": []},
        events=[],
    )

    assert result["finding_count"] > 0


def test_oom_killed():
    rules = DiagnosticRules()

    pod_details = {
        "phase": "Running",
        "containers": [
            {
                "name": "backend",
                "ready": False,
                "restart_count": 2,
                "state": "running",
                "last_termination": {
                    "reason": "OOMKilled",
                    "exit_code": 137,
                },
            }
        ],
    }

    result = rules.analyze(
        pod_name="backend-pod",
        pod_details=pod_details,
        diagnosis={"issues": []},
        events=[],
    )

    assert any(
        finding["code"] == "CONTAINER_OOM_KILLED"
        for finding in result["findings"]
    )
