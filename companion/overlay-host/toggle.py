"""Toggle a running Keybard Overlay from a desktop shortcut."""
import sys

from keybard_host.control_socket import send_toggle


if __name__ == '__main__':
    try:
        send_toggle()
    except (OSError, RuntimeError) as error:
        print(f'Could not toggle Keybard Overlay: {error}', file=sys.stderr)
        raise SystemExit(1)
