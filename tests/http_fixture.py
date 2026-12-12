"""Synthetic HTTP routes that exercise the real client on a loopback socket."""

import json
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit


@dataclass
class Reply:
    status: int = 200
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)
    delay: float = 0
    disconnect: bool = False


@dataclass
class Request:
    method: str
    path: str
    query: dict[str, list[str]]
    body: Any
    authorization: str | None


class LocalAPI:
    def __init__(self, route, tls: ssl.SSLContext | None = None):
        self.requests: list[Request] = []
        self.errors: list[Exception] = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def dispatch(handler):
                length = int(handler.headers.get("Content-Length", "0"))
                body = json.loads(handler.rfile.read(length)) if length else None
                path = urlsplit(handler.path)
                request = Request(
                    handler.command,
                    path.path,
                    parse_qs(path.query),
                    body,
                    handler.headers.get("Authorization"),
                )
                self.requests.append(request)
                try:
                    reply = route(request)
                except Exception as error:
                    self.errors.append(error)
                    reply = Reply(500)
                if reply.delay:
                    time.sleep(reply.delay)
                if reply.disconnect:
                    handler.connection.shutdown(socket.SHUT_RDWR)
                    handler.close_connection = True
                    return
                try:
                    data = reply.body if isinstance(reply.body, bytes) else json.dumps(reply.body).encode()
                    handler.send_response(reply.status)
                    handler.send_header("Content-Length", str(len(data)))
                    if "Content-Type" not in reply.headers:
                        handler.send_header("Content-Type", "application/json")
                    for name, value in reply.headers.items():
                        handler.send_header(name, value)
                    handler.end_headers()
                    handler.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    handler.close_connection = True

            do_GET = do_POST = dispatch

            def handle(self):
                try:
                    super().handle()
                except ConnectionResetError:
                    # An error response can be closed by the client before its body is consumed.
                    self.close_connection = True

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        if tls:
            self.server.socket = tls.wrap_socket(self.server.socket, server_side=True)
        scheme = "https" if tls else "http"
        self.url = f"{scheme}://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, *_):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        if exc_type is None and self.errors:
            raise self.errors[0]
