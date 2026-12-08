
from app.incident_classifier import IncidentClassifier

def test_pod_failure():
    engine = IncidentClassifier()

    data = {
        "pod": "test-pod",
        "pod_details": {"status": "Failed"}
    }

    result = engine.classify(data)

    assert "POD_FAILURE" in result["categories"]

def test_container_restart():
    engine = IncidentClassifier()

    data = {
        "pod": "test-pod",
        "diagnosis": {
            "containers": [
                {"name": "backend", "restart_count": 5}
            ]
        }
    }

    result = engine.classify(data)

    assert "CONTAINER_RESTART" in result["categories"]

def test_probe_failure():
    engine = IncidentClassifier()

    data = {
        "pod": "test-pod",
        "events": [
            {
                "type": "Warning",
                "message": "Liveness probe failed"
            }
        ]
    }

    result = engine.classify(data)

    assert "PROBE_FAILURE" in result["categories"]

def test_healthy_pod():
    engine = IncidentClassifier()

    data = {
        "pod": "test-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {"containers": []},
        "events": [],
        "resource_analysis": {"findings": []}
    }

    result = engine.classify(data)

    assert result["categories"] == ["HEALTHY"]