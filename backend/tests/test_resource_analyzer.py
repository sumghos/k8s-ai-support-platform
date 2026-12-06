
from app.resource_analyzer import ResourceAnalyzer


def test_high_cpu_usage():
    analyzer = ResourceAnalyzer()

    metrics = {
        "pod": "backend-pod",
        "containers": [
            {
                "name": "backend",
                "cpu": "600m",
                "memory": "100Mi",
            }
        ],
    }

    result = analyzer.analyze(metrics)

    assert result["finding_count"] == 1
    assert result["findings"][0]["issue"] == "HIGH_CPU_USAGE"


def test_high_memory_usage():
    analyzer = ResourceAnalyzer()

    metrics = {
        "pod": "backend-pod",
        "containers": [
            {
                "name": "backend",
                "cpu": "100m",
                "memory": "600Mi",
            }
        ],
    }

    result = analyzer.analyze(metrics)

    assert result["finding_count"] == 1
    assert result["findings"][0]["issue"] == "HIGH_MEMORY_USAGE"


def test_healthy_resource_usage():
    analyzer = ResourceAnalyzer()

    metrics = {
        "pod": "backend-pod",
        "containers": [
            {
                "name": "backend",
                "cpu": "100m",
                "memory": "128Mi",
            }
        ],
    }

    result = analyzer.analyze(metrics)

    assert result["finding_count"] == 0
