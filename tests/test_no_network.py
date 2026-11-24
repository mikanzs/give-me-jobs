"""No test reaches the internet: a real network request fails loudly, while the loopback address stays usable."""
import socket

import httpx
import pytest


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
