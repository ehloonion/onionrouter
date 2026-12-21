import socket

from onionrouter import msockets


class FakeRerouter:
    def run(self, addr):
        if addr == "user@example.com":
            return "200 smtptor:[example.onion]"
        if addr == "example.com":
            return "200 smtptor:[example.onion]"
        if addr == "local@example.org":
            return "200 :"
        return "500 Not found"


def test_resolve_strips_get_prefix_and_handles_multiple_queries():
    server_sock, client_sock = socket.socketpair()

    queries_logged = []

    def callback(q, a):
        queries_logged.append((q, a))

    stream = b"get user@example.com\nget local@example.org\nget *\nget invalid\n"
    client_sock.sendall(stream)
    client_sock.shutdown(socket.SHUT_WR)

    rerouter = FakeRerouter()
    msockets.resolve(rerouter, server_sock, resolve_callback=callback)

    replies = []
    f = client_sock.makefile('r', encoding='utf-8')
    for line in f:
        replies.append(line.strip())

    assert replies == [
        "200 smtptor:[example.onion]",
        "200 :",
        "500 Request key is not an email address",
        "500 Not found",
    ]
    assert queries_logged[0] == ("get user@example.com", "200 smtptor:[example.onion]")
    assert queries_logged[1] == ("get local@example.org", "200 :")

    client_sock.close()

def test_resolve_tabs_and_empty_queries():
    server_sock, client_sock = socket.socketpair()

    stream = b"get\tuser@example.com\n\n   \nget\nget *\n"
    client_sock.sendall(stream)
    client_sock.shutdown(socket.SHUT_WR)

    rerouter = FakeRerouter()
    msockets.resolve(rerouter, server_sock)

    replies = []
    f = client_sock.makefile('r', encoding='utf-8')
    for line in f:
        replies.append(line.strip())

    assert replies == [
        "200 smtptor:[example.onion]",
        "500 Request key is not an email address",
        "500 Request key is not an email address",
    ]
    client_sock.close()


def test_resolve_rerouter_exception_returns_400():
    server_sock, client_sock = socket.socketpair()

    class ExplodingRerouter:
        def run(self, addr):
            raise ValueError("Something went wrong")

    client_sock.sendall(b"get fail@example.com\n")
    client_sock.shutdown(socket.SHUT_WR)

    msockets.resolve(ExplodingRerouter(), server_sock)

    f = client_sock.makefile('r', encoding='utf-8')
    reply = f.readline().strip()
    assert reply.startswith("400 Temporary lookup error: Something went wrong")
    client_sock.close()


def test_resolve_sanitizes_error_text_and_keeps_connection():
    server_sock, client_sock = socket.socketpair()

    class FlakyRerouter:
        def run(self, addr):
            if addr == "fail@example.com":
                raise ValueError("bad\nreply\rtext")
            return "200 :"

    client_sock.sendall(b"get fail@example.com\nget ok@example.com\n")
    client_sock.shutdown(socket.SHUT_WR)

    msockets.resolve(FlakyRerouter(), server_sock)

    f = client_sock.makefile("r", encoding="utf-8")
    first = f.readline()
    second = f.readline()
    assert first.endswith("\n")
    assert "\n" not in first[:-1]
    assert "\r" not in first
    assert first.startswith("400 Temporary lookup error:")
    assert "bad reply text" in first
    assert second.strip() == "200 :"
    client_sock.close()
