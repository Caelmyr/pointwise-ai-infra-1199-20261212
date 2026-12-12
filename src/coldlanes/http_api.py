"""Standard-library JSON API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from urllib.parse import urlparse


ROUTES = (
    ("GET", "/healthz"),
    ("GET", "/routes"),
    ("GET", "/v1/config"),
    ("POST", "/v1/configure"),
    ("POST", "/v1/pairs"),
    ("GET", "/v1/report"),
    ("POST", "/v1/release/prepare"),
    ("POST", "/v1/release"),
    ("POST", "/v1/release/complete"),
    ("POST", "/v1/claims"),
    ("GET", "/v1/certificates/{id}"),
    ("GET", "/v1/audit"),
    ("GET", "/v1/snapshot"),
)


def handler_for(workbench):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def send_json(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def payload(self):
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1_048_576:
                raise ValueError("request body is too large")
            value = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(value, dict):
                raise ValueError("request must be an object")
            return value

        def do_GET(self):
            path = urlparse(self.path).path
            try:
                if path == "/healthz":
                    return self.send_json(200, {"status": "ok"})
                if path == "/routes":
                    return self.send_json(200, {
                        "routes": [{"method": method, "path": route}
                                   for method, route in ROUTES]
                    })
                if path == "/v1/config":
                    with workbench.lock:
                        return self.send_json(200, {
                            "strategy": workbench.strategy,
                            "history": workbench.config_history(),
                        })
                if path == "/v1/report":
                    with workbench.lock:
                        return self.send_json(200, workbench.report())
                if path == "/v1/audit":
                    with workbench.lock:
                        return self.send_json(200, workbench.audit())
                if path == "/v1/snapshot":
                    with workbench.lock:
                        return self.send_json(200, workbench.snapshot())
                if path.startswith("/v1/certificates/"):
                    certificate_id = path.rsplit("/", 1)[-1]
                    with workbench.lock:
                        return self.send_json(200, workbench.certificate(certificate_id))
                return self.send_json(404, {"error": "not found"})
            except Exception as error:
                return self.send_json(400, {"error": str(error), "reason": getattr(error, "reason", "bad-request")})

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                data = self.payload()
                if path == "/v1/configure":
                    with workbench.lock:
                        result = workbench.configure(
                            data["rule_version"], data["min_pairs"], data["lanes"],
                            data.get("condition", "transit"),
                        )
                elif path == "/v1/pairs":
                    with workbench.lock:
                        result = workbench.ingest(data["pairs"])
                elif path == "/v1/release/prepare":
                    with workbench.lock:
                        result = workbench.prepare_release()
                elif path == "/v1/release":
                    with workbench.lock:
                        result = workbench.release()
                elif path == "/v1/release/complete":
                    with workbench.lock:
                        result = workbench.release_complete()
                elif path == "/v1/claims":
                    with workbench.lock:
                        result = workbench.claim(data)
                else:
                    return self.send_json(404, {"error": "not found"})
                return self.send_json(200, result)
            except Exception as error:
                return self.send_json(400, {"error": str(error), "reason": getattr(error, "reason", "bad-request")})

    return Handler


def serve(workbench, host="127.0.0.1", port=24363):
    server = ThreadingHTTPServer((host, port), handler_for(workbench))
    try:
        server.serve_forever()
    finally:
        server.server_close()

