"""A page server of the tests' own, on a free port, for Surface to load.

Surface(port) opens http://127.0.0.1:<port>/ at once. The real Host serves on 5178, so a test
that passed 5178 would load (and send to) whatever Keybard Host is running on this machine.
"""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST_PORT = 5178


class _Page(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'<!doctype html><title>test</title>'
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def start_page_server(test_case):
    """Serve a blank page on a free port until test_case's class ends; returns the port."""
    server = ThreadingHTTPServer(('127.0.0.1', 0), _Page)
    port = server.server_address[1]
    if port == HOST_PORT:
        server.server_close()
        raise RuntimeError('free port came back as the Host port')
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def stop():
        server.shutdown(); server.server_close()
    test_case.addClassCleanup(stop)
    return port
