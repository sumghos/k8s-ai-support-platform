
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


@patch("app.k8s_service.client.CustomObjectsApi")
@patch("app.k8s_service.client.AppsV1Api")
@patch("app.k8s_service.client.CoreV1Api")
@patch("app.k8s_service.config.load_kube_config")
def test_diagnose_pod_and_list_events_serialize_timestamps(
    mock_config,
    mock_core_api,
    mock_apps_api,
    mock_custom_api,
):
    from datetime import datetime, timezone

    service = KubernetesService()

    mock_container = MagicMock()
    mock_container.name = "backend"
    mock_container.ready = False
    mock_container.restart_count = 2
    mock_container.state.waiting.reason = "CrashLoopBackOff"
    mock_container.state.waiting.message = "back-off"
    mock_container.last_state.terminated.reason = "Error"
    mock_container.last_state.terminated.exit_code = 255
    mock_container.last_state.terminated.started_at = datetime(
        2026, 12, 27, 10, 0, 0, tzinfo=timezone.utc
    )
    mock_container.last_state.terminated.finished_at = datetime(
        2026, 12, 27, 10, 5, 0, tzinfo=timezone.utc
    )

    mock_pod = MagicMock()
    mock_pod.metadata.name = "backend-123"
    mock_pod.status.phase = "Running"
    mock_pod.spec.node_name = "minikube"
    mock_pod.status.pod_ip = "10.0.0.2"
    mock_pod.status.container_statuses = [mock_container]
    service.core_api.read_namespaced_pod.return_value = mock_pod

    diag = service.diagnose_pod("backend-123")
    last_term = diag["containers"][0]["last_termination"]
    assert last_term["exit_code"] == 255
    assert last_term["started_at"] == "2026-12-27T10:00:00+00:00"
    assert last_term["finished_at"] == "2026-12-27T10:05:00+00:00"

    mock_event = MagicMock()
    mock_event.type = "Warning"
    mock_event.reason = "Unhealthy"
    mock_event.message = "Liveness probe failed"
    mock_event.involved_object.name = "backend-123"
    mock_event.last_timestamp = None
    mock_event.event_time = datetime(2026, 12, 27, 10, 4, 0, tzinfo=timezone.utc)
    mock_event.first_timestamp = None
    service.core_api.list_namespaced_event.return_value = MagicMock(items=[mock_event])

    events = service.list_events()
    assert events[0]["last_timestamp"] == "2026-12-27T10:04:00+00:00"
    assert events[0]["event_time"] == "2026-12-27T10:04:00+00:00"
