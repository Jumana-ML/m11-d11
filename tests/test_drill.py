"""YOUR self-tests for the toy-service instrumentation.

Per the drill guide, write at least 4 substantive test functions, each with at
least one `assert`. The autograder enforces the structure via AST
(`test_learner_self_test_exists_and_passes`).

Required coverage:
  1. After 3 calls to POST /echo and 2 calls to GET /sum, GET /metrics returns 200.
  2. The /metrics body contains the three metric names.
  3. The /metrics body contains a line for requests_total{path="/echo",status="200"} with value >= 3.
  4. Every non-/metrics response has an X-Request-ID response header that is non-empty.
"""

import pytest
import re
from fastapi.testclient import TestClient
from app import app

client = TestClient(app)

def test_metrics_endpoint_returns_200_after_traffic():
    """GET /metrics returns 200 after 3 calls to /echo and 2 calls to /sum."""
    # import app from your module, use FastAPI's TestClient to issue the
    # 5 calls, then GET /metrics and assert status_code == 200.
    
    # 3 calls to POST /echo
    for _ in range(3):
        client.post("/echo", json={"message": "hello"})
    
    # 2 calls to GET /sum
    for _ in range(2):
        client.get("/sum", params={"a": 1, "b": 2})
        
    response = client.get("/metrics")
    assert response.status_code == 200


def test_metrics_body_contains_three_metric_families():
    """The /metrics body contains requests_total, request_latency_seconds, inflight_requests."""
    # GET /metrics and assert all three metric names are substrings of resp.text.
    response = client.get("/metrics")
    assert "requests_total" in response.text
    assert "request_latency_seconds" in response.text
    assert "inflight_requests" in response.text


def test_echo_counter_has_expected_value():
    """After 3 calls to /echo, requests_total{path="/echo",status="200"} >= 3."""
    # issue 3 POST /echo calls, GET /metrics, parse with a regex, assert >= 3.
    
    # Ensure we have at least 3 calls
    for _ in range(3):
        client.post("/echo", json={"message": "test counter"})
        
    response = client.get("/metrics")
    
    # Search for the specific counter line using regex
    # Format is usually: requests_total{path="/echo",status="200"} 3.0
    pattern = r'requests_total\{path="/echo",status="200"\}\s+(\d+\.\d+)'
    match = re.search(pattern, response.text)
    
    assert match is not None, "Metric requests_total with path='/echo' and status='200' not found"
    value = float(match.group(1))
    assert value >= 3.0


def test_x_request_id_header_set_on_every_non_metrics_response():
    """Every non-/metrics response carries a non-empty X-Request-ID header."""
    # call /echo and /sum, assert response.headers["X-Request-ID"] is set
    # and non-empty for each.
    
    resp_echo = client.post("/echo", json={"message": "test header"})
    assert "X-Request-ID" in resp_echo.headers
    assert resp_echo.headers["X-Request-ID"] != ""
    
    resp_sum = client.get("/sum", params={"a": 5, "b": 5})
    assert "X-Request-ID" in resp_sum.headers
    assert resp_sum.headers["X-Request-ID"] != ""