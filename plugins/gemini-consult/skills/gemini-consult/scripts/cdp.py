"""Minimal Chrome DevTools Protocol client over a hand-rolled websocket (standard library only).

Used by backend_web.py. Supports: the RFC 6455 client handshake (Sec-WebSocket-Key/Accept), masked text
frames (any length), fragmented and large (126/127 length) incoming frames, ping/pong, close; request/response
matching by id with events queued for `wait_event`; flattened target sessions (Target.attachToTarget).
Single-threaded: `send` reads the socket until its own reply arrives and queues every event it sees on the way.
"""
from __future__ import annotations

import base64
import collections
import hashlib
import json
import os
import socket
import struct
import time
import urllib.parse

_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class CDPError(Exception):
    """A protocol error reply, a closed socket, or a malformed stream."""


def _mask(data: bytes, key: bytes) -> bytes:
    n = len(data)
    if not n:
        return b""
    k = (key * (n // 4 + 1))[:n]
    return (int.from_bytes(data, "big") ^ int.from_bytes(k, "big")).to_bytes(n, "big")


def encode_frame(opcode: int, payload: bytes, mask: bool = True) -> bytes:
    """One final frame. Client frames must be masked."""
    head = bytes([0x80 | opcode])
    n = len(payload)
    mbit = 0x80 if mask else 0
    if n < 126:
        head += bytes([mbit | n])
    elif n < 1 << 16:
        head += bytes([mbit | 126]) + struct.pack(">H", n)
    else:
        head += bytes([mbit | 127]) + struct.pack(">Q", n)
    if mask:
        key = os.urandom(4)
        return head + key + _mask(payload, key)
    return head + payload


class WebSocket:
    def __init__(self, url: str, timeout: float = 10.0):
        u = urllib.parse.urlparse(url)
        if u.scheme != "ws":
            raise CDPError(f"only ws:// urls are supported: {url}")
        self.sock = socket.create_connection((u.hostname, u.port or 80), timeout=timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._buf = bytearray()
        self._frag = bytearray()
        self._frag_op = 0
        self.closed = False
        key = base64.b64encode(os.urandom(16)).decode()
        path = u.path or "/"
        if u.query:
            path += "?" + u.query
        req = (f"GET {path} HTTP/1.1\r\nHost: {u.hostname}:{u.port or 80}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        deadline = time.monotonic() + timeout
        while b"\r\n\r\n" not in self._buf:
            self._recv_more(deadline)
        head, _, rest = bytes(self._buf).partition(b"\r\n\r\n")
        self._buf = bytearray(rest)
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise CDPError(f"websocket handshake refused: {lines[0]}")
        hdrs = {}
        for line in lines[1:]:
            k, _, v = line.partition(":")
            hdrs[k.strip().lower()] = v.strip()
        want = base64.b64encode(hashlib.sha1((key + _GUID).encode()).digest()).decode()
        if hdrs.get("sec-websocket-accept") != want:
            raise CDPError("websocket handshake: bad Sec-WebSocket-Accept")

    def _recv_more(self, deadline: float) -> None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("websocket read timed out")
        self.sock.settimeout(remaining)
        try:
            chunk = self.sock.recv(1 << 20)
        except socket.timeout:
            raise TimeoutError("websocket read timed out") from None
        if not chunk:
            self.closed = True
            raise CDPError("websocket closed by peer")
        self._buf += chunk

    def _parse_frame(self):
        b = self._buf
        if len(b) < 2:
            return None
        fin, op = bool(b[0] & 0x80), b[0] & 0x0F
        masked, ln, off = bool(b[1] & 0x80), b[1] & 0x7F, 2
        if ln == 126:
            if len(b) < 4:
                return None
            ln, off = struct.unpack(">H", bytes(b[2:4]))[0], 4
        elif ln == 127:
            if len(b) < 10:
                return None
            ln, off = struct.unpack(">Q", bytes(b[2:10]))[0], 10
        key = b""
        if masked:
            if len(b) < off + 4:
                return None
            key, off = bytes(b[off:off + 4]), off + 4
        if len(b) < off + ln:
            return None
        payload = bytes(b[off:off + ln])
        del b[:off + ln]
        return fin, op, (_mask(payload, key) if masked else payload)

    def send_frame(self, opcode: int, payload: bytes) -> None:
        self.sock.settimeout(60)
        self.sock.sendall(encode_frame(opcode, payload))

    def send_text(self, text: str) -> None:
        self.send_frame(1, text.encode())

    def recv_message(self, deadline: float) -> str:
        """The next complete text/binary message (control frames are handled on the way)."""
        while True:
            fr = self._parse_frame()
            if fr is None:
                self._recv_more(deadline)
                continue
            fin, op, payload = fr
            if op == 9:  # ping
                self.send_frame(10, payload)
            elif op == 10:  # pong
                pass
            elif op == 8:  # close
                self.closed = True
                try:
                    self.send_frame(8, payload[:2])
                except OSError:
                    pass
                raise CDPError("websocket closed by peer")
            else:
                if op in (1, 2):
                    self._frag, self._frag_op = bytearray(payload), op
                elif op == 0:
                    self._frag += payload
                else:
                    raise CDPError(f"unexpected websocket opcode {op}")
                if fin:
                    data, self._frag = bytes(self._frag), bytearray()
                    return data.decode("utf-8", "replace")

    def close(self) -> None:
        if not self.closed:
            try:
                self.send_frame(8, struct.pack(">H", 1000))
            except OSError:
                pass
        self.closed = True
        try:
            self.sock.close()
        except OSError:
            pass


class CDP:
    def __init__(self, ws_url: str, timeout: float = 10.0):
        self.ws = WebSocket(ws_url, timeout)
        self._id = 0
        self.events: collections.deque = collections.deque()

    def close(self) -> None:
        self.ws.close()

    def _read_one(self, deadline: float):
        """Read one message; queue it if it is an event; return it if it is a reply."""
        msg = json.loads(self.ws.recv_message(deadline))
        if "id" in msg:
            return msg
        self.events.append(msg)
        return None

    def send(self, method: str, params: dict | None = None, session_id: str | None = None,
             timeout: float = 30.0) -> dict:
        self._id += 1
        mid = self._id
        msg = {"id": mid, "method": method, "params": params or {}}
        if session_id:
            msg["sessionId"] = session_id
        self.ws.send_text(json.dumps(msg))
        deadline = time.monotonic() + timeout
        while True:
            try:
                reply = self._read_one(deadline)
            except TimeoutError:
                raise TimeoutError(f"CDP {method}: no reply within {timeout:.0f}s") from None
            if reply is None or reply["id"] != mid:
                continue
            if "error" in reply:
                raise CDPError(f"{method}: {reply['error'].get('message')} ({reply['error'].get('code')})")
            return reply.get("result", {})

    def wait_event(self, method: str, session_id: str | None = None, timeout: float = 10.0,
                   predicate=None) -> dict | None:
        """Params of the next matching event (queued ones first), or None on timeout."""
        deadline = time.monotonic() + timeout
        while True:
            for ev in list(self.events):
                if ev.get("method") == method and (session_id is None or ev.get("sessionId") == session_id):
                    if predicate is None or predicate(ev.get("params", {})):
                        self.events.remove(ev)
                        return ev.get("params", {})
            try:
                self._read_one(deadline)
            except TimeoutError:
                return None

    # -- targets -----------------------------------------------------------------------------------------------

    def attach(self, target_id: str) -> str:
        return self.send("Target.attachToTarget", {"targetId": target_id, "flatten": True})["sessionId"]

    def create_tab(self, url: str) -> tuple[str, str]:
        """Open a new tab; returns (target_id, session_id)."""
        tid = self.send("Target.createTarget", {"url": url})["targetId"]
        return tid, self.attach(tid)

    def close_target(self, target_id: str) -> None:
        try:
            self.send("Target.closeTarget", {"targetId": target_id}, timeout=5)
        except (CDPError, TimeoutError, OSError):
            pass

    def pages(self) -> list[dict]:
        infos = self.send("Target.getTargets")["targetInfos"]
        return [i for i in infos if i.get("type") == "page"]
