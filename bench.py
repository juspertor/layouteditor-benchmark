#!/usr/bin/env python3
"""Run the LayoutEditor model benchmark.

Each task starts a fresh layout --mcp session. The model works through the
same tools as the AI Console or as an MCP host. An oracle then reads the
drawing and decides pass or fail. Token use and list-price cost are recorded.
"""

import argparse
import datetime
import json
import os
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from agent import Agent, AgentError, load_key  # noqa: E402
from catalog import TASKS, prompt_of, task_by_id  # noqa: E402
from oracles import Fail  # noqa: E402
from report import cost_usd, load_json, write_json, write_report  # noqa: E402
from session import Session  # noqa: E402

OPENROUTER_URL = "https://openrouter.ai/api/v1"
OPENROUTER_KEY = {
    "id": "openrouter",
    "kind": "openrouter",
    "key_env": ["OPENROUTER_API_KEY"],
}


def load_models(path):
    return load_json(path)


def load_keys(path):
    if not path or not os.path.isfile(path):
        return {}
    return load_json(path)


def select_models(all_models, wanted):
    if not wanted:
        return list(all_models)
    names = [item.strip() for item in wanted.split(",") if item.strip()]
    chosen = []
    for name in names:
        exact = [m for m in all_models if name == m.get("id")]
        hits = exact or [
            m for m in all_models if name in (m.get("model"), m.get("kind"))
        ]
        if not hits:
            raise SystemExit("unknown model %s" % name)
        chosen.extend(hits)
    return chosen


def ollama_root(base_url):
    base = (base_url or "http://127.0.0.1:11434/v1").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    return base.rstrip("/")


def ollama_installed(base_url):
    url = ollama_root(base_url) + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=3) as reply:
            payload = json.loads(reply.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None
    names = []
    for item in payload.get("models") or []:
        name = (item.get("name") or item.get("model") or "").strip()
        if name:
            names.append(name)
    return names


def ollama_has_model(names, wanted):
    wanted = (wanted or "").strip()
    if not wanted:
        return False
    aliases = {wanted}
    if ":" not in wanted:
        aliases.add(wanted + ":latest")
    else:
        family, tag = wanted.split(":", 1)
        aliases.add(family)
        aliases.add(family + ":latest")
        if tag == "latest":
            aliases.add(family)
    return any(name in aliases for name in names)


def select_tasks(wanted):
    if not wanted:
        return list(TASKS)
    names = [item.strip() for item in wanted.split(",") if item.strip()]
    out = []
    for name in names:
        if name.isdigit():
            level = int(name)
            out.extend([task for task in TASKS if task["level"] == level])
            continue
        out.append(task_by_id(name))
    return out


def openrouter_model(model):
    resolved = dict(model)
    if resolved.get("kind") == "local":
        return resolved
    slug = (resolved.get("openrouter_model") or "").strip()
    if resolved.get("kind") == "openrouter":
        resolved["via"] = "openrouter"
        resolved["key_id"] = resolved.get("key_id") or "openrouter"
        return resolved
    if not slug:
        return resolved
    resolved["kind"] = "openrouter"
    resolved["base_url"] = OPENROUTER_URL
    resolved["model"] = slug
    resolved["key_env"] = list(OPENROUTER_KEY["key_env"])
    resolved["key_id"] = "openrouter"
    resolved["via"] = "openrouter"
    return resolved


def resolve_model(model, keys, via="auto"):
    resolved = dict(model)
    if resolved.get("kind") == "local":
        return resolved
    if via == "openrouter":
        forced = openrouter_model(resolved)
        if load_key(forced, keys) or forced.get("key_optional"):
            return forced
        return resolved
    if load_key(resolved, keys) or resolved.get("key_optional"):
        return resolved
    if not load_key(OPENROUTER_KEY, keys):
        return resolved
    return openrouter_model(resolved)


def model_ready(model, keys, via="auto"):
    if model.get("kind") == "local":
        wanted = (model.get("model") or "").strip()
        if not wanted:
            return False, "local model id is empty; set model in models.json"
        names = ollama_installed(model.get("base_url"))
        if names is None:
            return False, "Ollama is not running at %s" % ollama_root(model.get("base_url"))
        if not ollama_has_model(names, wanted):
            return False, "model %s is not pulled; ollama pull %s" % (wanted, wanted)
        return True, ""
    resolved = resolve_model(model, keys, via=via)
    key = load_key(resolved, keys)
    if key or resolved.get("key_optional"):
        return True, ""
    envs = ", ".join(model.get("key_env") or [])
    if model.get("openrouter_model") or via == "openrouter":
        envs = (envs + ", " if envs else "") + "OPENROUTER_API_KEY"
    return False, "missing API key (%s or keys.json)" % envs


def run_oracle(task, client, ctx, answer, log):
    try:
        task["check"](client, ctx, answer, log)
        return True, ""
    except Fail as exc:
        return False, str(exc)
    except Exception as exc:
        return False, "oracle error: %s" % exc


def dry_run_task(task, workdir):
    ctx = {"workdir": workdir, "task": task["id"]}
    if task.get("prepare"):
        task["prepare"](ctx)
    with Session() as session:
        session.require_license()
        if task.get("setup"):
            task["setup"](session, ctx)
        ok_empty, reason_empty = run_oracle(task, session, ctx, "", [])
        if ok_empty:
            return False, "oracle passed on the unsolved design"
        gold = task.get("gold")
        if gold is None:
            return False, "task has no gold solution"
        answer = gold(session, ctx) or ""
        ok, reason = run_oracle(task, session, ctx, answer, [{"tool": "le_drc_run"},
                                                            {"tool": "le_screenshot"},
                                                            {"tool": "le_elements_query"}])
        if not ok:
            return False, "gold failed: %s (unsolved reason: %s)" % (reason, reason_empty)
        return True, ""


def run_model_task(task, model, profile, keys, prices, workdir):
    ctx = {"workdir": workdir, "task": task["id"]}
    if task.get("prepare"):
        task["prepare"](ctx)
    log = []
    started = time.time()
    answer = ""
    error = ""
    agent = None
    with Session() as session:
        session.require_license()
        if task.get("setup"):
            task["setup"](session, ctx)
        agent = Agent(session, model, profile=profile, keys=keys, log=log)
        deadline = started + float(task.get("timeout_s") or 180)
        try:
            answer = agent.run(prompt_of(task, ctx), deadline)
        except (AgentError, Exception) as exc:
            error = str(exc)
        ok, reason = run_oracle(task, session, ctx, answer, log)
        if error and not ok:
            reason = error if not reason else "%s; %s" % (error, reason)
        usage = dict(agent.usage)
        usd = cost_usd(model.get("model"), usage, prices)
        if model.get("kind") == "local":
            usd = 0.0
        return {
            "model": model.get("id"),
            "model_name": model.get("model"),
            "task": task["id"],
            "level": task["level"],
            "ok": ok,
            "reason": reason,
            "answer": answer,
            "rounds": agent.rounds,
            "tool_calls": agent.tool_calls,
            "tool_errors": agent.tool_errors,
            "usage": usage,
            "usd": usd,
            "seconds": time.time() - started,
            "log": log,
        }


def result_dir(resume):
    if resume:
        return os.path.abspath(resume)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    path = os.path.join(HERE, "results", stamp)
    os.makedirs(path, exist_ok=True)
    return path


def already_done(payload, model_id, task_id):
    for row in payload.get("results") or []:
        if row.get("model") == model_id and row.get("task") == task_id:
            return True
    return False


def main():
    parser = argparse.ArgumentParser(description="LayoutEditor model benchmark")
    parser.add_argument("--models", help="comma list of id, kind or model name")
    parser.add_argument("--tasks", help="comma list of task ids or level numbers")
    parser.add_argument("--profile", choices=("console", "mcp"), default="console")
    parser.add_argument("--dry-run", action="store_true",
                        help="check oracles with gold solutions, no model calls")
    parser.add_argument("--resume", help="continue a previous results directory")
    parser.add_argument("--models-file", default=os.path.join(HERE, "models.json"))
    parser.add_argument("--prices-file", default=os.path.join(HERE, "prices.json"))
    parser.add_argument("--keys-file", default=os.path.join(HERE, "keys.json"))
    parser.add_argument("--list", action="store_true", help="list tasks and models")
    parser.add_argument("--via", choices=("auto", "openrouter"), default="auto",
                        help="auto uses the native key, otherwise OpenRouter")
    args = parser.parse_args()

    models = load_models(args.models_file)
    tasks = select_tasks(args.tasks)
    if args.list:
        print("tasks:")
        for task in TASKS:
            print("  L%d  %s" % (task["level"], task["id"]))
        print("models:")
        for model in models:
            extra = ""
            slug = (model.get("openrouter_model") or "").strip()
            if slug:
                extra = "  openrouter:%s" % slug
            print("  %s  %s  %s%s" % (
                model.get("id"), model.get("kind"), model.get("model"), extra))
        return 0

    if args.dry_run:
        failed = 0
        with tempfile.TemporaryDirectory(prefix="le-bench-") as root:
            for task in tasks:
                work = os.path.join(root, task["id"])
                os.makedirs(work, exist_ok=True)
                try:
                    ok, reason = dry_run_task(task, work)
                except Exception:
                    ok, reason = False, traceback.format_exc()
                print("%s  %s%s" % ("ok  " if ok else "FAIL", task["id"],
                                    "" if ok else "  " + reason.splitlines()[-1]))
                if not ok:
                    failed += 1
                    if "\n" in reason:
                        print(reason)
        print("dry-run %d/%d" % (len(tasks) - failed, len(tasks)))
        return 1 if failed else 0

    keys = load_keys(args.keys_file)
    prices = load_json(args.prices_file)
    chosen = select_models(models, args.models)
    directory = result_dir(args.resume)
    payload = {
        "started": datetime.datetime.now().isoformat(timespec="seconds"),
        "profile": args.profile,
        "prices_as_of": prices.get("as_of"),
        "results": [],
        "skipped": [],
    }
    if args.resume and os.path.isfile(os.path.join(directory, "results.json")):
        payload = load_json(os.path.join(directory, "results.json"))

    for model in chosen:
        ready, reason = model_ready(model, keys, via=args.via)
        if not ready:
            print("skip %s: %s" % (model.get("id"), reason))
            payload["skipped"].append({"id": model.get("id"), "reason": reason})
            continue
        model = resolve_model(model, keys, via=args.via)
        if model.get("via") == "openrouter":
            print("via  %s  openrouter %s" % (model.get("id"), model.get("model")), flush=True)
        for task in tasks:
            if already_done(payload, model.get("id"), task["id"]):
                print("keep %s %s" % (model.get("id"), task["id"]))
                continue
            work = os.path.join(directory, "work", model.get("id"), task["id"])
            os.makedirs(work, exist_ok=True)
            print("run  %s %s" % (model.get("id"), task["id"]), flush=True)
            try:
                row = run_model_task(task, model, args.profile, keys, prices, work)
            except Exception as exc:
                row = {
                    "model": model.get("id"),
                    "model_name": model.get("model"),
                    "task": task["id"],
                    "level": task["level"],
                    "ok": False,
                    "reason": str(exc),
                    "answer": "",
                    "rounds": 0,
                    "tool_calls": 0,
                    "tool_errors": 0,
                    "usage": {},
                    "usd": None,
                    "seconds": 0,
                    "log": [],
                }
            payload["results"].append(row)
            log_path = os.path.join(directory, "%s_%s.json" % (model.get("id"), task["id"]))
            write_json(log_path, row)
            write_report(directory, payload, TASKS)
            print("  %s  %s" % ("pass" if row["ok"] else "FAIL", row.get("reason") or ""))

    report = write_report(directory, payload, TASKS)
    print("wrote %s" % report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
