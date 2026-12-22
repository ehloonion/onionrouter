import atexit
import logging
import os
import select
import socket
import sys

from onionrouter import olib

logger = logging.getLogger(__name__)


def close_socket(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def one_line(text, limit=3900):
    cleaned = " ".join(str(text).split())
    if not cleaned:
        return "lookup error"
    return cleaned[:limit]


def resolve(rerouter, conn, resolve_callback=lambda q, a: (q, a)):
    try:
        # Use makefile so we read line-by-line according to tcp_table(5) protocol
        f = conn.makefile('r', encoding='utf-8', errors='replace')
        while True:
            line = f.readline()
            if not line:
                # Connection ended (client closed socket)
                break

            query = line.strip()
            if not query:
                continue

            # Postfix tcp_table protocol format: "get <key>"
            if query.startswith(("get ", "get\t")):
                key = query[4:].strip()
            elif query == "get":
                key = ""
            else:
                key = query

            if key == '*' or not key:
                result = "500 Request key is not an email address"
            else:
                try:
                    result = rerouter.run(key)
                except Exception as e:
                    logger.exception("Error executing lookup for key %s", key)
                    result = f"400 Temporary lookup error: {e}"

            result = one_line(result)
            resolve_callback(query, result)
            conn.sendall((f"{result}\n").encode())
    except OSError:
        pass
    except Exception as err:
        logger.exception("Unexpected error in connection handler")
        try:
            conn.sendall((f"500 {one_line(err)}\n").encode())
        except OSError:
            pass
    finally:
        close_socket(conn)


def _reap_exited_children():
    while True:
        try:
            pid, _status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        except InterruptedError:
            continue
        if pid == 0:
            return


def _serve_forked_connection(resolver, rerouter, conn, listen_sock):
    try:
        # Journal and pipes are block-buffered. Debug lines must appear
        # while Postfix keeps the connection open, and before os._exit().
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except (AttributeError, OSError, ValueError):
        pass
    try:
        listen_sock.close()
    except OSError:
        pass
    try:
        resolver(rerouter, conn)
    except Exception:
        logger.exception("Connection handler exited unexpectedly")
    finally:
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except OSError:
            pass
        # Skip inherited atexit handlers so the child cannot close the listener.
        os._exit(0)


def _abandon_client(conn):
    try:
        conn.sendall(b"400 Temporary lookup error: worker failed to start\n")
    except OSError:
        pass
    close_socket(conn)


def daemonize_server(rerouter, host, port, resolver=resolve):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    # Postfix can open multiple concurrent connections across daemons;
    # use a generous backlog
    sock.listen(128)
    atexit.register(close_socket, sock=sock)
    while True:
        conn = None
        try:
            _reap_exited_children()
            readable, _, _ = select.select([sock], [], [], 0.5)
            if not readable:
                continue
            conn, _address = sock.accept()
            # fork keeps the parent single-threaded and does not depend on
            # multiprocessing's default start method.
            pid = os.fork()
            if pid == 0:
                _serve_forked_connection(resolver, rerouter, conn, sock)
            # Parent must close the accepted socket so the child exit really
            # closes the client connection.
            conn.close()
            conn = None
        except KeyboardInterrupt:
            break
        except InterruptedError:
            continue
        except Exception:
            logger.exception("Error accepting client connection")
            if conn is not None:
                _abandon_client(conn)


def client(host, port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    atexit.register(close_socket, sock=sock)
    try:
        f = sock.makefile('r', encoding='utf-8', errors='replace')
        while True:
            addr = olib.cross_input("Enter an email address: ")
            if not addr:
                continue
            if not (addr.startswith(("get ", "get\t"))):
                payload = f"get {addr}\n"
            else:
                payload = f"{addr}\n"
            sock.sendall(payload.encode('utf-8'))
            reply = f.readline()
            if not reply:
                print("Server closed connection")
                break
            print(reply.strip())
    except (OSError, KeyboardInterrupt):
        pass
