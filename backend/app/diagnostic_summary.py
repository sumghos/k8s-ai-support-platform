
class DiagnosticSummary:

    def generate(self, diagnostic_data: dict) -> dict:
        pod = diagnostic_data.get("pod")
        pod_details = diagnostic_data.get("pod_details") or {}
        diagnosis = diagnostic_data.get("diagnosis") or {}
        analysis = diagnostic_data.get("analysis") or {}
        resource_analysis = diagnostic_data.get("resource_analysis") or {}

        findings = []
        recommendations = []

        # 1. Pod status
        pod_status = pod_details.get("status", "Unknown")

        if pod_status != "Running":
            findings.append("Pod is not running")

        # 2. Container restart information
        for container in diagnosis.get("containers", []):
            restart_count = container.get("restart_count", 0)

            if restart_count > 0:
                findings.append(
                    f"Container {container.get('name')} restarted "
                    f"{restart_count} times"
                )
                recommendations.append(
                    f"Investigate previous failures of container "
                    f"{container.get('name')}"
                )

        # 3. Rule-based findings
        findings.extend(analysis.get("findings", []))

        # 4. Resource findings
        findings.extend(resource_analysis.get("findings", []))
        recommendations.extend(
            resource_analysis.get("recommendations", [])
        )

        # 5. Kubernetes events
        events = diagnostic_data.get("events") or []

        if events:
            recommendations.append(
                "Review Kubernetes events for additional warnings"
            )

        # 6. Errors
        errors = diagnostic_data.get("errors") or []

        if errors:
            recommendations.append(
                "Review diagnostic errors because some checks failed"
            )

        # 7. Overall status
        if errors:
            overall_status = "PARTIAL"
        elif findings:
            overall_status = "WARNING"
        else:
            overall_status = "HEALTHY"

        return {
            "pod": pod,
            "overall_status": overall_status,
            "pod_status": pod_status,
            "finding_count": len(findings),
            "findings": findings,
            "recommendations": recommendations,
            "event_count": len(events),
            "error_count": len(errors)
        }
