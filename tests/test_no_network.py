"""No test reaches the internet: a real network request fails loudly, while the loopback address stays usable.

That holds for `gmj` run as a program too: its requests go to a proxy address where nothing listens."""
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from helpers import gmj

UNREACHABLE = "http://192.0.2.1/careers/42"  # a documentation address: a broken guard still reaches nothing real


@pytest.mark.slow
def test_gmj_run_as_a_program_fails_fast_on_a_real_network_request(workspace):
    started = time.monotonic()
    done = gmj("add", UNREACHABLE, "--company", "Nowhere Co")

    assert done.returncode != 0
    assert "Could not fetch" in " ".join((done.stdout + done.stderr).split())
    assert time.monotonic() - started < 15  # refused at once, not left to wait for its 25-second timeout


class _JobPage(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"<html><title>Product Manager</title><body>Remote in Brazil.</body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.mark.slow
def test_gmj_run_as_a_program_still_reaches_the_loopback_address(workspace):
    server = HTTPServer(("127.0.0.1", 0), _JobPage)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        done = gmj("add", f"http://127.0.0.1:{server.server_port}/jobs/7", "--company", "Local Co")
    finally:
        server.shutdown()

    assert done.returncode == 0, done.stderr
    assert "Local Co — Product Manager" in done.stdout


def test_a_real_network_request_fails_loudly(network_requests):
    with pytest.raises(Exception, match="real network request"):
        httpx.get("https://example.com/")
    with pytest.raises(Exception, match="real network request"), socket.socket() as sock:
        sock.settimeout(0.5)
        sock.connect(("192.0.2.1", 80))  # a documentation address: a broken guard still reaches nothing real
    assert [host for host, _ in network_requests] == ["example.com", "192.0.2.1"]
    network_requests.clear()  # the refusal is what this test is about


def test_the_loopback_address_stays_reachable(network_requests):
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        assert socket.getaddrinfo("localhost", port)
        with socket.create_connection(("127.0.0.1", port), timeout=2), server.accept()[0] as peer:
            assert peer.getsockname()[0] == "127.0.0.1"
    assert network_requests == []
