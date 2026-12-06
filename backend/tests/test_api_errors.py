
from unittest.mock import patch

from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.main import app
from kubernetes.client.exceptions import ApiException

client = TestClient(app)


@patch("app.main.tools.get_pod")
def test_pod_not_found(mock_get_pod):
    mock_get_pod.side_effect = HTTPException(
        status_code=404,
        detail="Pod not found",
    )

    response = client.get("/api/k8s/pods/unknown-pod")

    assert response.status_code == 404
    assert response.json()["detail"] == "Pod not found"

@patch("app.main.tools.get_pod")
def test_kubernetes_api_failure(mock_get_pod):
    mock_get_pod.side_effect = ApiException(
        status=500,
        reason="Internal Kubernetes API error",
    )

    response = client.get("/api/k8s/pods/backend-pod")

    assert response.status_code == 500

@patch("app.main.diagnostics.diagnose_pod")
def test_diagnostic_failure(mock_diagnose):
    mock_diagnose.side_effect = Exception(
        "Diagnostic engine failure"
    )

    response = client.get(
        "/api/k8s/pods/backend-pod/full-diagnosis"
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Failed to generate pod diagnosis"
    )

    mock_diagnose.assert_called_once_with("backend-pod")


@patch("app.main.tools.get_pod_metrics")
def test_pod_metrics_not_found(mock_get_pod_metrics):
    mock_get_pod_metrics.side_effect = ApiException(
        status=404,
        reason="Not Found",
    )

    response = client.get("/api/k8s/pods/unknown-pod/metrics")

    assert response.status_code == 404
    assert response.json()["detail"] == "Not Found"
