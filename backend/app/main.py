from fastapi import FastAPI, HTTPException
from kubernetes.client.exceptions import ApiException
from app.k8s_client import get_k8s_client
from app.k8s_service import KubernetesService
from app.k8s_tools import KubernetesTools
from app.diagnostics import DiagnosticOrchestrator
from app.logger import logger
import time
k8s = KubernetesService()
tools = KubernetesTools()
diagnostics = DiagnosticOrchestrator()

app = FastAPI(
    title="K8s AI Support Platform",
    description="Backend API for Kubernetes AI support platform",
    version="1.1.0"
)


@app.get("/")
def root():
    return {
        "message": "K8s AI Support Platform API is running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.get("/ready")
def ready():
    return {
        "status": "ready"
    }


@app.get("/k8s/pods")
def get_pods():
    v1 = get_k8s_client()

    pods = v1.list_namespaced_pod(
        namespace="k8s-ai-platform"
    )

    return {
        "pods": [
            {
                "name": pod.metadata.name,
                "status": pod.status.phase
            }
            for pod in pods.items
        ]
    }

@app.get("/api/k8s/pods")
def list_pods():
    try:
        return {"pods": tools.list_pods()}
    except ApiException as e:
        raise HTTPException(
            status_code=e.status or 500,
            detail=e.reason
        )


@app.get("/api/k8s/pods/{pod_name}")
def get_pod(pod_name: str):
    try:
        return {"Pods Details": tools.get_pod(pod_name)}
    except ApiException as e:
        raise HTTPException(
            status_code=e.status or 500,
            detail=e.reason
        )


@app.get("/api/k8s/pods/{pod_name}/logs")
def pod_logs(pod_name: str):
    try:
        return {
            "pod": pod_name,
            "logs": tools.get_pod_logs(pod_name)
        }
    except ApiException as e:
        raise HTTPException(
            status_code=e.status or 500,
            detail=e.reason
        )


@app.get("/api/k8s/deployments")
def list_deployments():
    try:
        return {"deployments": tools.list_deployments()}
    except ApiException as e:
        raise HTTPException(
            status_code=e.status or 500,
            detail=e.reason
        )


@app.get("/api/k8s/events")
def list_events():
    try:
        return {"events": tools.list_events()}
    except ApiException as e:
        raise HTTPException(
            status_code=e.status or 500,
            detail=e.reason
        )
    
@app.get("/api/k8s/pods/{pod_name}/diagnose")
def diagnose_pod(pod_name: str):
    try:
        return {"Diagnose": tools.diagnose_pod(pod_name)}

    except ApiException as e:
        raise HTTPException(
            status_code=e.status or 500,
            detail=e.reason
        )    
@app.get("/api/k8s/pods/{pod_name}/full-diagnosis")
def full_diagnosis(pod_name: str):
    try:
        return diagnostics.diagnose_pod(pod_name)

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Failed to generate pod diagnosis",
        ) from exc


@app.get("/api/k8s/pods/{pod_name}/impact-assessment")
def impact_assessment(pod_name: str):
    try:
        diagnosis = diagnostics.diagnose_pod(pod_name)
        return {
            "pod": pod_name,
            "incident_assessment": diagnosis.get("incident_assessment"),
            "errors": diagnosis.get("errors", []),
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Failed to assess pod incident impact",
        ) from exc

@app.middleware("http")
async def log_requests(request, call_next):
    start_time = time.time()

    logger.info(
        f"Incoming request: {request.method} {request.url.path}"
    )

    try:
        response = await call_next(request)

        duration = round(time.time() - start_time, 3)

        logger.info(
            f"Request completed: {request.method} "
            f"{request.url.path} | "
            f"Status: {response.status_code} | "
            f"Duration: {duration}s"
        )

        return response

    except Exception:
        logger.exception(
            f"Request failed: {request.method} {request.url.path}"
        )
        raise    

@app.get("/api/k8s/pods/{pod_name}/metrics")
def get_pod_metrics(pod_name: str):
    try:
        return tools.get_pod_metrics(pod_name)

    except ApiException as e:
        logger.warning("Pod metrics API error for %s: %s", pod_name, e.reason)
        raise HTTPException(
            status_code=e.status or 500,
            detail=e.reason,
        )

    except Exception as exc:
        logger.exception("Pod metrics API failed for %s", pod_name)

        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc
