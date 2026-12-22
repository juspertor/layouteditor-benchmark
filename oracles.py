"""Geometry and answer checks for the LayoutEditor model benchmark."""

import json
import math
import re


class Fail(Exception):
    pass


def fail(message):
    raise Fail(message)


def check(cond, message):
    if not cond:
        fail(message)


def session(client):
    return client.call("le_session_info")


def units_tol(client):
    info = session(client)
    uu = float(info.get("userunits") or 0.001)
    # 1.5 database units, expressed in user units.
    return max(1.5 * uu, 1e-9)


def query(client, **kwargs):
    args = {"limit": 20000}
    args.update(kwargs)
    limit = int(args.get("limit") or 20000)
    offset = int(args.get("offset") or 0)
    out = []
    while True:
        args["limit"] = limit
        args["offset"] = offset
        body = client.call("le_elements_query", args)
        chunk = body.get("elements") or []
        out.extend(chunk)
        offset += len(chunk)
        total = body.get("total")
        if not chunk:
            break
        if total is not None and offset >= int(total):
            break
        if len(chunk) < limit:
            break
    return out


def bbox_of(element):
    points = element.get("points") or []
    if not points:
        fail("element has no points")
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def near(a, b, tol):
    return abs(float(a) - float(b)) <= tol


def bbox_near(got, expect, tol):
    return all(near(got[i], expect[i], tol) for i in range(4))


def current_elements(client):
    return query(client)


def only_on_layer(elements, layer):
    return [e for e in elements if e.get("layer") == layer]


def require_count(elements, n, what="elements"):
    check(len(elements) == n, "%s: expected %d, got %d" % (what, n, len(elements)))


def find_box(elements, layer, box, tol):
    x1, y1, x2, y2 = box
    expect = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
    hits = []
    for element in elements:
        if element.get("layer") != layer:
            continue
        if element.get("type") not in ("box", "polygon"):
            continue
        if bbox_near(bbox_of(element), expect, tol):
            hits.append(element)
    return hits


def require_box(client, layer, box, extra_ok=False):
    tol = units_tol(client)
    elements = current_elements(client)
    hits = find_box(elements, layer, box, tol)
    check(hits, "no rectangle on layer %d at %s" % (layer, box))
    if not extra_ok:
        others = [e for e in elements if e not in hits]
        check(not others, "unexpected extra elements: %d" % len(others))
    return hits[0]


def require_circle(client, layer, center, radius, extra_ok=False):
    tol = units_tol(client)
    elements = current_elements(client)
    hits = []
    for element in elements:
        circle = element.get("circle") or {}
        if element.get("layer") != layer or not circle:
            continue
        cx, cy = circle.get("center") or [None, None]
        if near(cx, center[0], tol) and near(cy, center[1], tol) and near(
                circle.get("radius"), radius, tol):
            hits.append(element)
    check(hits, "no circle on layer %d at %s r=%s" % (layer, center, radius))
    if not extra_ok:
        others = [e for e in elements if e not in hits]
        check(not others, "unexpected extra elements: %d" % len(others))
    return hits[0]


def require_path(client, layer, start, end, width, extra_ok=False):
    tol = units_tol(client)
    elements = current_elements(client)
    hits = []
    for element in elements:
        if element.get("type") != "path" or element.get("layer") != layer:
            continue
        pts = element.get("points") or []
        if len(pts) < 2:
            continue
        a, b = pts[0], pts[-1]
        ends_ok = (
            (near(a[0], start[0], tol) and near(a[1], start[1], tol)
             and near(b[0], end[0], tol) and near(b[1], end[1], tol))
            or (near(a[0], end[0], tol) and near(a[1], end[1], tol)
                and near(b[0], start[0], tol) and near(b[1], start[1], tol))
        )
        if ends_ok and near(element.get("width"), width, tol):
            hits.append(element)
    check(hits, "no path on layer %d from %s to %s width %s" % (
        layer, start, end, width))
    if not extra_ok:
        others = [e for e in elements if e not in hits]
        check(not others, "unexpected extra elements: %d" % len(others))
    return hits[0]


def require_text(client, layer, text, point, extra_ok=False):
    tol = units_tol(client)
    elements = current_elements(client)
    hits = []
    for element in elements:
        if element.get("type") != "text" or element.get("layer") != layer:
            continue
        if element.get("text") != text:
            continue
        pts = element.get("points") or []
        if pts and near(pts[0][0], point[0], tol) and near(pts[0][1], point[1], tol):
            hits.append(element)
    check(hits, "no text %r on layer %d at %s" % (text, layer, point))
    if not extra_ok:
        others = [e for e in elements if e not in hits]
        check(not others, "unexpected extra elements: %d" % len(others))
    return hits[0]


def parse_answer_json(answer):
    if not answer:
        fail("empty answer")
    text = answer.strip()
    try:
        value = json.loads(text)
        if isinstance(value, dict):
            return value
    except json.JSONDecodeError:
        pass
    matches = list(re.finditer(r"\{.*\}", text, re.DOTALL))
    if not matches:
        fail("answer has no JSON object")
    blob = matches[-1].group(0)
    try:
        value = json.loads(blob)
    except json.JSONDecodeError as exc:
        fail("answer JSON is invalid: %s" % exc)
    check(isinstance(value, dict), "answer JSON is not an object")
    return value


def area_of_layer(client, layer):
    total = 0.0
    for element in query(client, layers=[layer]):
        if element.get("type") not in ("box", "polygon"):
            continue
        pts = element.get("points") or []
        if len(pts) < 3 and element.get("type") == "box" and len(pts) == 2:
            x1, y1, x2, y2 = bbox_of(element)
            total += abs(x2 - x1) * abs(y2 - y1)
            continue
        if len(pts) < 3:
            continue
        acc = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            acc += x1 * y2 - x2 * y1
        total += abs(acc) / 2.0
    return total


def centers_of_boxes(elements):
    out = []
    for element in elements:
        if element.get("type") not in ("box", "polygon"):
            continue
        x1, y1, x2, y2 = bbox_of(element)
        out.append(((x1 + x2) / 2.0, (y1 + y2) / 2.0, element))
    return out


def circles_overlap(a, b, gap=0.0):
    dx = a[0] - b[0]
    dy = a[1] - b[1]
    return math.hypot(dx, dy) < (a[2] + b[2] + gap - 1e-9)


def spice_devices(netlist):
    devices = []
    for raw in (netlist or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("*") or line.startswith("."):
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        devices.append(parts)
    return devices


def divider_ok(netlist):
    devices = spice_devices(netlist)
    resistors = [d for d in devices if d[0].upper().startswith("R")]
    sources = [d for d in devices if d[0].upper().startswith("V")]
    check(len(resistors) >= 2, "need two resistors, got %d" % len(resistors))
    check(sources, "need a voltage source")
    rnets = []
    for item in resistors[:2]:
        rnets.append({item[1], item[2]})
    shared = rnets[0] & rnets[1]
    check(shared, "resistors do not share a middle net")
    ends = (rnets[0] | rnets[1]) - shared
    check("0" in ends, "one resistor end is not grounded")
    supply = ends - {"0"}
    check(supply, "divider has no supply net")
    vnets = {sources[0][1], sources[0][2]}
    check("0" in vnets, "source is not grounded")
    check(supply & vnets, "source is not across the divider")
    return True
