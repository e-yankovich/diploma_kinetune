"""Prometheus metrics: endpoint, labels with route templates, privacy."""

from prometheus_client import REGISTRY


def requests_total(method: str, path: str, status: str) -> float:
    value = REGISTRY.get_sample_value(
        "kinetune_http_requests_total", {"method": method, "path": path, "status": status}
    )
    return value or 0.0


class TestMetrics:
    def test_metrics_endpoint_returns_prometheus_text(self, client):
        response = client.get("/metrics")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/plain")
        assert "kinetune_app_info" in response.text
        assert "process_cpu_seconds_total" in response.text or "python_info" in response.text

    def test_requests_are_counted_by_route_template(self, client):
        before = requests_total("GET", "/api/v1/exercises/{exercise_id}", "200")
        assert client.get("/api/v1/exercises/1").status_code == 200
        after = requests_total("GET", "/api/v1/exercises/{exercise_id}", "200")
        assert after == before + 1

    def test_unknown_paths_share_one_label(self, client):
        before = requests_total("GET", "unmatched", "404")
        client.get("/no/such/path/123")
        client.get("/another/random/path")
        assert requests_total("GET", "unmatched", "404") == before + 2

    def test_metrics_requests_are_not_counted(self, client):
        client.get("/metrics")
        assert requests_total("GET", "/metrics", "200") == 0.0

    def test_metrics_endpoint_is_not_in_the_public_api(self, client):
        assert "/metrics" not in client.get("/openapi.json").json()["paths"]

    def test_no_client_address_in_the_metrics(self, client):
        client.get("/api/v1/exercises")
        assert "testclient" not in client.get("/metrics").text
