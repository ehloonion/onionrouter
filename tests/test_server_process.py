import os
import select
import socket
import subprocess
import sys
import time


SERVER_CODE = """
import sys
from onionrouter import msockets

class Rerouter:
    def run(self, addr):
        return "200 :"

msockets.daemonize_server(Rerouter(), "127.0.0.1", int(sys.argv[1]))
"""


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _wait_for_port(port):
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("onionrouter test server did not start")


def _python_executable():
    for candidate in (sys.executable, "/usr/bin/python3.13", "/usr/bin/python3"):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            if os.path.basename(os.path.realpath(candidate)) != "cursor":
                return candidate
    return sys.executable


def _start_server(port):
    env = os.environ.copy()
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["PYTHONPATH"] = repo + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [_python_executable(), "-c", SERVER_CODE, str(port)],
        env=env,
    )
    _wait_for_port(port)
    return proc


def _stop_server(proc):
    proc.terminate()
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)


def _child_pids(pid):
    children = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat", encoding="utf-8") as stat_file:
                fields = stat_file.read().split()
        except OSError:
            continue
        if len(fields) > 3 and fields[3] == str(pid):
            children.append((int(entry), fields[2]))
    return children


def _socket_targets(pid):
    targets = set()
    fd_dir = f"/proc/{pid}/fd"
    for name in os.listdir(fd_dir):
        try:
            target = os.readlink(os.path.join(fd_dir, name))
        except OSError:
            continue
        if target.startswith("socket:"):
            targets.add(target)
    return targets


def _listen_socket_target(port):
    port_hex = f"{port:04X}"
    with open("/proc/net/tcp", encoding="utf-8") as tcp_file:
        next(tcp_file)
        for line in tcp_file:
            fields = line.split()
            local_address, state, inode = fields[1], fields[3], fields[9]
            if state == "0A" and local_address.endswith(":" + port_hex):
                return f"socket:[{inode}]"
    raise AssertionError(f"no listening socket found for port {port}")


def _query(port, payload=b"get user@example.com\n"):
    sock = socket.create_connection(("127.0.0.1", port), 2)
    sock.sendall(payload)
    reply = sock.makefile("r", encoding="utf-8").readline()
    return sock, reply


def test_connection_child_closes_inherited_listen_socket():
    port = _free_port()
    proc = _start_server(port)
    client = None
    try:
        client, reply = _query(port)
        assert reply.strip() == "200 :"

        children = []
        for _ in range(40):
            children = [
                child for child in _child_pids(proc.pid) if child[1] != "Z"
            ]
            if children:
                break
            time.sleep(0.05)
        assert children, "server did not start a connection child"

        listen_socket = _listen_socket_target(port)
        assert listen_socket in _socket_targets(proc.pid)
        child_pid, _state = children[0]
        assert listen_socket not in _socket_targets(child_pid)
    finally:
        if client is not None:
            client.close()
        _stop_server(proc)


def _parent_thread_count(pid):
    with open(f"/proc/{pid}/status", encoding="utf-8") as status_file:
        for line in status_file:
            if line.startswith("Threads:"):
                return int(line.split()[1])
    raise AssertionError(f"no thread count for pid {pid}")


def test_daemon_parent_stays_single_threaded():
    port = _free_port()
    proc = _start_server(port)
    client = None
    try:
        client, reply = _query(port)
        assert reply.strip() == "200 :"
        assert _parent_thread_count(proc.pid) == 1
    finally:
        if client is not None:
            client.close()
        _stop_server(proc)


def test_worker_start_failure_does_not_leave_client_waiting():
    port = _free_port()
    env = os.environ.copy()
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["PYTHONPATH"] = repo + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [_python_executable(), "-c", """
import multiprocessing
import os
import sys
from onionrouter import msockets

def fail_fork():
    raise OSError("simulated worker start failure")

def fail_start(self):
    raise OSError("simulated worker start failure")

os.fork = fail_fork
multiprocessing.Process.start = fail_start

class Rerouter:
    def run(self, addr):
        return "200 :"

msockets.daemonize_server(Rerouter(), "127.0.0.1", int(sys.argv[1]))
""", str(port)],
        env=env,
        stderr=subprocess.PIPE,
    )
    client = None
    try:
        _wait_for_port(port)
        client = socket.create_connection(("127.0.0.1", port), 2)
        client.settimeout(1)
        client.sendall(b"get user@example.com\n")
        try:
            reply = client.makefile("r", encoding="utf-8").readline()
        except socket.timeout:
            raise AssertionError("client waited after worker start failed")
        assert reply == "" or reply.startswith("400 ")
    finally:
        if client is not None:
            client.close()
        _stop_server(proc)


def test_daemon_answers_when_multiprocessing_defaults_to_forkserver(tmp_path):
    port = _free_port()
    config_path = tmp_path / "onionrouter.ini"
    config_path.write_text(
        open(
            os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "onionrouter",
                "configs",
                "onionrouter.ini",
            ),
            encoding="utf-8",
        ).read().replace(
            "hostname:            myself.net",
            "hostname:            example.com",
        ),
        encoding="utf-8",
    )
    env = os.environ.copy()
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["PYTHONPATH"] = repo + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [_python_executable(), "-c", """
import multiprocessing
multiprocessing.set_start_method("forkserver")
import sys
from onionrouter import msockets
from onionrouter.rerouter import OnionRouter

router = OnionRouter(sys.argv[2], sys.argv[3])
msockets.daemonize_server(router, "127.0.0.1", int(sys.argv[1]))
""", str(port), str(config_path), str(tmp_path)],
        env=env,
        stderr=subprocess.PIPE,
    )
    client = None
    try:
        _wait_for_port(port)
        client = socket.create_connection(("127.0.0.1", port), 2)
        client.settimeout(2)
        client.sendall(b"get user@example.com\n")
        reply = client.makefile("r", encoding="utf-8").readline()
        assert reply.strip() == "200 :"
    finally:
        if client is not None:
            client.close()
        _stop_server(proc)


DEBUG_SERVER_CODE = """
import sys
from onionrouter import msockets

class Rerouter:
    def run(self, addr):
        return "200 :"

def resolver(rerouter, conn):
    def callback(question, answer):
        print("[Q]:", question)
        print("[A]:", answer)
    msockets.resolve(rerouter, conn, resolve_callback=callback)

msockets.daemonize_server(
    Rerouter(), "127.0.0.1", int(sys.argv[1]), resolver=resolver
)
"""


def _start_debug_server(port):
    env = os.environ.copy()
    env.pop("PYTHONUNBUFFERED", None)
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env["PYTHONPATH"] = repo + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.Popen(
        [_python_executable(), "-c", DEBUG_SERVER_CODE, str(port)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    _wait_for_port(port)
    return proc


def _read_debug_output(proc, needle, timeout=2):
    deadline = time.time() + timeout
    output = ""
    fd = proc.stdout.fileno()
    os.set_blocking(fd, False)
    while time.time() < deadline:
        ready, _, _ = select.select([fd], [], [], 0.1)
        if not ready:
            continue
        try:
            chunk = os.read(fd, 4096)
        except BlockingIOError:
            continue
        if not chunk:
            break
        output += chunk.decode()
        if needle in output:
            return output
    return output


def test_debug_output_is_flushed_when_connection_child_exits():
    port = _free_port()
    proc = _start_debug_server(port)
    client = None
    try:
        client, reply = _query(port)
        assert reply.strip() == "200 :"
        client.close()
        client = None
        output = _read_debug_output(proc, "[A]: 200 :")
        assert "[Q]: get user@example.com" in output
        assert "[A]: 200 :" in output
    finally:
        if client is not None:
            client.close()
        _stop_server(proc)


def test_debug_output_is_visible_while_connection_stays_open():
    port = _free_port()
    proc = _start_debug_server(port)
    client = None
    try:
        client, reply = _query(port)
        assert reply.strip() == "200 :"
        output = _read_debug_output(proc, "[A]: 200 :")
        assert "[Q]: get user@example.com" in output
        assert "[A]: 200 :" in output
    finally:
        if client is not None:
            client.close()
        _stop_server(proc)


def test_finished_connection_children_are_reaped():
    port = _free_port()
    proc = _start_server(port)
    try:
        for _ in range(12):
            sock, reply = _query(port)
            assert reply.strip() == "200 :"
            sock.close()

        deadline = time.time() + 2
        zombies = ["pending"]
        while time.time() < deadline:
            zombies = [pid for pid, state in _child_pids(proc.pid) if state == "Z"]
            if not zombies:
                break
            time.sleep(0.05)
        assert zombies == []
    finally:
        _stop_server(proc)
