
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


@patch("app.main.tools.list_pods")
def test_list_pods_api(mock_list_pods):
    mock_list_pods.return_value = [
        {"name": "backend-pod", "status": "Running"}
    ]

    response = client.get("/api/k8s/pods")

    assert response.status_code == 200
    mock_list_pods.assert_called_once()


@patch("app.main.tools.get_pod")
def test_get_pod_api(mock_get_pod):
    mock_get_pod.return_value = {
        "name": "backend-pod",
        "phase": "Running",
    }

    response = client.get("/api/k8s/pods/backend-pod")

    assert response.status_code == 200
    mock_get_pod.assert_called_once_with("backend-pod")


@patch("app.main.diagnostics.diagnose_pod")
def test_full_diagnosis_api(mock_diagnose):
    mock_diagnose.return_value = {
        "pod": "backend-pod",
        "pod_details": {"phase": "Running"},
        "diagnosis": {"issues": []},
        "logs": "Application started",
        "events": [],
        "errors": [],
        "analysis": {
            "overall_status": "healthy",
            "finding_count": 0,
            "findings": [],
        },
    }

    response = client.get(
        "/api/k8s/pods/backend-pod/full-diagnosis"
    )

    assert response.status_code == 200
    assert response.json()["pod"] == "backend-pod"
    mock_diagnose.assert_called_once_with("backend-pod")


@patch("app.main.tools.get_pod_metrics")
def test_pod_metrics_api(mock_get_pod_metrics):
    mock_get_pod_metrics.return_value = {
        "pod": "backend-pod",
        "containers": [
            {"name": "backend", "cpu": "15m", "memory": "48Mi"}
        ],
    }

    response = client.get("/api/k8s/pods/backend-pod/metrics")

    assert response.status_code == 200
    assert response.json() == mock_get_pod_metrics.return_value
    mock_get_pod_metrics.assert_called_once_with("backend-pod")


@patch("app.main.get_k8s_client")
def test_legacy_get_pods_api(mock_get_k8s_client):
    from types import SimpleNamespace

    mock_v1 = mock_get_k8s_client.return_value
    mock_v1.list_namespaced_pod.return_value = SimpleNamespace(
        items=[
            SimpleNamespace(
                metadata=SimpleNamespace(name="backend-pod"),
                status=SimpleNamespace(phase="Running"),
            )
        ]
    )

    response = client.get("/k8s/pods")

    assert response.status_code == 200
    assert response.json() == {
        "pods": [{"name": "backend-pod", "status": "Running"}]
    }
    mock_v1.list_namespaced_pod.assert_called_once_with(
        namespace="k8s-ai-platform"
    )
