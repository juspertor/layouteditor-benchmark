"""MCP session helpers for the LayoutEditor model benchmark."""

import base64
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from mcpclient import Client, McpError, ToolError  # noqa: E402

MAX_TOOL_CHARS = 24000
MAX_IMAGE_EDGE = 1280


class Session:
    """One layout --mcp process. The agent talks through call_tool."""

    def __init__(self):
        self.client = Client()
        self.instructions = self.client.instructions

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def list_tools(self):
        result = self.client.request("tools/list")
        return result.get("tools", [])

    def call(self, name, args=None, timeout=180):
        return self.client.call(name, args, timeout)

    def call_tool(self, name, args=None, timeout=180):
        """Return (text, image_png_b64, is_error) as the model should see it."""
        result = self.client.request(
            "tools/call", {"name": name, "arguments": args or {}}, timeout)
        texts = []
        image = None
        for part in result.get("content", []):
            if part.get("type") == "text":
                texts.append(part.get("text", ""))
            elif part.get("type") == "image":
                image = part.get("data")
        text = "\n".join(texts)
        is_error = bool(result.get("isError"))
        if is_error and not text:
            text = json.dumps(result)
        return text, image, is_error

    def require_license(self):
        try:
            self.call("le_elements_query", {"limit": 1})
        except ToolError as exc:
            if "full license required" in str(exc):
                raise RuntimeError(
                    "Design tools need a full LayoutEditor license.") from exc
            raise


def clip(text, limit=MAX_TOOL_CHARS):
    if text is None:
        return ""
    if len(text) <= limit:
        return text
    return text[:limit] + "\n… truncated"


def jpeg_for_model(png_b64):
    """Match the AI Console: JPEG, longest edge 1280, quality 80."""
    if not png_b64:
        return None, None
    raw = base64.b64decode(png_b64)
    try:
        from PIL import Image
    except ImportError:
        return "image/png", png_b64
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    width, height = image.size
    longest = max(width, height)
    if longest > MAX_IMAGE_EDGE:
        scale = MAX_IMAGE_EDGE / float(longest)
        image = image.resize(
            (max(1, int(width * scale)), max(1, int(height * scale))),
            Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=80)
    data = buf.getvalue()
    if len(data) > 1500000:
        image = image.resize(
            (max(1, image.size[0] // 2), max(1, image.size[1] // 2)),
            Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=70)
        data = buf.getvalue()
    return "image/jpeg", base64.b64encode(data).decode("ascii")


def chat_tools_from_mcp(mcp_tools):
    out = []
    for tool in mcp_tools:
        parameters = dict(tool.get("inputSchema") or {})
        parameters.setdefault("type", "object")
        parameters.setdefault("properties", {})
        out.append({
            "type": "function",
            "function": {
                "name": tool.get("name"),
                "description": tool.get("description") or "",
                "parameters": parameters,
            },
        })
    return out
