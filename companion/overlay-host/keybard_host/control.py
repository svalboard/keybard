"""A private per-user socket (Linux) or named pipe (Windows) for desktop shortcut commands."""
import os
from pathlib import Path
import socket
import stat
import sys

from PySide6.QtCore import QObject, QSocketNotifier

from .control_socket import control_pipe_name, control_socket_path


class ControlServer(QObject):
    def __init__(self, callback, parent=None):
        super().__init__(parent)
        self.callback = callback
        self.error = None
        self._socket = None
        self._notifier = None
        self._path = None
        self._inode = None
        self._server = None
        if sys.platform == 'linux':
            self._start()
        elif sys.platform == 'win32':
            self._start_windows()

    def _start_windows(self):
        from PySide6.QtNetwork import QLocalServer
        self._server = QLocalServer(self)
        # Only this user may connect, as the Linux socket's 0600.
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._accept)
        if not self._server.listen(control_pipe_name()):
            self.error = f'Could not enable the Windows toggle command: {self._server.errorString()}'
            self.close()

    def _accept(self):
        while (connection := self._server.nextPendingConnection()) is not None:
            connection.readyRead.connect(lambda c=connection: self._read(c))
            connection.disconnected.connect(connection.deleteLater)
            self._read(connection)  # the sender may have written and gone already

    def _read(self, connection):
        if connection.bytesAvailable() < len(b'toggle'):
            return
        if bytes(connection.read(64)) == b'toggle':
            self.callback()
        connection.abort()
        connection.deleteLater()

    def _start(self):
        try:
            path = control_socket_path()
            directory = path.parent
            directory.mkdir(mode=0o700, exist_ok=True)
            details = directory.lstat()
            if not stat.S_ISDIR(details.st_mode) or details.st_uid != os.getuid() or details.st_mode & 0o077:
                raise RuntimeError('The overlay runtime directory must be private to this user')

            try:
                existing = path.lstat()
            except FileNotFoundError:
                existing = None
            if existing is not None:
                if not stat.S_ISSOCK(existing.st_mode) or existing.st_uid != os.getuid():
                    raise RuntimeError('The overlay control path already exists and is not a private socket')
                path.unlink()

            self._path = path
            self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self._socket.bind(str(path))
            self._inode = path.lstat().st_ino
            os.chmod(path, 0o600)
            self._notifier = QSocketNotifier(self._socket.fileno(), QSocketNotifier.Type.Read, self)
            self._notifier.activated.connect(self._receive)
        except (OSError, RuntimeError) as error:
            self.error = f'Could not enable the Linux toggle command: {error}'
            self.close()

    def _receive(self, *_):
        try:
            message = self._socket.recv(64)
        except OSError:
            return
        if message == b'toggle':
            self.callback()

    def close(self):
        if self._server is not None:
            self._server.close()
            self._server = None
        if self._notifier is not None:
            self._notifier.setEnabled(False)
            self._notifier.deleteLater()
            self._notifier = None
        if self._socket is not None:
            self._socket.close()
            self._socket = None
        if self._path is not None:
            try:
                details = self._path.lstat()
                if stat.S_ISSOCK(details.st_mode) and details.st_uid == os.getuid() and details.st_ino == self._inode:
                    self._path.unlink()
            except FileNotFoundError:
                pass
            self._path = None
            self._inode = None
