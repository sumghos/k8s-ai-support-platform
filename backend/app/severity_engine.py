
class SeverityEngine:

    SEVERITY_LEVELS = {
        "INFO": 0,
        "LOW": 1,
        "MEDIUM": 2,
        "HIGH": 3,
        "CRITICAL": 4,
    }

    def classify(self, diagnostic_data: dict) -> dict:

        severity = "INFO"
        reasons = []

        pod_details = diagnostic_data.get("pod_details") or {}
        diagnosis = diagnostic_data.get("diagnosis") or {}
        analysis = diagnostic_data.get("analysis") or {}
        resource_analysis = diagnostic_data.get("resource_analysis") or {}
        events = diagnostic_data.get("events") or []

        def update_severity(level, reason):
            nonlocal severity

            if self.SEVERITY_LEVELS[level] > self.SEVERITY_LEVELS[severity]:
                severity = level

            if reason not in reasons:
                reasons.append(reason)

        # 1. Pod conditions
        pod_status = pod_details.get("status", "Unknown")

        if pod_status in ["Failed", "CrashLoopBackOff"]:
            update_severity(
                "CRITICAL",
                f"Pod status is {pod_status}"
            )

        # 2. Container conditions
        for container in diagnosis.get("containers", []):

            name = container.get("name", "Unknown")
            state = container.get("state")
            restart_count = container.get("restart_count", 0)

            if state == "Waiting":
                update_severity(
                    "CRITICAL",
                    f"Container {name} is waiting"
                )

            if restart_count >= 5:
                update_severity(
                    "HIGH",
                    f"Container {name} restarted {restart_count} times"
                )

        # 3. Diagnostic findings
        for finding in analysis.get("findings", []):

            finding_severity = finding.get("severity", "").upper()
            message = finding.get("message", "Diagnostic issue detected")

            if finding_severity in self.SEVERITY_LEVELS:
                update_severity(finding_severity, message)

        # 4. Kubernetes warning events
        for event in events:

            if event.get("type") == "Warning":

                reason = event.get("reason", "Unknown")
                message = event.get("message", "Kubernetes warning event")

                # Warning events are treated as MEDIUM by default.
                # More serious conditions can be classified by
                # diagnostic findings above.
                update_severity(
                    "MEDIUM",
                    f"Kubernetes warning: {reason} - {message}"
                )

        # 5. Resource conditions
        for finding in resource_analysis.get("findings", []):

            issue = finding.get("issue")

            if issue == "HIGH_MEMORY_USAGE":
                update_severity(
                    "MEDIUM",
                    "High memory usage detected"
                )

            elif issue == "HIGH_CPU_USAGE":
                update_severity(
                    "LOW",
                    "High CPU usage detected"
                )

        return {
            "severity": severity,
            "reason_count": len(reasons),
            "reasons": reasons
        }