
from app.k8s_tools import KubernetesTools
from app.diagnostic_rules import DiagnosticRules
from app.logger import logger


class DiagnosticOrchestrator:
    def __init__(self):
        self.tools = KubernetesTools()
        self.rules = DiagnosticRules()

    def diagnose_pod(self, pod_name: str):
        logger.info("Starting diagnosis for pod: %s", pod_name)

        result = {
            "pod": pod_name,
            "pod_details": None,
            "diagnosis": None,
            "logs": None,
            "events": [],
            "errors": [],
        }

        # 1. Retrieve pod details
        try:
            result["pod_details"] = self.tools.get_pod(pod_name)
            logger.info("Successfully retrieved details for pod: %s", pod_name)

        except Exception as exc:
            logger.exception("Failed to retrieve pod details: %s", pod_name)

            result["errors"].append({
                "operation": "get_pod",
                "message": str(exc),
            })

            return result

        # 2. Analyze container health
        try:
            result["diagnosis"] = self.tools.diagnose_pod(pod_name)
            logger.info("Container health analysis completed: %s", pod_name)

        except Exception as exc:
            logger.exception("Container health analysis failed: %s", pod_name)

            result["errors"].append({
                "operation": "diagnose_pod",
                "message": str(exc),
            })

        # 3. Retrieve recent logs
        try:
            result["logs"] = self.tools.get_pod_logs(pod_name)
            logger.info("Successfully retrieved logs for pod: %s", pod_name)

        except Exception as exc:
            logger.exception("Failed to retrieve logs for pod: %s", pod_name)

            result["errors"].append({
                "operation": "get_pod_logs",
                "message": str(exc),
            })

        # 4. Retrieve namespace events
        try:
            result["events"] = self.tools.list_events()
            logger.info("Successfully retrieved namespace events")

        except Exception as exc:
            logger.exception("Failed to retrieve namespace events")

            result["errors"].append({
                "operation": "list_events",
                "message": str(exc),
            })

        # 5. Generate diagnostic analysis
        if result["pod_details"] is not None:
            try:
                result["analysis"] = self.rules.analyze(
                    pod_name=pod_name,
                    pod_details=result["pod_details"],
                    diagnosis=result["diagnosis"],
                    events=result["events"],
                )

                logger.info("Diagnostic analysis completed for pod: %s", pod_name)

            except Exception as exc:
                logger.exception("Diagnostic rules failed for pod: %s", pod_name)

                result["analysis"] = None
                result["errors"].append({
                    "operation": "analyze",
                    "message": str(exc),
                })

        else:
            result["analysis"] = None

        logger.info(
            "Diagnosis completed for pod: %s | Errors: %d",
            pod_name,
            len(result["errors"]),
        )

        return result
