
from app.incident_timeline import IncidentTimelineBuilder


class RootCauseAnalyzer:
    """Correlate Kubernetes diagnostic evidence to identify likely root causes."""

    _INSUFFICIENT_TERMINATION_REASONS = {
        "",
        "error",
        "unknown",
        "completed",
    }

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

    def __init__(self):
        self.timeline_builder = IncidentTimelineBuilder()

    def analyze(self, diagnostic_data: dict) -> dict:
        diagnosis = diagnostic_data.get("diagnosis") or {}
        analysis = diagnostic_data.get("analysis") or {}
        resource_analysis = diagnostic_data.get("resource_analysis") or {}

        containers = diagnosis.get("containers") or []
        errors = diagnostic_data.get("errors") or []
        timeline = (
            diagnostic_data.get("incident_timeline")
            or self.timeline_builder.build(diagnostic_data)
        )

        observed_signals = []
        historical_signals = []
        confirmed_restart_triggers = []
        underlying_root_causes = []
        infrastructure_warnings = []
        recommendations = []

        # 1. Container restart and termination evidence
        oom_from_termination = False
        for container in containers:
            restart_count = container.get("restart_count", 0)
            termination = container.get("last_termination") or {}

            exit_code = termination.get("exit_code")
            if exit_code is None:
                exit_code = container.get("exit_code")

            termination_reason = termination.get("reason")
            if termination_reason is None:
                termination_reason = container.get("reason")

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
                        "reason": termination_reason,
                    },
                })

                reason_normalized = (termination_reason or "").strip().lower()
                if reason_normalized == "oomkilled":
                    oom_from_termination = True
                elif reason_normalized not in self._INSUFFICIENT_TERMINATION_REASONS:
                    underlying_root_causes.append({
                        "cause": "UNSUCCESSFUL_CONTAINER_TERMINATION",
                        "confidence": "MEDIUM",
                        "evidence": [
                            f"Exit code: {exit_code}",
                            f"Termination reason: {termination_reason}",
                        ],
                        "investigation_required": True,
                    })

                recommendations.append(
                    "Inspect previous container logs and termination details "
                    "to identify why the process exited."
                )

        # 2. Analyze timeline-classified Kubernetes events
        probe_evidence = {}
        restart_triggers = []
        infrastructure_events = []

        latest_termination = timeline.get("latest_termination") or {}
        latest_term_ts = latest_termination.get("finished_at")

        timeline_events = [
            entry
            for entry in timeline.get("timeline", [])
            if entry.get("source") == "kubernetes_event"
        ]

        for event in timeline_events:
            message = (event.get("message") or "").strip()
            reason = (event.get("reason") or "").strip()
            event_type = (event.get("type") or "").strip()
            relevance = event.get("relevance", "unverified")
            relation = event.get("relation_to_latest_termination", "unknown")

            lowered = message.lower()
            reason_lower = reason.lower()

            event_evidence = {
                "reason": reason,
                "message": message,
                "timestamp": event.get("timestamp"),
                "object": event.get("object"),
                "relation_to_latest_termination": relation,
                "relevance": relevance,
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

            is_relevant_to_latest = (
                relevance in ("relevant_to_latest_restart", "current")
                or (
                    latest_term_ts is None
                    and event.get("timestamp") is None
                    and relevance == "unverified"
                )
            )

            # Probe failures
            is_probe_failure = "probe" in lowered and any(
                term in lowered
                for term in ("failed", "timeout", "unhealthy", "connection refused")
            )
            if is_probe_failure:
                probe_type = self._classify_probe(lowered)
                if relevance == "historical":
                    historical_signals.append({
                        "type": probe_type,
                        "message": message,
                        "relevance": relevance,
                        "relation_to_latest_termination": relation,
                        "evidence": event_evidence,
                    })
                else:
                    probe_evidence.setdefault(probe_type, []).append(
                        event_evidence
                    )

            # Explicit Kubernetes restart evidence (only when relevant to latest restart)
            if (
                is_relevant_to_latest
                and reason_lower == "killing"
                and "probe" in lowered
                and "will be restarted" in lowered
            ):
                restart_triggers.append({
                    "trigger": self._classify_probe(lowered),
                    "confidence": "HIGH",
                    "evidence": [event_evidence],
                })

            # General Kubernetes warnings
            if (
                event_type.lower() == "warning"
                and not is_probe_failure
                and relevance != "historical"
            ):
                infrastructure_events.append(event_evidence)

        # 3. Confirmed restart triggers
        confirmed_restart_triggers.extend(restart_triggers)

        # 4. Probe recommendations and findings (for non-historical probe events)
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
        oom_evidence = []
        for finding in analysis.get("findings") or []:
            code = finding.get("code")
            issue = finding.get("issue")

            if code in ("CONTAINER_OOM_KILLED", "OOM_KILLED") or (
                issue == "OOM_KILLED"
            ):
                oom_evidence.append(
                    finding.get("message") or code or issue
                )

        if oom_evidence or oom_from_termination:
            if not oom_evidence:
                oom_evidence.append("Container terminated with reason OOMKilled.")

            underlying_root_causes.append({
                "cause": "MEMORY_EXHAUSTION",
                "confidence": "HIGH",
                "evidence": list(dict.fromkeys(oom_evidence)),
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
            "historical_signals": historical_signals,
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
