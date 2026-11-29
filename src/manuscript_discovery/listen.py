"""Bind the Unix socket directly because Uvicorn's uds option sets mode 0666."""

import os
import socket
import stat
from pathlib import Path

SOCKET_MODE = 0o660


def bind_unix_socket(path: Path, mode: int = SOCKET_MODE) -> socket.socket:
    """Bind with restrictive permissions from creation; replace only stale sockets."""
    path = Path(path)
    if not path.parent.is_dir():
        raise FileNotFoundError(
            f"{path.parent} does not exist (systemd's RuntimeDirectory= creates it)"
        )
    _remove_if_stale(path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    previous = os.umask(0o777 & ~mode)
    try:
        sock.bind(str(path))
    except BaseException:
        sock.close()
        raise
    finally:
        os.umask(previous)
    return sock


def _remove_if_stale(path: Path) -> None:
    try:
        st = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISSOCK(st.st_mode):
        raise FileExistsError(
            f"{path} exists and is not a socket; refusing to remove it"
        )
    probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        probe.connect(str(path))
    except (ConnectionRefusedError, FileNotFoundError):
        path.unlink(missing_ok=True)
    else:
        raise OSError(f"another process is already listening on {path}")
    finally:
        probe.close()
