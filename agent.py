"""Language-model agent loop for the LayoutEditor benchmark."""

import json
import os
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

from profile import (
    CONSOLE_SYSTEM, CORE_TOOLS, MAX_HISTORY, MAX_MODEL_IMAGES, MAX_ROUNDS,
    SEARCH_TOOL, deferred_tool_names, search_tool_definition, search_tools,
    tool_name,
)
from session import chat_tools_from_mcp, clip, jpeg_for_model


class AgentError(Exception):
    pass


def trim_slash(url):
    return (url or "").rstrip("/")


def api_format(provider):
    base = trim_slash(provider.get("base_url"))
    if base.endswith("/chat/completions"):
        return "chat"
    host = urlparse(base).hostname or ""
    kind = provider.get("kind") or ""
    if host == "api.anthropic.com" or (not host and kind == "anthropic"):
        return "anthropic"
    if host == "api.openai.com" or (not host and kind == "openai"):
        return "responses"
    return "chat"


def request_url(provider):
    fmt = api_format(provider)
    base = trim_slash(provider.get("base_url"))
    if fmt == "anthropic":
        return base + "/messages"
    if fmt == "responses":
        return base + "/responses"
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def has_thought_signature(obj):
    if not isinstance(obj, dict):
        return False
    if str(obj.get("thought_signature") or "").strip():
        return True
    extra = obj.get("extra_content") or {}
    if not isinstance(extra, dict):
        return False
    if str(extra.get("thought_signature") or "").strip():
        return True
    for value in extra.values():
        if isinstance(value, dict) and str(value.get("thought_signature") or "").strip():
            return True
    return False


def gemini_thoughts(provider):
    kind = (provider.get("kind") or "").lower()
    if kind in ("gemini", "gemma"):
        return True
    host = urlparse(trim_slash(provider.get("base_url"))).hostname or ""
    if host == "generativelanguage.googleapis.com":
        return True
    model = (provider.get("model") or "").lower()
    return "gemini" in model or model.startswith("gemma") or "/gemma" in model


def ensure_gemini_signature(calls, message):
    if not calls:
        return
    first = calls[0]
    if has_thought_signature(first):
        return
    if isinstance(message, dict) and has_thought_signature(message):
        extra = message.get("extra_content")
        if extra:
            first["extra_content"] = extra
            return
    extra = dict(first.get("extra_content") or {})
    google = dict(extra.get("google") or {})
    google["thought_signature"] = "skip_thought_signature_validator"
    extra["google"] = google
    first["extra_content"] = extra


def load_key(provider, keys):
    for name in provider.get("key_env") or []:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    if keys:
        for field in ("id", "kind", "key_id"):
            name = provider.get(field)
            if not name:
                continue
            value = str(keys.get(name) or "").strip()
            if value:
                return value
    return ""


def retry_wait(exc, detail, attempt):
    header = ""
    if getattr(exc, "headers", None) is not None:
        header = exc.headers.get("Retry-After") or ""
    if header:
        try:
            return min(90.0, max(1.0, float(header)))
        except ValueError:
            pass
    match = re.search(r"retry in ([0-9]+(?:\.[0-9]+)?)\s*s", detail or "", re.I)
    if match:
        return min(90.0, max(1.0, float(match.group(1)) + 0.5))
    return float(2 ** attempt)


def http_json(url, headers, body, timeout=180):
    data = json.dumps(body).encode("utf-8")
    last_error = None
    for attempt in range(4):
        req = urllib.request.Request(url, data=data, method="POST")
        for key, value in headers.items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as reply:
                raw = reply.read().decode("utf-8")
            return json.loads(raw)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:800]
            last_error = AgentError("HTTP %s: %s" % (exc.code, detail))
            if exc.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(retry_wait(exc, detail, attempt))
                continue
            raise last_error
        except urllib.error.URLError as exc:
            last_error = AgentError("request failed: %s" % exc)
            if attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise last_error
    raise last_error


def parse_arguments(raw):
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return {}
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            return {"_raw": text}
        if isinstance(value, dict):
            return value
        return {"_raw": value}
    return {"_raw": raw}


def arguments_text(raw):
    if isinstance(raw, str):
        return raw
    return json.dumps(raw if raw is not None else {})


def usage_from(fmt, root):
    usage = root.get("usage") or {}
    if fmt == "anthropic":
        cached = int(usage.get("cache_read_input_tokens") or 0)
        created = int(usage.get("cache_creation_input_tokens") or 0)
        inp = int(usage.get("input_tokens") or 0)
        out = int(usage.get("output_tokens") or 0)
        return {
            "input": inp + cached + created,
            "output": out,
            "cache_read": cached,
            "cache_write": created,
            "bill_input": inp,
        }
    if fmt == "responses":
        inp = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
        out = int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
        details = usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}
        cached = int(details.get("cached_tokens") or 0)
        return {
            "input": inp,
            "output": out,
            "cache_read": cached,
            "cache_write": 0,
            "bill_input": max(0, inp - cached),
        }
    inp = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
    out = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
    details = usage.get("prompt_tokens_details") or usage.get("input_tokens_details") or {}
    cached = int(details.get("cached_tokens") or usage.get("cached_tokens") or 0)
    return {
        "input": inp,
        "output": out,
        "cache_read": cached,
        "cache_write": 0,
        "bill_input": max(0, inp - cached),
    }


def add_usage(total, part):
    for key in ("input", "output", "cache_read", "cache_write", "bill_input"):
        total[key] = total.get(key, 0) + part.get(key, 0)
    return total


def responses_tools(chat_tools):
    out = []
    for item in chat_tools:
        function = item.get("function") or {}
        out.append({
            "type": "function",
            "name": function.get("name"),
            "description": function.get("description"),
            "parameters": function.get("parameters") or {"type": "object", "properties": {}},
        })
    return out


def anthropic_tools(chat_tools):
    out = []
    for index, item in enumerate(chat_tools):
        function = item.get("function") or {}
        tool = {
            "name": function.get("name"),
            "description": function.get("description"),
            "input_schema": function.get("parameters") or {"type": "object", "properties": {}},
        }
        if index == len(chat_tools) - 1:
            tool["cache_control"] = {"type": "ephemeral"}
        out.append(tool)
    return out


def content_parts_chat(content):
    if not isinstance(content, list):
        return content
    return content


def responses_content(content):
    if not isinstance(content, list):
        return content
    parts = []
    for part in content:
        kind = part.get("type")
        if kind == "text":
            parts.append({"type": "input_text", "text": part.get("text") or ""})
        elif kind == "image_url":
            url = (part.get("image_url") or {}).get("url") or ""
            parts.append({"type": "input_image", "image_url": url})
    return parts


def anthropic_user_blocks(content):
    blocks = []
    if not isinstance(content, list):
        text = "" if content is None else str(content)
        if text.strip():
            blocks.append({"type": "text", "text": text})
        return blocks
    for part in content:
        kind = part.get("type")
        if kind == "text":
            text = part.get("text") or ""
            if text.strip():
                blocks.append({"type": "text", "text": text})
        elif kind == "image_url":
            url = (part.get("image_url") or {}).get("url") or ""
            if not url.startswith("data:") or "," not in url:
                continue
            header, data = url.split(",", 1)
            media = "image/jpeg"
            if ";" in header:
                media = header[5:header.index(";")]
            blocks.append({
                "type": "image",
                "source": {"type": "base64", "media_type": media, "data": data},
            })
    return blocks


def append_turn(messages, role, blocks):
    if not blocks:
        return
    if messages and messages[-1].get("role") == role:
        messages[-1]["content"].extend(blocks)
        return
    messages.append({"role": role, "content": list(blocks)})


def responses_input(history):
    items = []
    open_ids = set()
    for message in history:
        role = message.get("role")
        if role == "user":
            items.append({"role": "user", "content": responses_content(message.get("content"))})
        elif role == "assistant":
            raw = message.get("_raw")
            if raw:
                for item in raw:
                    items.append(item)
            else:
                text = message.get("content") or ""
                if str(text).strip():
                    items.append({"role": "assistant", "content": text})
                for call in message.get("tool_calls") or []:
                    function = call.get("function") or {}
                    items.append({
                        "type": "function_call",
                        "call_id": call.get("id"),
                        "name": function.get("name"),
                        "arguments": arguments_text(function.get("arguments")),
                    })
            for call in message.get("tool_calls") or []:
                open_ids.add(call.get("id"))
        elif role == "tool":
            call_id = message.get("tool_call_id")
            if call_id not in open_ids:
                continue
            items.append({
                "type": "function_call_output",
                "call_id": call_id,
                "output": message.get("content") or "",
            })
    return items


def anthropic_messages(history):
    messages = []
    open_ids = set()
    for message in history:
        role = message.get("role")
        if role == "user":
            append_turn(messages, "user", anthropic_user_blocks(message.get("content")))
        elif role == "assistant":
            if not messages:
                continue
            blocks = []
            raw = message.get("_raw")
            if raw:
                blocks = list(raw)
            else:
                text = str(message.get("content") or "").strip()
                if text:
                    blocks.append({"type": "text", "text": text})
                for call in message.get("tool_calls") or []:
                    function = call.get("function") or {}
                    blocks.append({
                        "type": "tool_use",
                        "id": call.get("id"),
                        "name": function.get("name"),
                        "input": parse_arguments(function.get("arguments")),
                    })
            if not blocks:
                continue
            append_turn(messages, "assistant", blocks)
            for call in message.get("tool_calls") or []:
                open_ids.add(call.get("id"))
        elif role == "tool":
            call_id = message.get("tool_call_id")
            if call_id not in open_ids:
                continue
            text = message.get("content") or "(empty)"
            append_turn(messages, "user", [{
                "type": "tool_result",
                "tool_use_id": call_id,
                "content": text,
            }])
    if messages:
        last = messages[-1]
        content = last.get("content") or []
        if content:
            block = dict(content[-1])
            if block.get("type") not in ("thinking", "redacted_thinking"):
                block["cache_control"] = {"type": "ephemeral"}
                content[-1] = block
                last["content"] = content
    return messages


def parse_chat_message(root):
    choices = root.get("choices") or []
    if not choices:
        raise AgentError("chat response has no choices")
    message = choices[0].get("message") or {}
    text = message.get("content") or ""
    if isinstance(text, list):
        bits = []
        for part in text:
            if isinstance(part, dict) and part.get("type") == "text":
                bits.append(part.get("text") or "")
            elif isinstance(part, str):
                bits.append(part)
        text = "\n".join(bits)
    calls = []
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        item = {
            "id": call.get("id") or ("call_%d" % (len(calls) + 1)),
            "type": "function",
            "function": {
                "name": function.get("name"),
                "arguments": arguments_text(function.get("arguments")),
            },
        }
        if isinstance(call.get("extra_content"), dict):
            item["extra_content"] = call.get("extra_content")
        if call.get("thought_signature"):
            item["thought_signature"] = call.get("thought_signature")
        calls.append(item)
    return text, calls, message


def parse_responses_message(root):
    texts = []
    calls = []
    output = root.get("output") or []
    for item in output:
        kind = item.get("type")
        if kind == "message":
            for part in item.get("content") or []:
                if part.get("type") == "output_text":
                    texts.append(part.get("text") or "")
                elif part.get("type") == "refusal":
                    texts.append(part.get("refusal") or "")
        elif kind == "function_call":
            calls.append({
                "id": item.get("call_id") or item.get("id"),
                "type": "function",
                "function": {
                    "name": item.get("name"),
                    "arguments": arguments_text(item.get("arguments")),
                },
            })
    text = "\n".join(texts)
    if not text and not calls:
        raise AgentError("empty responses output")
    return text, calls, output


def parse_anthropic_message(root):
    texts = []
    calls = []
    content = root.get("content") or []
    for block in content:
        kind = block.get("type")
        if kind == "text":
            texts.append(block.get("text") or "")
        elif kind == "tool_use":
            calls.append({
                "id": block.get("id"),
                "type": "function",
                "function": {
                    "name": block.get("name"),
                    "arguments": arguments_text(block.get("input")),
                },
            })
    text = "\n".join(texts)
    if not text and not calls:
        raise AgentError("empty anthropic output")
    return text, calls, content


class Agent:
    def __init__(self, session, provider, profile="console", keys=None, log=None):
        self.session = session
        self.provider = provider
        self.profile = profile
        self.keys = keys or {}
        self.log = log if log is not None else []
        self.fmt = api_format(provider)
        self.enabled = set()
        self.mcp_tools = chat_tools_from_mcp(session.list_tools())
        if profile == "console":
            self.all_tools = list(self.mcp_tools) + [search_tool_definition()]
        else:
            self.all_tools = list(self.mcp_tools)
        self.usage = {
            "input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "bill_input": 0,
        }
        self.rounds = 0
        self.tool_calls = 0
        self.tool_errors = 0

    def offered_tools(self):
        if self.profile != "console":
            return self.all_tools
        offered = []
        for item in self.all_tools:
            name = tool_name(item)
            if name in CORE_TOOLS or name in self.enabled or name == SEARCH_TOOL:
                offered.append(item)
        return offered

    def system_text(self):
        if self.profile == "console":
            return CONSOLE_SYSTEM + deferred_tool_names(self.all_tools)
        return self.session.instructions or CONSOLE_SYSTEM

    def headers(self):
        key = load_key(self.provider, self.keys)
        headers = {"Content-Type": "application/json"}
        if self.fmt == "anthropic":
            headers["anthropic-version"] = "2023-06-01"
            if key:
                headers["x-api-key"] = key
        elif key:
            headers["Authorization"] = "Bearer " + key
        extra_name = (self.provider.get("header_name") or "").strip()
        extra_value = self.provider.get("header_value") or ""
        if extra_name:
            headers[extra_name] = extra_value
        return headers

    def post(self, history):
        tools = self.offered_tools()
        system = self.system_text()
        model = self.provider.get("model")
        if self.fmt == "responses":
            body = {
                "model": model,
                "instructions": system,
                "input": responses_input(history),
                "tools": responses_tools(tools),
                "tool_choice": "auto",
                "store": False,
            }
        elif self.fmt == "anthropic":
            body = {
                "model": model,
                "max_tokens": 16000,
                "system": [{
                    "type": "text",
                    "text": system,
                    "cache_control": {"type": "ephemeral"},
                }],
                "messages": anthropic_messages(history),
                "tools": anthropic_tools(tools),
                "tool_choice": {"type": "auto"},
            }
        else:
            messages = [{"role": "system", "content": system}]
            for message in history:
                public = {k: v for k, v in message.items() if not k.startswith("_")}
                messages.append(public)
            body = {
                "model": model,
                "messages": messages,
                "tools": tools,
                "tool_choice": "auto",
                "max_tokens": 16000,
            }
        timeout = 600 if (self.provider.get("kind") or "") == "local" else 180
        root = http_json(request_url(self.provider), self.headers(), body, timeout=timeout)
        add_usage(self.usage, usage_from(self.fmt, root))
        if self.fmt == "responses":
            return parse_responses_message(root)
        if self.fmt == "anthropic":
            return parse_anthropic_message(root)
        return parse_chat_message(root)

    def trim(self, history):
        while len(history) > MAX_HISTORY:
            history.pop(0)
        while history and history[0].get("role") == "tool":
            history.pop(0)

    def run_tool(self, name, args):
        if self.profile == "console" and name == SEARCH_TOOL:
            body = search_tools(self.all_tools, self.enabled, args)
            return json.dumps(body), None, False
        if self.profile == "console" and name not in CORE_TOOLS:
            self.enabled.add(name)
        timeout = 180
        if name in ("le_execute_macro", "le_drc_run"):
            timeout = 300
        text, image, is_error = self.session.call_tool(name, args, timeout=timeout)
        return clip(text), image, is_error

    def run(self, prompt, deadline):
        history = [{"role": "user", "content": prompt}]
        answer = ""
        pending_images = []
        while self.rounds < MAX_ROUNDS:
            if time.time() > deadline:
                raise AgentError("task timeout")
            self.trim(history)
            self.rounds += 1
            text, calls, raw = self.post(history)
            assistant = {"role": "assistant", "content": text or ""}
            if self.fmt == "chat" and isinstance(raw, dict) and raw.get("extra_content"):
                assistant["extra_content"] = raw.get("extra_content")
            if calls:
                if self.fmt == "chat" and gemini_thoughts(self.provider):
                    ensure_gemini_signature(calls, raw if isinstance(raw, dict) else {})
                assistant["tool_calls"] = calls
            if raw is not None and self.fmt != "chat":
                assistant["_raw"] = raw
                assistant["_model"] = self.provider.get("model")
            history.append(assistant)
            if not calls:
                answer = text or ""
                break
            pending_images = []
            for call in calls:
                if time.time() > deadline:
                    raise AgentError("task timeout")
                function = call.get("function") or {}
                name = function.get("name") or ""
                args = parse_arguments(function.get("arguments"))
                self.tool_calls += 1
                try:
                    result, image, is_error = self.run_tool(name, args)
                except Exception as exc:
                    result, image, is_error = str(exc), None, True
                if is_error:
                    self.tool_errors += 1
                self.log.append({
                    "tool": name,
                    "args": args,
                    "error": is_error,
                    "result": clip(result, 2000),
                    "image": bool(image),
                })
                body = result
                if image:
                    body = (body + "\n[image attached in the next user message]").strip()
                    if len(pending_images) < MAX_MODEL_IMAGES:
                        pending_images.append(image)
                history.append({
                    "role": "tool",
                    "tool_call_id": call.get("id"),
                    "name": name,
                    "content": body,
                })
            if pending_images:
                parts = [{"type": "text", "text": "Images from the tool results above."}]
                for png in pending_images:
                    media, data = jpeg_for_model(png)
                    if not data:
                        continue
                    parts.append({
                        "type": "image_url",
                        "image_url": {"url": "data:%s;base64,%s" % (media, data)},
                    })
                if len(parts) > 1:
                    history.append({"role": "user", "content": parts})
        else:
            raise AgentError("round limit")
        return answer
