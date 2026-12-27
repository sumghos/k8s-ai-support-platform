from app.incident_assessment import IncidentImpactAssessor


def test_critical_oom_and_unavailable_impact():
    assessor = IncidentImpactAssessor()

    data = {
        "pod": "oom-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {
            "containers": [
                {
                    "name": "backend",
                    "ready": False,
                    "restart_count": 7,
                    "state": "Waiting",
                    "reason": "CrashLoopBackOff",
                    "last_termination": {"reason": "OOMKilled", "exit_code": 137},
                }
            ]
        },
        "root_cause_analysis": {
            "underlying_root_causes": [
                {"cause": "MEMORY_EXHAUSTION", "confidence": "HIGH"}
            ],
            "observed_signals": [
                {"type": "CONTAINER_RESTARTS"},
                {"type": "NONZERO_EXIT"},
            ],
            "recommendations": [
                "Review container memory limits and application memory usage."
            ],
        },
    }

    result = assessor.assess(data)

    assert result["status"] == "ASSESSED"
    assert result["severity"] == "CRITICAL"
    assert result["workload_impact"]["level"] == "SEVERE"
    assert result["workload_impact"]["ready_containers"] == 0
    assert result["workload_impact"]["affected_containers"] == ["backend"]
    assert result["availability_status"] == "UNAVAILABLE"

    risk_codes = {r["risk"] for r in result["availability_risks"]}
    assert {"CRASH_LOOP_RISK", "READINESS_DEGRADATION", "OOM_TERMINATION_RISK"}.issubset(
        risk_codes
    )
    assert any("memory" in rec.lower() for rec in result["recommendations"])


def test_high_severity_partial_readiness_and_probe_restart():
    assessor = IncidentImpactAssessor()

    data = {
        "pod": "api-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {
            "containers": [
                {"name": "api", "ready": True, "state": "Running", "restart_count": 2},
                {"name": "sidecar", "ready": False, "state": "Running", "restart_count": 1},
            ]
        },
        "root_cause_analysis": {
            "confirmed_restart_triggers": [
                {"trigger": "LIVENESS_PROBE_FAILURE", "confidence": "HIGH"}
            ],
            "observed_signals": [
                {"type": "LIVENESS_PROBE_FAILURE"},
            ],
            "underlying_root_causes": [
                {"cause": "ROOT_CAUSE_UNDETERMINED", "confidence": "LOW"}
            ],
        },
    }

    result = assessor.assess(data)

    assert result["severity"] == "HIGH"
    assert result["workload_impact"]["level"] == "SIGNIFICANT"
    assert result["workload_impact"]["ready_containers"] == 1
    assert result["workload_impact"]["unready_containers"] == 1
    assert result["availability_status"] == "DEGRADED"

    risk_codes = {r["risk"] for r in result["availability_risks"]}
    assert {"READINESS_DEGRADATION", "PROBE_TERMINATION_RISK", "CRASH_LOOP_RISK"}.issubset(
        risk_codes
    )


def test_medium_severity_warning_events_and_high_memory():
    assessor = IncidentImpactAssessor()

    data = {
        "pod": "mem-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {
            "containers": [
                {"name": "backend", "ready": True, "state": "Running", "restart_count": 0}
            ]
        },
        "resource_analysis": {
            "findings": [
                {"container": "backend", "issue": "HIGH_MEMORY_USAGE", "value": "600Mi"}
            ],
            "recommendations": ["Review memory consumption in container backend"],
        },
        "incident_timeline": {
            "relevant_events": [
                {"type": "Warning", "reason": "Unhealthy", "message": "Readiness probe failed"}
            ]
        },
        "root_cause_analysis": {
            "observed_signals": [{"type": "READINESS_PROBE_FAILURE"}],
        },
    }

    result = assessor.assess(data)

    assert result["severity"] == "MEDIUM"
    assert result["workload_impact"]["level"] == "MODERATE"
    assert result["availability_status"] == "AT_RISK"
    risk_codes = {r["risk"] for r in result["availability_risks"]}
    assert {"OOM_TERMINATION_RISK", "READINESS_DEGRADATION"}.issubset(risk_codes)


def test_low_severity_healthy_pod_ignores_historical_events():
    assessor = IncidentImpactAssessor()

    data = {
        "pod": "healthy-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {
            "containers": [
                {"name": "backend", "ready": True, "state": "Running", "restart_count": 0}
            ]
        },
        "severity": {"severity": "INFO", "reasons": []},
        "incident_timeline": {
            "relevant_events": [],
            "historical_events": [
                {"type": "Warning", "reason": "Unhealthy", "message": "Old probe failure"}
            ],
        },
        "root_cause_analysis": {
            "observed_signals": [],
            "historical_signals": [{"type": "LIVENESS_PROBE_FAILURE"}],
            "underlying_root_causes": [
                {"cause": "ROOT_CAUSE_UNDETERMINED", "investigation_required": False}
            ],
        },
    }

    result = assessor.assess(data)

    assert result["severity"] == "LOW"
    assert result["workload_impact"]["level"] == "MINIMAL"
    assert result["availability_status"] == "HEALTHY"
    assert result["availability_risks"] == []
    assert result["recommendations"] == []


def test_low_severity_high_cpu_only_detects_throttling_risk():
    assessor = IncidentImpactAssessor()

    data = {
        "pod": "cpu-pod",
        "pod_details": {"status": "Running"},
        "diagnosis": {
            "containers": [
                {"name": "backend", "ready": True, "state": "Running", "restart_count": 0}
            ]
        },
        "resource_analysis": {
            "findings": [
                {"container": "backend", "issue": "HIGH_CPU_USAGE", "value": "750m"}
            ],
        },
    }

    result = assessor.assess(data)

    assert result["severity"] == "LOW"
    assert result["availability_status"] == "AT_RISK"
    assert [r["risk"] for r in result["availability_risks"]] == ["CPU_THROTTLING_RISK"]
    assert any("cpu" in rec.lower() for rec in result["recommendations"])
