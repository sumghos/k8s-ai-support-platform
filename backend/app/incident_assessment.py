class IncidentImpactAssessor:
    """Assess incident severity, workload impact, availability risks, and recommendations."""

    SEVERITY_RANK = {
        "LOW": 1,
        "MEDIUM": 2,
        "HIGH": 3,
        "CRITICAL": 4,
    }

    def assess(self, diagnostic_data: dict) -> dict:
        pod_details = diagnostic_data.get("pod_details") or {}
        diagnosis = diagnostic_data.get("diagnosis") or {}
        analysis = diagnostic_data.get("analysis") or {}
        resource_analysis = diagnostic_data.get("resource_analysis") or {}
        severity_info = diagnostic_data.get("severity") or {}
        timeline = diagnostic_data.get("incident_timeline") or {}
        rca = diagnostic_data.get("root_cause_analysis") or {}
        errors = diagnostic_data.get("errors") or []

        containers = diagnosis.get("containers") or []
        pod_phase = (
            pod_details.get("phase")
            or pod_details.get("status")
            or diagnosis.get("phase")
            or "Unknown"
        )

        severity, severity_factors = self._determine_severity(
            pod_phase=pod_phase,
            containers=containers,
            analysis=analysis,
            resource_analysis=resource_analysis,
            severity_info=severity_info,
            timeline=timeline,
            rca=rca,
            diagnostic_data=diagnostic_data,
        )

        workload_impact = self._assess_workload_impact(
            pod_phase=pod_phase,
            containers=containers,
            rca=rca,
        )

        availability_risks, availability_status = self._detect_availability_risks(
            pod_phase=pod_phase,
            containers=containers,
            analysis=analysis,
            resource_analysis=resource_analysis,
            rca=rca,
            errors=errors,
            workload_impact=workload_impact,
        )

        recommendations = self._generate_recommendations(
            pod_phase=pod_phase,
            availability_risks=availability_risks,
            rca=rca,
            resource_analysis=resource_analysis,
            analysis=analysis,
        )

        return {
            "status": "ASSESSED",
            "pod": diagnostic_data.get("pod"),
            "severity": severity,
            "severity_factors": severity_factors,
            "workload_impact": workload_impact,
            "availability_status": availability_status,
            "availability_risks": availability_risks,
            "recommendations": recommendations,
        }

    def _determine_severity(
        self,
        pod_phase: str,
        containers: list,
        analysis: dict,
        resource_analysis: dict,
        severity_info: dict,
        timeline: dict,
        rca: dict,
        diagnostic_data: dict,
    ) -> tuple:
        severity = "LOW"
        factors = []

        def raise_severity(level: str, reason: str):
            nonlocal severity
            if self.SEVERITY_RANK[level] > self.SEVERITY_RANK[severity]:
                severity = level
            if reason not in factors:
                factors.append(reason)

        # Incorporate upstream SeverityEngine if already computed (map INFO -> LOW)
        upstream_sev = (severity_info.get("severity") or "").upper()
        if upstream_sev in self.SEVERITY_RANK:
            for reason in severity_info.get("reasons") or []:
                raise_severity(upstream_sev, reason)

        # 1. Pod phase
        if pod_phase in ("Failed", "CrashLoopBackOff", "Unknown"):
            raise_severity("CRITICAL", f"Pod phase is {pod_phase}.")
        elif pod_phase == "Pending":
            raise_severity("HIGH", "Pod is in Pending phase and cannot serve traffic.")

        # 2. Container states & readiness
        total = len(containers)
        ready_count = sum(1 for c in containers if c.get("ready", True))
        if total > 0 and ready_count == 0:
            raise_severity("CRITICAL", "All containers in the pod are not ready.")
        elif total > 0 and ready_count < total:
            raise_severity(
                "HIGH",
                f"Only {ready_count} of {total} containers are ready.",
            )

        for container in containers:
            name = container.get("name") or "unknown"
            state = (container.get("state") or "").lower()
            reason = container.get("reason")
            restart_count = container.get("restart_count", 0)

            if state == "waiting":
                raise_severity(
                    "CRITICAL",
                    f"Container {name} is waiting ({reason or 'Unknown'}).",
                )

            if restart_count >= 5:
                raise_severity(
                    "HIGH",
                    f"Container {name} restarted {restart_count} times.",
                )
            elif restart_count > 0:
                raise_severity(
                    "MEDIUM",
                    f"Container {name} restarted {restart_count} time(s).",
                )

        # 3. Root cause & confirmed restart triggers
        for cause in rca.get("underlying_root_causes") or []:
            cause_name = cause.get("cause")
            if cause_name == "MEMORY_EXHAUSTION":
                raise_severity("CRITICAL", "Memory exhaustion (OOMKilled) detected.")
            elif cause_name == "UNSUCCESSFUL_CONTAINER_TERMINATION":
                raise_severity(
                    "HIGH",
                    "Container terminated unsuccessfully with a specific failure reason.",
                )

        if rca.get("confirmed_restart_triggers"):
            max_restarts = max((c.get("restart_count", 0) for c in containers), default=0)
            trigger_level = "CRITICAL" if max_restarts >= 5 else "HIGH"
            raise_severity(
                trigger_level,
                "Confirmed probe failure triggered container restart.",
            )

        # 4. Signals, findings, and resources
        for signal in rca.get("observed_signals") or []:
            sig_type = signal.get("type")
            if sig_type == "NONZERO_EXIT":
                raise_severity("HIGH", "Container terminated with a non-zero exit code.")
            elif sig_type in (
                "LIVENESS_PROBE_FAILURE",
                "READINESS_PROBE_FAILURE",
                "STARTUP_PROBE_FAILURE",
                "HEALTH_PROBE_FAILURE",
            ):
                raise_severity("MEDIUM", f"Active probe issue detected ({sig_type}).")

        for finding in analysis.get("findings") or []:
            f_sev = (finding.get("severity") or "").upper()
            mapped = "LOW" if f_sev == "INFO" else f_sev
            if mapped == "WARNING":
                mapped = "MEDIUM"
            if mapped in self.SEVERITY_RANK:
                raise_severity(
                    mapped,
                    finding.get("message") or finding.get("code") or "Diagnostic finding.",
                )

        for res in resource_analysis.get("findings") or []:
            issue = res.get("issue")
            if issue == "HIGH_MEMORY_USAGE":
                raise_severity("MEDIUM", "High container memory usage detected.")
            elif issue == "HIGH_CPU_USAGE":
                raise_severity("LOW", "High container CPU usage detected.")

        # 5. Relevant warning events (when timeline is present, exclude historical)
        relevant_events = timeline.get("relevant_events")
        events_to_check = (
            relevant_events
            if relevant_events is not None
            else (diagnostic_data.get("events") or [])
        )
        for event in events_to_check:
            if (event.get("type") or "").lower() == "warning":
                raise_severity(
                    "MEDIUM",
                    f"Warning event: {event.get('reason') or 'Unknown'}",
                )

        if rca.get("infrastructure_warnings"):
            raise_severity(
                "MEDIUM",
                "Infrastructure or diagnostic collection warnings detected.",
            )

        return severity, factors

    def _assess_workload_impact(
        self,
        pod_phase: str,
        containers: list,
        rca: dict,
    ) -> dict:
        total = len(containers)
        ready_count = sum(1 for c in containers if c.get("ready", True))
        unready_count = total - ready_count
        total_restarts = sum(c.get("restart_count", 0) for c in containers)

        affected = []
        has_crash_or_waiting = False
        for container in containers:
            name = container.get("name") or "unknown"
            state = (container.get("state") or "").lower()
            restarts = container.get("restart_count", 0)
            is_ready = container.get("ready", True)

            if state == "waiting":
                has_crash_or_waiting = True
            if not is_ready or restarts > 0 or state in ("waiting", "terminated"):
                affected.append(name)

        has_oom = any(
            c.get("cause") == "MEMORY_EXHAUSTION"
            for c in (rca.get("underlying_root_causes") or [])
        )

        if pod_phase in ("Failed", "Pending", "CrashLoopBackOff") or (
            total > 0 and ready_count == 0
        ) or has_crash_or_waiting or has_oom:
            level = "SEVERE"
            degradation = (
                "Workload availability is severely impacted; pod or containers are not ready."
            )
        elif unready_count > 0 or total_restarts >= 5 or rca.get("confirmed_restart_triggers"):
            level = "SIGNIFICANT"
            degradation = (
                "Workload is experiencing repeated restarts or partial container unavailability."
            )
        elif total_restarts > 0 or rca.get("observed_signals") or rca.get("infrastructure_warnings"):
            level = "MODERATE"
            degradation = (
                "Workload is currently running with warning signals or past restarts."
            )
        else:
            level = "MINIMAL"
            degradation = "No active workload degradation detected."

        return {
            "level": level,
            "pod_phase": pod_phase,
            "total_containers": total,
            "ready_containers": ready_count,
            "unready_containers": unready_count,
            "total_restarts": total_restarts,
            "affected_containers": list(dict.fromkeys(affected)),
            "service_degradation": degradation,
        }

    def _detect_availability_risks(
        self,
        pod_phase: str,
        containers: list,
        analysis: dict,
        resource_analysis: dict,
        rca: dict,
        errors: list,
        workload_impact: dict,
    ) -> tuple:
        risks = []

        def add_risk(risk_code: str, level: str, description: str):
            if not any(r["risk"] == risk_code for r in risks):
                risks.append({
                    "risk": risk_code,
                    "level": level,
                    "description": description,
                })

        if pod_phase in ("Failed", "Pending"):
            add_risk(
                "POD_UNAVAILABLE",
                "CRITICAL" if pod_phase == "Failed" else "HIGH",
                f"Pod is in {pod_phase} phase and cannot reliably serve requests.",
            )

        waiting_crash = any(
            (c.get("state") or "").lower() == "waiting"
            or c.get("restart_count", 0) >= 5
            for c in containers
        )
        if waiting_crash or rca.get("confirmed_restart_triggers"):
            add_risk(
                "CRASH_LOOP_RISK",
                "CRITICAL" if any((c.get("state") or "").lower() == "waiting" for c in containers) else "HIGH",
                "Repeated container restarts or backoff cycles risk ongoing downtime.",
            )

        signal_types = {s.get("type") for s in (rca.get("observed_signals") or [])}
        if workload_impact["unready_containers"] > 0 or "READINESS_PROBE_FAILURE" in signal_types:
            add_risk(
                "READINESS_DEGRADATION",
                "HIGH" if workload_impact["unready_containers"] > 0 else "MEDIUM",
                "Unready containers or readiness probe failures remove the pod from service endpoints.",
            )

        if "LIVENESS_PROBE_FAILURE" in signal_types or "STARTUP_PROBE_FAILURE" in signal_types:
            add_risk(
                "PROBE_TERMINATION_RISK",
                "HIGH" if rca.get("confirmed_restart_triggers") else "MEDIUM",
                "Failing liveness or startup probes can trigger kubelet container restarts.",
            )

        has_oom = any(
            c.get("cause") == "MEMORY_EXHAUSTION"
            for c in (rca.get("underlying_root_causes") or [])
        )
        res_issues = {f.get("issue") for f in (resource_analysis.get("findings") or [])}
        if has_oom or "HIGH_MEMORY_USAGE" in res_issues:
            add_risk(
                "OOM_TERMINATION_RISK",
                "CRITICAL" if has_oom else "MEDIUM",
                "Memory pressure or OOMKilled terminations risk sudden container kills.",
            )

        if "HIGH_CPU_USAGE" in res_issues:
            add_risk(
                "CPU_THROTTLING_RISK",
                "LOW",
                "Elevated CPU usage may cause request latency or probe timeouts.",
            )

        if rca.get("infrastructure_warnings") or errors:
            add_risk(
                "DIAGNOSTIC_OR_INFRASTRUCTURE_RISK",
                "MEDIUM",
                "Cluster warnings or diagnostic collection errors reduce operational visibility.",
            )

        if workload_impact["total_containers"] > 0 and workload_impact["ready_containers"] == 0:
            availability_status = "UNAVAILABLE"
        elif pod_phase in ("Failed", "Pending"):
            availability_status = "UNAVAILABLE"
        elif workload_impact["unready_containers"] > 0:
            availability_status = "DEGRADED"
        elif risks:
            availability_status = "AT_RISK"
        else:
            availability_status = "HEALTHY"

        return risks, availability_status

    def _generate_recommendations(
        self,
        pod_phase: str,
        availability_risks: list,
        rca: dict,
        resource_analysis: dict,
        analysis: dict,
    ) -> list:
        recommendations = []
        risk_codes = {r["risk"] for r in availability_risks}

        if "POD_UNAVAILABLE" in risk_codes:
            recommendations.append(
                f"Inspect pod events and scheduling/runtime status for {pod_phase} state."
            )
        if "OOM_TERMINATION_RISK" in risk_codes:
            recommendations.append(
                "Increase container memory limits or profile application memory leaks."
            )
        if "CRASH_LOOP_RISK" in risk_codes:
            recommendations.append(
                "Inspect previous container logs (--previous) and termination details."
            )
        if "READINESS_DEGRADATION" in risk_codes:
            recommendations.append(
                "Verify readiness probe endpoints, downstream dependencies, and service endpoints."
            )
        if "PROBE_TERMINATION_RISK" in risk_codes:
            recommendations.append(
                "Review liveness/startup probe timeoutSeconds, failureThreshold, and app responsiveness."
            )
        if "CPU_THROTTLING_RISK" in risk_codes:
            recommendations.append(
                "Review container CPU limits/requests to prevent throttling."
            )
        if "DIAGNOSTIC_OR_INFRASTRUCTURE_RISK" in risk_codes:
            recommendations.append(
                "Review Kubernetes infrastructure warnings and failed diagnostic checks."
            )

        recommendations.extend(rca.get("recommendations") or [])
        recommendations.extend(resource_analysis.get("recommendations") or [])
        for finding in analysis.get("findings") or []:
            rec = finding.get("recommendation")
            if rec:
                recommendations.append(rec)

        return list(dict.fromkeys(recommendations))
