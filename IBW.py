import uuid
import json
import logging
import time
import asyncio
import contextvars
import httpx
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from prometheus_client import Counter, Gauge, Histogram, make_asgi_app, REGISTRY
from starlette.middleware.base import BaseHTTPMiddleware

# --- Slack Configuration ---
# Your specific Webhook URL
SLACK_WEBHOOK_URL = "https://hooks.slack.com/services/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"

# --- Metrics Configuration ---
# Check if metrics are already registered to prevent "Duplicated timeseries" error on Windows reload
def get_or_create_counter(name, documentation, labelnames):
    for metric in REGISTRY.collect():
        if metric.name == name:
            return next(m for m in REGISTRY._names_to_collectors.values() if m._name == name)
    return Counter(name, documentation, labelnames)

def get_or_create_gauge(name, documentation):
    for metric in REGISTRY.collect():
        if metric.name == name:
            return next(m for m in REGISTRY._names_to_collectors.values() if m._name == name)
    return Gauge(name, documentation)

def get_or_create_histogram(name, documentation, labelnames, buckets):
    for metric in REGISTRY.collect():
        if metric.name == name:
            return next(m for m in REGISTRY._names_to_collectors.values() if m._name == name)
    return Histogram(name, documentation, labelnames, buckets=buckets)

requests_total = get_or_create_counter("requests_total", "Total HTTP requests", ["path", "status"])
request_latency_seconds = get_or_create_histogram(
    "request_latency_seconds", 
    "Request latency in seconds", 
    ["path"], 
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.5, 1, 5]
)
inflight_requests = get_or_create_gauge("inflight_requests", "Current in-flight requests")

request_id_var = contextvars.ContextVar("request_id", default="")
templates = Jinja2Templates(directory="templates")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app")

# --- Slack Alert Function ---
async def send_slack_alert(count):
    """Sends notification to Slack immediately."""
    payload = {"text": f"⚠️ ALERT: User Activity! Currently {count} user(s) interacting with the app!"}
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(SLACK_WEBHOOK_URL, json=payload, timeout=5.0)
            if response.status_code == 200:
                logger.info("Slack alert sent successfully!")
            else:
                logger.error(f"Slack returned an error: {response.status_code} - {response.text}")
    except Exception as e:
        logger.error(f"Failed to send Slack alert: {e}")

# --- Middlewares ---

class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = uuid.uuid4().hex
        request_id_var.set(rid)
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response

class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        inflight_requests.inc()
        
        # Get current count
        current_val = inflight_requests._value.get()
        
        # SENSITIVE THRESHOLD FOR TESTING: 
        # Set to >= 1 so you get an alert the moment someone visits.
        if current_val >= 1:
            # We run this in the background so it doesn't slow down the response
            asyncio.create_task(send_slack_alert(int(current_val)))

        start_time = time.perf_counter()
        try:
            response = await call_next(request)
            return response
        finally:
            elapsed = time.perf_counter() - start_time
            inflight_requests.dec()
            requests_total.labels(path=request.url.path, status=str(response.status_code)).inc()
            request_latency_seconds.labels(path=request.url.path).observe(elapsed)

# --- FastAPI App ---
app = FastAPI(title="Ideal Body Weight Service")

app.add_middleware(MetricsMiddleware)
app.add_middleware(RequestIdMiddleware)
app.mount("/metrics", make_asgi_app())

# --- Routes ---

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/calculate")
async def calculate_get():
    return RedirectResponse(url="/")

@app.post("/calculate", response_class=HTMLResponse)
async def calculate_ibw(
    request: Request, 
    gender: str = Form(...), 
    height_cm: float = Form(...)
):
    # SIMULATED LOAD: Makes the request take 1 second so you can test concurrency
    await asyncio.sleep(1)

    height_in = height_cm / 2.54
    base_height_in = 60
    
    if height_in < base_height_in:
        result_message = "Height must be at least 152.4 cm."
    else:
        extra_height = height_in - base_height_in
        ideal_weight = (50 if gender == "male" else 45.5) + (2.3 * extra_height)
        result_message = f"Your Ideal Body Weight is: {round(ideal_weight, 2)} kg"

    return templates.TemplateResponse("index.html", {
        "request": request, 
        "result": result_message,
        "gender": gender,
        "height": height_cm
    })