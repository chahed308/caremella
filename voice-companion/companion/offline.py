"""Hard offline mode.

`enforce()` must run before any model library is imported. It:
  * sets the offline / no-telemetry switches honoured by Hugging Face,
    CTranslate2 tooling and others, so nothing tries to fetch or phone home;
  * replaces socket connect / DNS lookup so any attempt to reach an IP
    network (including localhost) raises NetworkBlockedError.

The companion needs no sockets at all: models run in-process and the piper
subprocess talks over pipes. Unix-domain sockets (used by some audio stacks)
remain allowed because they cannot leave the machine.
"""
from __future__ import annotations

import os
import socket

OFFLINE_ENV = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_DATASETS_OFFLINE": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "DO_NOT_TRACK": "1",
}

_LOCAL_FAMILIES = {getattr(socket, "AF_UNIX", None)} - {None}
_installed = False
_originals: dict[str, object] = {}


class NetworkBlockedError(OSError):
    """Raised when code tries to open a network connection."""


def _deny(what: str):
    raise NetworkBlockedError(
        f"Blocked network access ({what}): the companion runs fully offline."
    )


def _guarded_connect(self, address):
    if self.family not in _LOCAL_FAMILIES:
        _deny(f"connect to {address!r}")
    return _originals["connect"](self, address)


def _guarded_connect_ex(self, address):
    if self.family not in _LOCAL_FAMILIES:
        _deny(f"connect to {address!r}")
    return _originals["connect_ex"](self, address)


def _guarded_sendto(self, *args):
    if self.family not in _LOCAL_FAMILIES:
        _deny("sendto")
    return _originals["sendto"](self, *args)


def _guarded_getaddrinfo(host, *args, **kwargs):
    _deny(f"DNS lookup of {host!r}")


def _guarded_create_connection(address, *args, **kwargs):
    _deny(f"connect to {address!r}")


def enforce() -> None:
    global _installed
    os.environ.update(OFFLINE_ENV)
    if _installed:
        return
    _originals.update(
        connect=socket.socket.connect,
        connect_ex=socket.socket.connect_ex,
        sendto=socket.socket.sendto,
        getaddrinfo=socket.getaddrinfo,
        create_connection=socket.create_connection,
    )
    socket.socket.connect = _guarded_connect
    socket.socket.connect_ex = _guarded_connect_ex
    socket.socket.sendto = _guarded_sendto
    socket.getaddrinfo = _guarded_getaddrinfo
    socket.create_connection = _guarded_create_connection
    _installed = True


def release() -> None:
    """Undo `enforce()` (used by tests only)."""
    global _installed
    if not _installed:
        return
    socket.socket.connect = _originals["connect"]
    socket.socket.connect_ex = _originals["connect_ex"]
    socket.socket.sendto = _originals["sendto"]
    socket.getaddrinfo = _originals["getaddrinfo"]
    socket.create_connection = _originals["create_connection"]
    _installed = False


def is_enforced() -> bool:
    return _installed
