
class DiagnosticRules:

    def analyze(self, pod_name, pod_details, diagnosis=None, events=None):
        findings = []

        pod_details = pod_details or {}
        diagnosis = diagnosis or {}
        events = events or []

        def add_finding(code, severity, message, evidence, recommendation):
            findings.append({
                "code": code,
                "severity": severity,
                "message": message,
                "evidence": evidence,
                "recommendation": recommendation,
            })

        # 1. Check pod phase
        phase = (
            pod_details.get("phase")
            or pod_details.get("status")
            or diagnosis.get("phase")
        )

        if phase == "Pending":
            add_finding(
                "POD_PENDING",
                "warning",
                f"Pod {pod_name} is pending.",
                f"Pod phase: {phase}",
                "Check scheduling events, resource requests, and node availability."
            )

        elif phase == "Failed":
            add_finding(
                "POD_FAILED",
                "critical",
                f"Pod {pod_name} has failed.",
                f"Pod phase: {phase}",
                "Inspect pod events and container logs to identify the failure."
            )

        # 2. Check container health
        containers = (
            diagnosis.get("containers")
            or pod_details.get("containers")
            or []
        )

        for container in containers:
            name = container.get("name", "unknown")
            ready = container.get("ready", True)
            restart_count = container.get("restart_count", 0)
            state = (container.get("state") or "").lower()

            # Check waiting state
            if state == "waiting":
                reason = container.get("reason")

                if reason == "CrashLoopBackOff":
                    add_finding(
                        "CONTAINER_CRASH_LOOP",
                        "critical",
                        f"Container {name} is in CrashLoopBackOff.",
                        f"Waiting reason: {reason}",
                        "Inspect container logs and application startup configuration."
                    )

                elif reason == "ImagePullBackOff":
                    add_finding(
                        "IMAGE_PULL_BACKOFF",
                        "warning",
                        f"Container {name} cannot pull its image.",
                        f"Waiting reason: {reason}",
                        "Verify image name, tag, registry access, and image pull secrets."
                    )

            # Check restart count
            if restart_count > 3:
                add_finding(
                    "CONTAINER_RESTARTS",
                    "warning",
                    f"Container {name} has restarted repeatedly.",
                    f"Restart count: {restart_count}",
                    "Inspect container logs and previous termination details."
                )

            # Check readiness
            if not ready and state != "waiting":
                add_finding(
                    "CONTAINER_NOT_READY",
                    "warning",
                    f"Container {name} is not ready.",
                    f"Container ready status: {ready}",
                    "Check readiness probes and application health."
                )

            # Check previous container termination
            last_termination = container.get("last_termination") or {}

            last_reason = last_termination.get("reason")
            exit_code = last_termination.get("exit_code")

            if last_reason == "OOMKilled":
                add_finding(
                    "CONTAINER_OOM_KILLED",
                    "critical",
                    f"Container {name} was terminated due to an out-of-memory event.",
                    f"Last termination reason: {last_reason}",
                    "Inspect memory usage, container memory limits, and application memory consumption."
                )

            elif exit_code is not None and exit_code != 0:
                add_finding(
                    "CONTAINER_NONZERO_EXIT",
                    "warning",
                    f"Container {name} terminated with a non-zero exit code.",
                    f"Last exit code: {exit_code}; reason: {last_reason}",
                    "Inspect previous container logs and application errors."
                )

        # 3. Check warning events
        for event in events:
            if isinstance(event, dict):
                event_type = event.get("type")
                reason = event.get("reason", "Unknown")
                message = event.get("message", "")

            else:
                event_type = getattr(event, "type", None)
                reason = getattr(event, "reason", "Unknown")
                message = getattr(event, "message", "")

            if event_type == "Warning":
                add_finding(
                    "KUBERNETES_WARNING_EVENT",
                    "warning",
                    f"Kubernetes warning event: {reason}",
                    message,
                    "Inspect the event details and resolve the underlying Kubernetes issue."
                )

        # 4. Determine overall status
        if any(f["severity"] == "critical" for f in findings):
            overall_status = "critical"

        elif findings:
            overall_status = "warning"

        else:
            overall_status = "healthy"

        return {
            "pod": pod_name,
            "overall_status": overall_status,
            "finding_count": len(findings),
            "findings": findings,
        }
