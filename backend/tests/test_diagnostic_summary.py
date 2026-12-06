
from app.diagnostic_summary import DiagnosticSummary


def test_healthy_pod_summary():
    summary = DiagnosticSummary()

    data = {
        "pod": "backend-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {"containers": []},
        "analysis": {"findings": []},
        "resource_analysis": {"findings": []},
        "events": [],
        "errors": []
    }

    result = summary.generate(data)

    assert result["overall_status"] == "HEALTHY"
    assert result["finding_count"] == 0


def test_pod_with_restarts():
    summary = DiagnosticSummary()

    data = {
        "pod": "backend-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "restart_count": 5
                }
            ]
        },
        "analysis": {"findings": []},
        "resource_analysis": {"findings": []},
        "events": [],
        "errors": []
    }

    result = summary.generate(data)

    assert result["overall_status"] == "WARNING"
    assert result["finding_count"] == 1


def test_partial_diagnosis():
    summary = DiagnosticSummary()

    data = {
        "pod": "backend-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {"containers": []},
        "analysis": {"findings": []},
        "resource_analysis": {"findings": []},
        "events": [],
        "errors": [{"operation": "get_pod_metrics"}]
    }

    result = summary.generate(data)

    assert result["overall_status"] == "PARTIAL"
    assert result["error_count"] == 1
