import socket

import pytest

from companion import offline


@pytest.fixture
def guard():
    offline.enforce()
    yield
    offline.release()


def test_blocks_tcp_udp_and_dns(guard):
    with pytest.raises(offline.NetworkBlockedError):
        socket.create_connection(("example.com", 443))
    with pytest.raises(offline.NetworkBlockedError):
        socket.getaddrinfo("example.com", 443)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    with pytest.raises(offline.NetworkBlockedError):
        s.connect(("127.0.0.1", 80))
    s.close()
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    with pytest.raises(offline.NetworkBlockedError):
        u.sendto(b"x", ("8.8.8.8", 53))
    u.close()


def test_sets_offline_env(guard):
    import os

    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert os.environ["HF_HUB_DISABLE_TELEMETRY"] == "1"


def test_unix_sockets_still_work(guard, tmp_path):
    a, b = socket.socketpair(socket.AF_UNIX)
    a.sendall(b"ok")
    assert b.recv(2) == b"ok"
    a.close(), b.close()
