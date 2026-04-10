import os
import socket
import sys
import threading


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("usage: http_connect_proxy.py host port")

    target_host = sys.argv[1]
    target_port = int(sys.argv[2])
    proxy_host = os.getenv("HTTP_PROXY_HOST", "127.0.0.1")
    proxy_port = int(os.getenv("HTTP_PROXY_PORT", "7890"))

    sock = socket.create_connection((proxy_host, proxy_port), timeout=15)
    request = (
        f"CONNECT {target_host}:{target_port} HTTP/1.1\r\n"
        f"Host: {target_host}:{target_port}\r\n"
        "Proxy-Connection: Keep-Alive\r\n\r\n"
    )
    sock.sendall(request.encode("ascii"))

    response = b""
    while b"\r\n\r\n" not in response:
        chunk = sock.recv(4096)
        if not chunk:
            break
        response += chunk

    header = response.split(b"\r\n\r\n", 1)[0].decode("latin1", errors="replace")
    if " 200 " not in header:
        raise SystemExit(f"proxy connect failed: {header}")
    sock.settimeout(None)

    def pump_stdin() -> None:
        while True:
            data = sys.stdin.buffer.read(65536)
            if not data:
                try:
                    sock.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
                return
            sock.sendall(data)

    thread = threading.Thread(target=pump_stdin, daemon=True)
    thread.start()

    try:
        while True:
            data = sock.recv(65536)
            if not data:
                break
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
    finally:
        sock.close()
        os._exit(0)


if __name__ == "__main__":
    main()
