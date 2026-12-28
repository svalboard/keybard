import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from keybard_host.control import ControlServer
from keybard_host.control_socket import SOCKET_DIRECTORY, SOCKET_NAME, send_toggle


class ControlTests(unittest.TestCase):
    @patch('keybard_host.control_socket.socket.socket')
    def test_toggle_command_sends_only_a_toggle_message(self, create_socket):
        channel = Mock()
        create_socket.return_value.__enter__.return_value = channel
        with tempfile.TemporaryDirectory() as runtime:
            with patch.dict(os.environ, {'XDG_RUNTIME_DIR': runtime}):
                send_toggle()
            channel.sendto.assert_called_once_with(
                b'toggle', f'{runtime}/{SOCKET_DIRECTORY}/{SOCKET_NAME}',
            )

    def test_start_and_close_own_only_the_private_control_socket(self):
        class FakeSocket:
            path = None

            def bind(self, path):
                self.path = path
                Path(path).touch()

            def fileno(self):
                return 9

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as runtime:
            fake_socket = FakeSocket()
            with (
                patch.dict(os.environ, {'XDG_RUNTIME_DIR': runtime}),
                patch('keybard_host.control.sys.platform', 'linux'),
                patch('keybard_host.control_socket.sys.platform', 'linux'),
                patch('keybard_host.control.stat.S_ISSOCK', return_value=True),
                patch('keybard_host.control.socket.socket', return_value=fake_socket),
                patch('keybard_host.control.QSocketNotifier'),
            ):
                server = ControlServer(lambda: None)
                path = Path(runtime) / SOCKET_DIRECTORY / SOCKET_NAME
                self.assertTrue(path.exists())
                server.close()
                self.assertFalse(path.exists())
                self.assertTrue(path.parent.is_dir())


if __name__ == '__main__':
    unittest.main()
