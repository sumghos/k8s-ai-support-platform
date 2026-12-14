
class RootCauseAnalyzer:
    """Correlate Kubernetes diagnostic evidence to identify likely root causes."""

    PROBE_CAUSES = {
        "liveness": "LIVENESS_PROBE_FAILURE",
        "readiness": "READINESS_PROBE_FAILURE",
        "startup": "STARTUP_PROBE_FAILURE",
    }

    PROBE_RECOMMENDATIONS = {
        "LIVENESS_PROBE_FAILURE": (
            "Review liveness probe thresholds, timeouts, "
            "application responsiveness and resource pressure."
        ),
        "READINESS_PROBE_FAILURE": (
            "Review readiness probe configuration and application dependencies."
        ),
        "STARTUP_PROBE_FAILURE": (
            "Review startup probe thresholds and application startup duration."
        ),
        "HEALTH_PROBE_FAILURE": (
            "Review startup, liveness and readiness probe configuration "
            "and application response times."
        ),
    }

    def analyze(self, diagnostic_data: dict) -> dict:
        diagnosis = diagnostic_data.get("diagnosis") or {}
        analysis = diagnostic_data.get("analysis") or {}
        resource_analysis = diagnostic_data.get("resource_analysis") or {}

        events = diagnostic_data.get("events") or []
        containers = diagnosis.get("containers") or []
        errors = diagnostic_data.get("errors") or []

        observed_signals = []
        confirmed_restart_triggers = []
        underlying_root_causes = []
        infrastructure_warnings = []
        recommendations = []

        # 1. Container restart and termination evidence
        for container in containers:
            restart_count = container.get("restart_count", 0)
            termination = container.get("last_termination") or {}

            exit_code = termination.get("exit_code")
            if exit_code is None:
                exit_code = container.get("exit_code")

            if restart_count > 0:
                observed_signals.append({
                    "type": "CONTAINER_RESTARTS",
                    "message": (
                        f"Container {container.get('name')} restarted "
                        f"{restart_count} times."
                    ),
                    "evidence": {
                        "restart_count": restart_count,
                    },
                })

            if exit_code not in (None, 0):
                observed_signals.append({
                    "type": "NONZERO_EXIT",
                    "message": (
                        f"Container {container.get('name')} "
                        f"terminated with exit code {exit_code}."
                    ),
                    "evidence": {
                        "exit_code": exit_code,
                        "reason": termination.get("reason"),
                    },
                })

                underlying_root_causes.append({
                    "cause": "UNSUCCESSFUL_CONTAINER_TERMINATION",
                    "confidence": "MEDIUM",
                    "evidence": [
                        f"Exit code: {exit_code}",
                        f"Termination reason: "
                        f"{termination.get('reason') or 'Unknown'}",
                    ],
                    "investigation_required": True,
                })

                recommendations.append(
                    "Inspect previous container logs and termination details "
                    "to identify why the process exited."
                )

        # 2. Analyze Kubernetes events
        probe_evidence = {}
        restart_triggers = []
        infrastructure_events = []

        for event in events:
            message = (event.get("message") or "").strip()
            reason = (event.get("reason") or "").strip()
            event_type = (event.get("type") or "").strip()

            lowered = message.lower()
            reason_lower = reason.lower()

            event_evidence = {
                "reason": reason,
                "message": message,
                "timestamp": (
                    event.get("last_timestamp")
                    or event.get("event_time")
                    or event.get("first_timestamp")
                ),
                "object": event.get("object") or event.get("involved_object"),
            }

            # Infrastructure warnings
            if (
                "unauthorized" in lowered
                or "failedtoupdateendpoint" in reason_lower
                or "failedtoupdateendpointslices" in reason_lower
                or "etcdserver" in lowered
            ):
                infrastructure_events.append(event_evidence)
                continue

            # Probe failures
            is_probe_failure = "probe" in lowered and any(
                term in lowered
                for term in ("failed", "timeout", "unhealthy", "connection refused")
            )
            if is_probe_failure:
                probe_type = self._classify_probe(lowered)

                probe_evidence.setdefault(probe_type, []).append(
                    event_evidence
                )

            # Explicit Kubernetes restart evidence
            if (
                reason_lower == "killing"
                and "probe" in lowered
                and "will be restarted" in lowered
            ):
                restart_triggers.append({
                    "trigger": self._classify_probe(lowered),
                    "confidence": "HIGH",
                    "evidence": [event_evidence],
                })

            # General Kubernetes warnings
            if event_type.lower() == "warning" and not is_probe_failure:
                infrastructure_events.append(event_evidence)

        # 3. Confirmed restart triggers
        confirmed_restart_triggers.extend(restart_triggers)

        # 4. Probe recommendations and findings
        for probe_type, evidence in probe_evidence.items():
            observed_signals.append({
                "type": probe_type,
                "message": evidence[-1]["message"],
                "evidence_count": len(evidence),
                "evidence": evidence,
            })

            recommendations.append(
                self.PROBE_RECOMMENDATIONS[probe_type]
            )

        # 5. Diagnostic OOM findings
        for finding in analysis.get("findings") or []:
            code = finding.get("code")
            issue = finding.get("issue")

            if code in ("CONTAINER_OOM_KILLED", "OOM_KILLED") or (
                issue == "OOM_KILLED"
            ):
                underlying_root_causes.append({
                    "cause": "MEMORY_EXHAUSTION",
                    "confidence": "HIGH",
                    "evidence": [
                        finding.get("message")
                        or code
                        or issue
                    ],
                    "investigation_required": True,
                })

                recommendations.append(
                    "Review container memory limits and application memory usage."
                )

        # 6. Resource analysis evidence
        for finding in resource_analysis.get("findings") or []:
            issue = finding.get("issue", "RESOURCE_WARNING")
            message = finding.get("message")
            if not message:
                container_name = finding.get("container")
                value = finding.get("value")
                message = (
                    f"Container {container_name} reported {issue}: {value}."
                    if container_name or value
                    else issue
                )
            observed_signals.append({
                "type": issue,
                "message": message,
                "evidence": finding,
            })

        # 7. Infrastructure warnings
        if infrastructure_events:
            infrastructure_warnings.append({
                "type": "KUBERNETES_INFRASTRUCTURE_WARNING",
                "confidence": "MEDIUM",
                "evidence": infrastructure_events,
                "investigation_required": True,
            })

        if errors:
            infrastructure_warnings.append({
                "type": "DIAGNOSTIC_COLLECTION_ERROR",
                "confidence": "MEDIUM",
                "evidence": errors,
                "investigation_required": True,
            })

        # 8. Unknown cause handling
        if not underlying_root_causes:
            underlying_root_causes.append({
                "cause": "ROOT_CAUSE_UNDETERMINED",
                "confidence": "LOW",
                "evidence": [
                    "Available evidence does not establish the underlying failure."
                ],
                "investigation_required": bool(
                    observed_signals
                    or confirmed_restart_triggers
                    or infrastructure_warnings
                ),
            })

        # 9. Preserve legacy root_causes field
        root_causes = list(underlying_root_causes)

        # 10. Return structured RCA
        return {
            "status": "ANALYZED",
            "observed_signals": observed_signals,
            "confirmed_restart_triggers": confirmed_restart_triggers,
            "underlying_root_causes": underlying_root_causes,
            "infrastructure_warnings": infrastructure_warnings,
            "recommendations": list(dict.fromkeys(recommendations)),
            "investigation_required": any(
                item.get("investigation_required", False)
                for item in (
                    underlying_root_causes
                    + infrastructure_warnings
                )
            ),
            "root_causes": root_causes,
            "root_cause_count": len(root_causes),
        }

    @classmethod
    def _classify_probe(cls, message: str) -> str:
        for keyword, cause in cls.PROBE_CAUSES.items():
            if keyword in message:
                return cause

        return "HEALTH_PROBE_FAILURE"
