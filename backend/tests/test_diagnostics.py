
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


def test_rules_with_k8s_service_output_shape():
    rules = DiagnosticRules()

    pod_details = {"name": "backend-pod", "status": "Running"}
    diagnosis = {
        "pod": "backend-pod",
        "phase": "Running",
        "containers": [
            {
                "name": "backend",
                "ready": False,
                "restart_count": 4,
                "state": "Waiting",
                "reason": "CrashLoopBackOff",
            }
        ],
        "issues": [],
    }

    result = rules.analyze(
        pod_name="backend-pod",
        pod_details=pod_details,
        diagnosis=diagnosis,
        events=[],
    )

    codes = {finding["code"] for finding in result["findings"]}
    assert "CONTAINER_CRASH_LOOP" in codes
    assert "CONTAINER_RESTARTS" in codes
    assert result["overall_status"] == "critical"


def test_orchestrator_filters_events_and_preserves_schema():
    from unittest.mock import patch
    from app.diagnostics import DiagnosticOrchestrator

    with patch("app.k8s_service.config.load_kube_config"), \
         patch("app.k8s_service.client.CoreV1Api"), \
         patch("app.k8s_service.client.AppsV1Api"), \
         patch("app.k8s_service.client.CustomObjectsApi"):
        orchestrator = DiagnosticOrchestrator()

    with patch.object(orchestrator.tools, "get_pod", side_effect=RuntimeError("not found")):
        early = orchestrator.diagnose_pod("missing-pod")

    assert set([
        "summary",
        "severity",
        "incident",
        "incident_timeline",
        "root_cause_analysis",
        "incident_assessment",
        "analysis",
        "errors",
    ]).issubset(early.keys())
    assert early["summary"] is None
    assert early["severity"] is None
    assert early["incident"] is None
    assert early["incident_timeline"] is None
    assert early["root_cause_analysis"] is None
    assert early["incident_assessment"] is None

    with patch.object(orchestrator.tools, "get_pod", return_value={"name": "target-pod", "status": "Running"}), \
         patch.object(orchestrator.tools, "diagnose_pod", return_value={"containers": []}), \
         patch.object(orchestrator.tools, "get_pod_logs", return_value="ok"), \
         patch.object(
             orchestrator.tools,
             "list_events",
             return_value=[
                 {"type": "Warning", "reason": "Unhealthy", "message": "probe failed", "object": "other-pod"},
                 {"type": "Normal", "reason": "Started", "message": "Started container", "object": "target-pod"},
             ],
         ), \
         patch.object(orchestrator.tools, "get_pod_metrics", return_value={"pod": "target-pod", "containers": []}):
        full = orchestrator.diagnose_pod("target-pod")

    assert len(full["events"]) == 1
    assert full["events"][0]["object"] == "target-pod"
    assert full["incident"]["categories"] == ["HEALTHY"]
    assert full["severity"]["severity"] == "INFO"
    assert full["incident_timeline"]["status"] == "BUILT"
    assert full["root_cause_analysis"]["root_causes"][0]["cause"] == "ROOT_CAUSE_UNDETERMINED"
    assert full["incident_assessment"]["severity"] == "LOW"
    assert full["incident_assessment"]["availability_status"] == "HEALTHY"


def test_orchestrator_root_cause_analysis_integration_and_error_logging():
    from unittest.mock import patch
    from app.diagnostics import DiagnosticOrchestrator

    with patch("app.k8s_service.config.load_kube_config"), \
         patch("app.k8s_service.client.CoreV1Api"), \
         patch("app.k8s_service.client.AppsV1Api"), \
         patch("app.k8s_service.client.CustomObjectsApi"):
        orchestrator = DiagnosticOrchestrator()

    diagnosis = {
        "pod": "oom-pod",
        "phase": "Running",
        "containers": [
            {
                "name": "backend",
                "ready": False,
                "restart_count": 6,
                "state": "Waiting",
                "reason": "CrashLoopBackOff",
                "last_termination": {"reason": "OOMKilled", "exit_code": 137},
            }
        ],
    }

    with patch.object(orchestrator.tools, "get_pod", return_value={"name": "oom-pod", "status": "Running"}), \
         patch.object(orchestrator.tools, "diagnose_pod", return_value=diagnosis), \
         patch.object(orchestrator.tools, "get_pod_logs", return_value="oom"), \
         patch.object(orchestrator.tools, "list_events", return_value=[]), \
         patch.object(orchestrator.tools, "get_pod_metrics", return_value={"pod": "oom-pod", "containers": []}):
        full = orchestrator.diagnose_pod("oom-pod")

    causes = [c["cause"] for c in full["root_cause_analysis"]["root_causes"]]
    assert causes == ["MEMORY_EXHAUSTION"]
    assert full["incident_timeline"]["latest_termination"]["reason"] == "OOMKilled"
    assert full["incident_assessment"]["severity"] == "CRITICAL"
    assert full["incident_assessment"]["workload_impact"]["level"] == "SEVERE"

    with patch.object(orchestrator.tools, "get_pod", return_value={"name": "err-pod", "status": "Running"}), \
         patch.object(orchestrator.tools, "diagnose_pod", return_value={"containers": []}), \
         patch.object(orchestrator.tools, "get_pod_logs", return_value="ok"), \
         patch.object(orchestrator.tools, "list_events", return_value=[]), \
         patch.object(orchestrator.tools, "get_pod_metrics", return_value={"pod": "err-pod", "containers": []}), \
         patch.object(orchestrator.root_cause_analyzer, "analyze", side_effect=RuntimeError("rca boom")), \
         patch("app.diagnostics.logger") as mock_logger:
        errored = orchestrator.diagnose_pod("err-pod")

    assert any(e["operation"] == "root_cause_analysis" for e in errored["errors"])
    mock_logger.info.assert_any_call(
        "Diagnosis completed for pod: %s | Errors: %d",
        "err-pod",
        1,
    )
