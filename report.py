"""JSON and Markdown reports for the LayoutEditor model benchmark."""

import json
import os
from collections import defaultdict


def cost_usd(model_name, usage, prices):
    table = (prices.get("models") or {}).get(model_name)
    if not table:
        return None
    bill_input = usage.get("bill_input")
    if bill_input is None:
        bill_input = max(0, usage.get("input", 0) - usage.get("cache_read", 0))
    cache_read = usage.get("cache_read", 0)
    cache_write = usage.get("cache_write", 0)
    output = usage.get("output", 0)
    usd = (
        bill_input * float(table.get("input", 0))
        + cache_read * float(table.get("cache_read", table.get("input", 0)))
        + cache_write * float(table.get("cache_write", table.get("input", 0)))
        + output * float(table.get("output", 0))
    ) / 1e6
    return usd


def write_json(path, payload):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def summarize(results, tasks):
    by_model = defaultdict(list)
    for row in results:
        by_model[row["model"]].append(row)
    levels = sorted({task["level"] for task in tasks})
    models = []
    for model, rows in by_model.items():
        solved = sum(1 for row in rows if row.get("ok"))
        usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "bill_input": 0}
        seconds = 0.0
        usd = 0.0
        usd_known = True
        by_level = {}
        for level in levels:
            level_rows = [row for row in rows if row.get("level") == level]
            by_level[str(level)] = {
                "solved": sum(1 for row in level_rows if row.get("ok")),
                "total": len(level_rows),
            }
        for row in rows:
            seconds += float(row.get("seconds") or 0)
            part = row.get("usage") or {}
            for key in usage:
                usage[key] += int(part.get(key) or 0)
            if row.get("usd") is None:
                usd_known = False
            else:
                usd += float(row.get("usd") or 0)
        models.append({
            "model": model,
            "solved": solved,
            "total": len(rows),
            "levels": by_level,
            "usage": usage,
            "usd": usd if usd_known else None,
            "seconds": seconds,
        })
    models.sort(key=lambda item: (-item["solved"], item["model"]))
    return models


def write_report(directory, payload, tasks):
    write_json(os.path.join(directory, "results.json"), payload)
    models = summarize(payload.get("results") or [], tasks)
    lines = [
        "# LayoutEditor model benchmark",
        "",
        "Profile: %s" % payload.get("profile"),
        "Started: %s" % payload.get("started"),
        "Prices: %s" % payload.get("prices_as_of"),
        "",
        "| Model | Solved | " + " | ".join("L%d" % level for level in sorted({t["level"] for t in tasks}))
        + " | Input tokens | Output tokens | USD | Seconds |",
        "| --- | --- | " + " | ".join("---" for _ in sorted({t["level"] for t in tasks}))
        + " | --- | --- | --- | --- |",
    ]
    for item in models:
        level_cells = []
        for level in sorted({t["level"] for t in tasks}):
            cell = item["levels"].get(str(level)) or {"solved": 0, "total": 0}
            level_cells.append("%d/%d" % (cell["solved"], cell["total"]))
        usd = "n/a" if item["usd"] is None else "%.4f" % item["usd"]
        lines.append(
            "| %s | %d/%d | %s | %d | %d | %s | %.1f |" % (
                item["model"], item["solved"], item["total"],
                " | ".join(level_cells),
                item["usage"]["input"], item["usage"]["output"],
                usd, item["seconds"],
            )
        )
    skipped = payload.get("skipped") or []
    if skipped:
        lines.extend(["", "Skipped models:", ""])
        for item in skipped:
            lines.append("- %s: %s" % (item.get("id"), item.get("reason")))
    lines.extend(["", "## Tasks", ""])
    lines.append("| Model | Task | Level | Result | Rounds | Tools | USD | Seconds | Reason |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for row in payload.get("results") or []:
        usd = "n/a" if row.get("usd") is None else "%.4f" % row.get("usd")
        reason = (row.get("reason") or "").replace("|", "/")
        lines.append(
            "| %s | %s | %s | %s | %s | %s | %s | %.1f | %s |" % (
                row.get("model"), row.get("task"), row.get("level"),
                "pass" if row.get("ok") else "fail",
                row.get("rounds"), row.get("tool_calls"),
                usd, float(row.get("seconds") or 0), reason,
            )
        )
    path = os.path.join(directory, "report.md")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
