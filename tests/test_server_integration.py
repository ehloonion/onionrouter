import os
import socket
import subprocess

from tests.test_server_process import (
    _free_port,
    _python_executable,
    _stop_server,
    _wait_for_port,
)


SERVER_CODE = """
import sys
from onionrouter import msockets

class EchoRerouter:
    def run(self, addr):
        if addr == "user@test.onion":
            return "200 smtptor:[test.onion]"
        return "500 Not found"

msockets.daemonize_server(EchoRerouter(), "127.0.0.1", int(sys.argv[1]))
"""


def test_daemonize_server_end_to_end():
    port = _free_port()
    env = os.environ.copy()
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["PYTHONPATH"] = repo + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [_python_executable(), "-c", SERVER_CODE, str(port)],
        env=env,
    )
    client = None
    try:
        _wait_for_port(port)
        client = socket.create_connection(("127.0.0.1", port), 2)
        replies = client.makefile("r", encoding="utf-8")

        client.sendall(b"get user@test.onion\n")
        assert replies.readline().strip() == "200 smtptor:[test.onion]"

        client.sendall(b"get other@example.com\n")
        assert replies.readline().strip() == "500 Not found"

        client.sendall(b"get *\n")
        assert replies.readline().strip() == "500 Request key is not an email address"
    finally:
        if client is not None:
            client.close()
        _stop_server(proc)
