
class IncidentClassifier:

    def classify(self, diagnostic_data: dict) -> dict:

        categories = []

        pod_details = diagnostic_data.get("pod_details") or {}
        diagnosis = diagnostic_data.get("diagnosis") or {}
        resource_analysis = diagnostic_data.get("resource_analysis") or {}
        events = diagnostic_data.get("events") or []

        # 1. Pod failure
        if pod_details.get("status") == "Failed":
            categories.append("POD_FAILURE")

        # 2. Container restart
        for container in diagnosis.get("containers", []):

            if container.get("restart_count", 0) > 0:
                categories.append("CONTAINER_RESTART")
                break

        # 3. Probe failures
        for event in events:

            message = event.get("message", "").lower()

            if "probe failed" in message:
                categories.append("PROBE_FAILURE")
                break

        # 4. Resource issues
        if resource_analysis.get("findings"):
            categories.append("RESOURCE_ISSUE")

        # 5. Kubernetes warning events
        if any(event.get("type") == "Warning" for event in events):
            categories.append("KUBERNETES_EVENT")

        # Remove duplicate categories
        categories = list(dict.fromkeys(categories))

        if not categories:
            categories.append("HEALTHY")

        return {
            "pod": diagnostic_data.get("pod"),
            "categories": categories,
            "category_count": len(categories)
        }
