"""Transport tests for cashfree_pg that do not need an API key.

They stand up a local HTTP server and drive the SDK's own REST layer through it,
so they exercise the urllib3 code path that the dependency cap is supposed to
protect. Run them with any urllib3 2.x:

    pip install cashfree_pg==6.0.7 pytest
    pytest -q test_transport_urllib3.py
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import urllib3

from cashfree_pg.configuration import Configuration
from cashfree_pg.exceptions import BadRequestException
from cashfree_pg.rest import RESTClientObject


class Handler(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *args):
        pass

    def _read(self):
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def _send(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        Handler.seen.append(("GET", self.path, self.headers.get("x-client-id"), b""))
        self._send(200, {"path": self.path, "cf_payment_id": "123"})

    def do_POST(self):
        body = self._read()
        Handler.seen.append(("POST", self.path, self.headers.get("x-client-id"), body))
        self._send(200, {"order_id": "order_1", "status": "ACTIVE"})

    def do_DELETE(self):
        Handler.seen.append(("DELETE", self.path, self.headers.get("x-client-id"), b""))
        self._send(400, {"message": "nope", "code": "bad_request"})


@pytest.fixture(scope="module")
def server():
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:{}".format(httpd.server_port)
    httpd.shutdown()


@pytest.fixture
def client():
    return RESTClientObject(Configuration())


def test_urllib3_major_version_is_what_the_cap_forbids():
    """The cap in setup.py keeps every install on urllib3 2.0.x."""
    assert urllib3.__version__.startswith("2.")


def test_get_returns_parsed_body(client, server):
    response = client.request("GET", server + "/pg/orders/order_1", headers={"x-client-id": "test"})
    assert response.status == 200
    assert json.loads(response.data)["cf_payment_id"] == "123"
    assert Handler.seen[-1][:2] == ("GET", "/pg/orders/order_1")


def test_query_string_reaches_the_server(client, server):
    client.request(
        "GET", server + "/pg/orders?limit=10&status=PAID", headers={"x-client-id": "test"}
    )
    assert Handler.seen[-1][1] == "/pg/orders?limit=10&status=PAID"


def test_post_sends_the_json_body(client, server):
    body = {"order_id": "order_1", "order_amount": 10.5}
    response = client.request("POST", server + "/pg/orders", body=body, headers={"x-client-id": "test"})
    assert response.status == 200
    sent = json.loads(Handler.seen[-1][3])
    assert sent == body


def test_error_status_raises_the_sdk_exception(client, server):
    with pytest.raises(BadRequestException) as excinfo:
        client.request("DELETE", server + "/pg/orders/order_1", headers={"x-client-id": "test"})
    assert excinfo.value.status == 400


def test_connection_pool_survives_many_requests(client, server):
    for _ in range(20):
        assert client.request("GET", server + "/pg/health", headers={"x-client-id": "test"}).status == 200
