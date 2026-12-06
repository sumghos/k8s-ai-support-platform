
class ResourceAnalyzer:

    def __init__(self):
        self.cpu_threshold = 500  # millicores
        self.memory_threshold = 512  # MiB

    def analyze(self, pod_metrics: dict):

        findings = []
        recommendations = []

        for container in pod_metrics.get("containers", []):

            name = container.get("name")
            cpu = container.get("cpu", "0")
            memory = container.get("memory", "0")

            # Convert CPU to millicores
            cpu_value = self._parse_cpu(cpu)

            # Convert memory to MiB
            memory_value = self._parse_memory(memory)

            if cpu_value > self.cpu_threshold:
                findings.append({
                    "container": name,
                    "issue": "HIGH_CPU_USAGE",
                    "value": cpu,
                })

                recommendations.append(
                    f"Investigate CPU consumption in container {name}"
                )

            if memory_value > self.memory_threshold:
                findings.append({
                    "container": name,
                    "issue": "HIGH_MEMORY_USAGE",
                    "value": memory,
                })

                recommendations.append(
                    f"Review memory consumption in container {name}"
                )

        return {
            "pod": pod_metrics.get("pod"),
            "finding_count": len(findings),
            "findings": findings,
            "recommendations": recommendations,
        }

    @staticmethod
    def _parse_cpu(value: str) -> float:
        if value.endswith("n"):
            return float(value[:-1]) / 1_000_000

        if value.endswith("u"):
            return float(value[:-1]) / 1_000

        if value.endswith("m"):
            return float(value[:-1])

        return float(value) * 1000

    @staticmethod
    def _parse_memory(value: str) -> float:
        if value.endswith("Ki"):
            return float(value[:-2]) / 1024

        if value.endswith("Mi"):
            return float(value[:-2])

        if value.endswith("Gi"):
            return float(value[:-2]) * 1024

        if value.endswith("Ti"):
            return float(value[:-2]) * 1024 * 1024

        if value.endswith("K"):
            return float(value[:-1]) / 1024

        if value.endswith("M"):
            return float(value[:-1])

        if value.endswith("G"):
            return float(value[:-1]) * 1024

        return float(value) / (1024 * 1024)

