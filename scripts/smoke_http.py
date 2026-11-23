"""Exercise the real local HTTP server with demo data; no third-party requests."""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def request(path, data=None, method=None):
    payload = None if data is None else json.dumps(data).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=payload, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.load(response)


assert request("/health")["status"] == "ok"
for name in ("customer-service", "customer-service-hardened"):
    project = request("/templates/" + name)
    request("/projects/" + name, project, "PUT")
    assert request("/projects/" + name) == project
    report = request("/analyze", project, "POST")
    expected = {"open": 16} if name == "customer-service" else {"mitigated": 9, "open": 5, "reduced": 2}
    assert report["summary"] == expected
    print(name, report["summary"], report["active_severity"])
print("HTTP template/save/reload/analyze: PASS")
