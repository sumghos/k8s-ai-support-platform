
from app.k8s_tools import KubernetesTools
from app.diagnostic_rules import DiagnosticRules
from app.logger import logger
from app.resource_analyzer import ResourceAnalyzer
from app.diagnostic_summary import DiagnosticSummary
from app.severity_engine import SeverityEngine
from app.incident_classifier import IncidentClassifier
from app.incident_timeline import IncidentTimelineBuilder
from app.root_cause_analyzer import RootCauseAnalyzer
from app.incident_assessment import IncidentImpactAssessor


class DiagnosticOrchestrator:

    def __init__(self):
        self.tools = KubernetesTools()
        self.rules = DiagnosticRules()
        self.resource_analyzer = ResourceAnalyzer()
        self.summary = DiagnosticSummary()
        self.severity_engine = SeverityEngine()
        self.incident_classifier = IncidentClassifier()
        self.timeline_builder = IncidentTimelineBuilder()
        self.root_cause_analyzer = RootCauseAnalyzer()
        self.incident_assessor = IncidentImpactAssessor()

    def diagnose_pod(self, pod_name: str):

        logger.info("Starting diagnosis for pod: %s", pod_name)

        result = {
            "pod": pod_name,
            "pod_details": None,
            "diagnosis": None,
            "logs": None,
            "events": [],
            "errors": [],
            "analysis": None,
            "resource_metrics": None,
            "resource_analysis": None,
            "summary": None,
            "severity": None,
            "incident": None,
            "incident_timeline": None,
            "root_cause_analysis": None,
            "incident_assessment": None,
        }

        # 1. Retrieve pod details
        try:
            result["pod_details"] = self.tools.get_pod(pod_name)

            logger.info(
                "Successfully retrieved details for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Failed to retrieve pod details: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "get_pod",
                "message": str(exc),
            })

            return result

        # 2. Analyze container health
        try:
            result["diagnosis"] = self.tools.diagnose_pod(pod_name)

            logger.info(
                "Container health analysis completed: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Container health analysis failed: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "diagnose_pod",
                "message": str(exc),
            })

        # 3. Retrieve recent logs
        try:
            result["logs"] = self.tools.get_pod_logs(pod_name)

            logger.info(
                "Successfully retrieved logs for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Failed to retrieve logs for pod: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "get_pod_logs",
                "message": str(exc),
            })

        # 4. Retrieve namespace events (filtered to target pod)
        try:
            all_events = self.tools.list_events()
            result["events"] = [
                event for event in all_events
                if (
                    event.get("object")
                    if isinstance(event, dict)
                    else getattr(event, "object", None)
                ) == pod_name
            ]

            logger.info(
                "Successfully retrieved %d event(s) for pod: %s",
                len(result["events"]),
                pod_name,
            )

        except Exception as exc:
            logger.exception("Failed to retrieve namespace events")

            result["errors"].append({
                "operation": "list_events",
                "message": str(exc),
            })

        # 5. Generate pod health analysis
        if result["pod_details"] is not None:
            try:
                result["analysis"] = self.rules.analyze(
                    pod_name=pod_name,
                    pod_details=result["pod_details"],
                    diagnosis=result["diagnosis"],
                    events=result["events"],
                )

                logger.info(
                    "Diagnostic analysis completed for pod: %s",
                    pod_name,
                )

            except Exception as exc:
                logger.exception(
                    "Diagnostic rules failed for pod: %s",
                    pod_name,
                )

                result["errors"].append({
                    "operation": "analyze",
                    "message": str(exc),
                })

        # 6. Retrieve resource metrics
        try:
            result["resource_metrics"] = self.tools.get_pod_metrics(
                pod_name
            )

            logger.info(
                "Successfully retrieved resource metrics for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Failed to retrieve resource metrics for pod: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "get_pod_metrics",
                "message": str(exc),
            })

        # 7. Analyze CPU and memory consumption
        if result["resource_metrics"] is not None:
            try:
                result["resource_analysis"] = (
                    self.resource_analyzer.analyze(
                        result["resource_metrics"]
                    )
                )

                logger.info(
                    "Resource analysis completed for pod: %s",
                    pod_name,
                )

            except Exception as exc:
                logger.exception(
                    "Resource analysis failed for pod: %s",
                    pod_name,
                )

                result["errors"].append({
                    "operation": "resource_analysis",
                    "message": str(exc),
                })

        # 8. Generate unified diagnostic summary
        try:
            result["summary"] = self.summary.generate(result)

            logger.info(
                "Diagnostic summary generated for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Failed to generate diagnostic summary for pod: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "generate_summary",
                "message": str(exc),
            })

        # 9. Classify diagnostic severity
        try:
            result["severity"] = self.severity_engine.classify(result)

            logger.info(
                "Severity classification completed for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Severity classification failed for pod: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "severity_classification",
                "message": str(exc),
            })

        # 10. Classify incident category
        try:
            result["incident"] = self.incident_classifier.classify(
                result
            )

            logger.info(
                "Incident classification completed for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Incident classification failed for pod: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "incident_classification",
                "message": str(exc),
            })

        # 11. Build chronological incident timeline
        try:
            result["incident_timeline"] = (
                self.timeline_builder.build(result)
            )

            logger.info(
                "Incident timeline built for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Incident timeline build failed for pod: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "incident_timeline",
                "message": str(exc),
            })

        # 12. Root Cause Analysis
        try:
            result["root_cause_analysis"] = (
                self.root_cause_analyzer.analyze(result)
            )

            logger.info(
                "Root cause analysis completed for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Root cause analysis failed for pod: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "root_cause_analysis",
                "message": str(exc),
            })

        # 13. Incident Severity & Impact Assessment
        try:
            result["incident_assessment"] = (
                self.incident_assessor.assess(result)
            )

            logger.info(
                "Incident assessment completed for pod: %s",
                pod_name,
            )

        except Exception as exc:
            logger.exception(
                "Incident assessment failed for pod: %s",
                pod_name,
            )

            result["errors"].append({
                "operation": "incident_assessment",
                "message": str(exc),
            })

        logger.info(
            "Diagnosis completed for pod: %s | Errors: %d",
            pod_name,
            len(result["errors"]),
        )

        return result
