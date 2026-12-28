"""Standard-library-only address and sender for the overlay control socket (Linux) or pipe (Windows)."""
import getpass
import os
from pathlib import Path
import socket
import stat
import sys
import tempfile


SOCKET_DIRECTORY = 'keybard-overlay'
SOCKET_NAME = 'control.sock'


def control_pipe_name():
    """Windows: the named pipe's name. Pipes share one namespace, so it carries the user name."""
    return f'keybard-overlay-control-{getpass.getuser()}'


def control_socket_path():
    if sys.platform != 'linux':
        raise RuntimeError('The overlay toggle command is supported on Linux and Windows')
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if runtime:
        runtime_path = Path(runtime)
        details = runtime_path.stat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != os.getuid():
            raise RuntimeError('XDG_RUNTIME_DIR is not owned by this user')
    else:
        runtime_path = Path(tempfile.gettempdir()) / f'keybard-overlay-runtime-{os.getuid()}'
        runtime_path.mkdir(mode=0o700, exist_ok=True)
        details = runtime_path.lstat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != os.getuid() or details.st_mode & 0o077:
            raise RuntimeError('The fallback runtime directory must be private to this user')
    return runtime_path / SOCKET_DIRECTORY / SOCKET_NAME


def send_toggle():
    if sys.platform == 'win32':
        with open(rf'\\.\pipe\{control_pipe_name()}', 'wb', buffering=0) as pipe:
            pipe.write(b'toggle')
        return
    path = control_socket_path()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
        channel.sendto(b'toggle', str(path))
