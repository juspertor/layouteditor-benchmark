#!/usr/bin/env python3
"""Minimal client for layout --mcp. Used by the eval harness and ad-hoc probes."""

import json
import os
import select
import shutil
import subprocess
import sys
import threading
import time


def find_layout():
    """Return the LayoutEditor binary.

    LAYOUT_BIN wins when it is set. Otherwise look in the usual install
    locations, then on PATH. Point LAYOUT_BIN at the real binary, not at a
    start script that prints its own text.
    """
    env = (os.environ.get("LAYOUT_BIN") or "").strip()
    if env:
        return env
    candidates = []
    if sys.platform == "darwin":
        candidates.extend([
            "/Applications/layout.app/Contents/MacOS/layout",
            "/Applications/LayoutEditor.app/Contents/MacOS/layout",
        ])
    elif os.name != "nt":
        candidates.append("/opt/layout/bin/layout")
    for path in candidates:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    found = shutil.which("layout") or shutil.which("layout.exe")
    if found:
        return found
    return "layout"


LAYOUT = find_layout()


class McpError(Exception):
    pass


class ToolError(Exception):
    """The tool answered with isError; message is the error text."""


class Client:
    def __init__(self, gui=False, log=None):
        args = [LAYOUT, "--mcp"] + (["--mcpgui"] if gui else [])
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, bufsize=0)
        self.buf = b""
        self.err = []
        self.next_id = 1
        self.log = log
        threading.Thread(target=self._drain, daemon=True).start()
        init = self.request("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "le-mcpclient", "version": "1"}}, timeout=90)
        self.instructions = init.get("instructions", "")
        self.notify("notifications/initialized")

    def _drain(self):
        while True:
            chunk = self.proc.stderr.read(4096)
            if not chunk:
                break
            self.err.append(chunk)

    def stderr_text(self):
        return b"".join(self.err).decode("utf-8", "replace")

    def _send(self, obj):
        self.proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def notify(self, method, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)

    def _read(self, timeout):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                if line.strip():
                    return json.loads(line.decode("utf-8"))
                continue
            ready, _, _ = select.select([self.proc.stdout], [], [], 0.2)
            if self.proc.poll() is not None and not ready:
                raise McpError("layout exited %s: %s" % (self.proc.returncode, self.stderr_text()[-1500:]))
            if ready:
                self.buf += os.read(self.proc.stdout.fileno(), 1 << 20)
        raise McpError("timeout")

    def request(self, method, params=None, timeout=180):
        ident = self.next_id
        self.next_id += 1
        msg = {"jsonrpc": "2.0", "id": ident, "method": method}
        if params is not None:
            msg["params"] = params
        self._send(msg)
        while True:
            reply = self._read(timeout)
            if reply.get("id") == ident:
                break
        if "error" in reply:
            raise McpError("%s: %s" % (method, reply["error"].get("message")))
        return reply.get("result", {})

    def call_raw(self, name, args=None, timeout=180):
        """Return (body, image_base64, is_error)."""
        result = self.request("tools/call", {"name": name, "arguments": args or {}}, timeout)
        text = ""
        image = None
        for part in result.get("content", []):
            if part.get("type") == "text":
                text = part.get("text", "")
            elif part.get("type") == "image":
                image = part.get("data")
        try:
            body = json.loads(text) if text else {}
        except json.JSONDecodeError:
            body = {"text": text}
        is_error = bool(result.get("isError"))
        if self.log is not None:
            self.log.append({"tool": name, "args": args or {}, "error": is_error,
                             "message": body.get("error") if is_error else None})
        return body, image, is_error

    def call(self, name, args=None, timeout=180):
        body, _, is_error = self.call_raw(name, args, timeout)
        if is_error:
            raise ToolError("%s: %s" % (name, body.get("error", body)))
        return body

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
