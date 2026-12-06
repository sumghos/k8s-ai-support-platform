
from app.severity_engine import SeverityEngine


def test_critical_pod():
    engine = SeverityEngine()

    data = {
        "pod_details": {"status": "Failed"},
        "diagnosis": {"containers": []}
    }

    result = engine.classify(data)

    assert result["severity"] == "CRITICAL"


def test_high_restart_count():
    engine = SeverityEngine()

    data = {
        "pod_details": {"status": "Running"},
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "state": "Running",
                    "restart_count": 5
                }
            ]
        }
    }

    result = engine.classify(data)

    assert result["severity"] == "HIGH"


def test_medium_memory_usage():
    engine = SeverityEngine()

    data = {
        "pod_details": {"status": "Running"},
        "diagnosis": {"containers": []},
        "resource_analysis": {
            "findings": [
                {"issue": "HIGH_MEMORY_USAGE"}
            ]
        }
    }

    result = engine.classify(data)

    assert result["severity"] == "MEDIUM"


def test_healthy_pod():
    engine = SeverityEngine()

    data = {
        "pod_details": {"status": "Running"},
        "diagnosis": {"containers": []},
        "resource_analysis": {"findings": []}
    }

    result = engine.classify(data)

    assert result["severity"] == "INFO"
