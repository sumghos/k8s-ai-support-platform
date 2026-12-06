
from unittest.mock import patch, MagicMock

from app.k8s_service import KubernetesService, NAMESPACE


@patch("app.k8s_service.client.CoreV1Api")
@patch("app.k8s_service.client.AppsV1Api")
@patch("app.k8s_service.config.load_kube_config")
def test_kubernetes_service_initialization(
    mock_config,
    mock_apps_api,
    mock_core_api
):
    service = KubernetesService()

    mock_config.assert_called_once()
    mock_core_api.assert_called_once()
    mock_apps_api.assert_called_once()

    assert service.core_api is not None
    assert service.apps_api is not None


@patch("app.k8s_service.client.AppsV1Api")
@patch("app.k8s_service.client.CoreV1Api")
@patch("app.k8s_service.config.load_kube_config")
def test_list_pods_calls_kubernetes_api(
    mock_config,
    mock_core_api,
    mock_apps_api
):
    service = KubernetesService()

    mock_pod = MagicMock()
    mock_pod.metadata.name = "backend-123"
    mock_pod.status.phase = "Running"
    mock_pod.spec.node_name = "minikube"

    mock_pods = MagicMock()
    mock_pods.items = [mock_pod]
    service.core_api.list_namespaced_pod.return_value = mock_pods

    result = service.list_pods()

    service.core_api.list_namespaced_pod.assert_called_once_with(
        namespace=NAMESPACE
    )
    assert result == [
        {"name": "backend-123", "status": "Running", "node": "minikube"}
    ]


@patch("app.k8s_service.client.CustomObjectsApi")
@patch("app.k8s_service.client.AppsV1Api")
@patch("app.k8s_service.client.CoreV1Api")
@patch("app.k8s_service.config.load_kube_config")
def test_get_pod_metrics_calls_custom_objects_api(
    mock_config,
    mock_core_api,
    mock_apps_api,
    mock_custom_api,
):
    service = KubernetesService()
    service.custom_api.get_namespaced_custom_object.return_value = {
        "containers": [
            {
                "name": "backend",
                "usage": {"cpu": "25m", "memory": "64Mi"},
            }
        ]
    }

    result = service.get_pod_metrics("backend-123")

    service.custom_api.get_namespaced_custom_object.assert_called_once_with(
        group="metrics.k8s.io",
        version="v1beta1",
        namespace=NAMESPACE,
        plural="pods",
        name="backend-123",
    )
    assert result == {
        "pod": "backend-123",
        "containers": [
            {"name": "backend", "cpu": "25m", "memory": "64Mi"}
        ],
    }
