"""Task catalog for the LayoutEditor model benchmark.

This public catalog contains levels 1 to 7. Level 8 is withheld so that
those tasks do not enter training data.
"""

import os

from oracles import (
    area_of_layer, bbox_of, check, circles_overlap, current_elements,
    divider_ok, find_box, near, parse_answer_json, query, require_box,
    require_circle, require_count, require_path, require_text, session,
    units_tol,
)
from session import Session

JSON_HINT = (
    " End your final answer with one JSON object and nothing after it."
)


def _save_design(draw, path):
    with Session() as prep:
        prep.require_license()
        draw(prep)
        prep.call("le_save_file", {"path": path})


def _open_named(client, name):
    client.call("le_cell_open", {"cell": name})


# --- level 1 ---

def gold_l1_box(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 2, "points": [[5, 9], [9, 15]]},
    ]})


def check_l1_box(client, ctx, answer, log):
    require_box(client, 2, (5, 9, 9, 15))


def gold_l1_circle(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "circle", "layer": 3, "center": [10, 10], "radius": 5},
    ]})


def check_l1_circle(client, ctx, answer, log):
    require_circle(client, 3, (10, 10), 5)


def gold_l1_path(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "path", "layer": 1, "points": [[0, 0], [20, 0]], "width": 2},
    ]})


def check_l1_path(client, ctx, answer, log):
    require_path(client, 1, (0, 0), (20, 0), 2)


def gold_l1_text(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "text", "layer": 4, "text": "PAD1", "points": [[12, 8]]},
    ]})


def check_l1_text(client, ctx, answer, log):
    require_text(client, 4, "PAD1", (12, 8))


def check_l1_units(client, ctx, answer, log):
    data = parse_answer_json(answer)
    info = session(client)
    uu = float(info.get("userunits"))
    dbu = float(info.get("databaseunits"))
    # MCP userunits is user units per database unit. Default 0.001 with
    # databaseunits 1e-9 m means one user unit is 1 µm.
    um_per_uu = (dbu / uu) / 1e-6
    check("um_per_user_unit" in data, "missing um_per_user_unit")
    check(near(data["um_per_user_unit"], um_per_uu, 1e-9),
          "um_per_user_unit is %s, expected %s" % (data["um_per_user_unit"], um_per_uu))


def gold_l1_units(client, ctx):
    return '{"um_per_user_unit": 1}'


# --- level 2 ---

def gold_l2_pad(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 10, "points": [[0, 0], [80, 80]]},
        {"type": "text", "layer": 4, "text": "PAD1", "points": [[40, 90]]},
    ]})


def check_l2_pad(client, ctx, answer, log):
    tol = units_tol(client)
    elements = current_elements(client)
    boxes = find_box(elements, 10, (0, 0, 80, 80), tol)
    check(boxes, "missing 80 x 80 pad on layer 10")
    texts = [e for e in elements if e.get("type") == "text" and e.get("text") == "PAD1"]
    check(texts, "missing label PAD1")
    tx, ty = texts[0]["points"][0]
    check(0 <= tx <= 80 and 80 <= ty <= 100, "label PAD1 is not above the pad")
    extras = [e for e in elements if e not in boxes and e not in texts]
    check(not extras, "unexpected extra elements")


def gold_l2_array(client, ctx):
    elements = []
    for i in range(4):
        for j in range(4):
            x, y = i * 3.0, j * 3.0
            elements.append({"type": "box", "layer": 31, "points": [[x, y], [x + 1, y + 1]]})
    client.call("le_elements_add", {"elements": elements})


def check_l2_array(client, ctx, answer, log):
    tol = units_tol(client)
    elements = [e for e in current_elements(client) if e.get("layer") == 31]
    require_count(elements, 16, "contacts")
    expect = set()
    for i in range(4):
        for j in range(4):
            expect.add((i * 3.0, j * 3.0))
    found = set()
    for element in elements:
        x1, y1, x2, y2 = bbox_of(element)
        check(near(x2 - x1, 1, tol) and near(y2 - y1, 1, tol), "contact is not 1 x 1")
        found.add((round(x1, 6), round(y1, 6)))
        matched = False
        for ex, ey in expect:
            if near(x1, ex, tol) and near(y1, ey, tol):
                matched = True
                break
        check(matched, "contact at (%s, %s) is off the 3 um pitch" % (x1, y1))
    extras = [e for e in current_elements(client) if e.get("layer") != 31]
    check(not extras, "unexpected extra elements")


def gold_l2_cellref(client, ctx):
    client.call("le_cell_create", {"name": "LEAF"})
    client.call("le_elements_add", {"cell": "LEAF", "elements": [
        {"type": "box", "layer": 1, "points": [[0, 0], [10, 2]]},
    ]})
    client.call("le_elements_add", {"elements": [
        {"type": "cellref", "cell": "LEAF", "points": [[5, 5]], "trans": {"angle": 90}},
    ]})


def check_l2_cellref(client, ctx, answer, log):
    info = client.call("le_cell_info")
    refs = query(client, types=["cellref"])
    check(refs, "no cell reference in the open cell")
    check(refs[0].get("cell") == "LEAF", "reference is not LEAF")
    origin = refs[0]["points"][0]
    tol = units_tol(client)
    check(near(origin[0], 5, tol) and near(origin[1], 5, tol), "origin is not (5, 5)")
    bbox = info.get("bbox") or {}
    # 90 degree placement of a 10 x 2 box at (5, 5) occupies x 5..7, y -5..5
    # or the opposite sense x 3..5, y 5..15. Either rotation by 90 is accepted
    # if the instance is rotated and the leaf itself stays 10 x 2.
    leaf = client.call("le_cell_info", {"cell": "LEAF"})
    lb = leaf.get("bbox") or {}
    check(near(lb.get("right") - lb.get("left"), 10, tol)
          and near(lb.get("top") - lb.get("bottom"), 2, tol),
          "LEAF is not a 10 x 2 box")
    width = bbox.get("right") - bbox.get("left")
    height = bbox.get("top") - bbox.get("bottom")
    check(near(width, 2, tol) and near(height, 10, tol),
          "instance is not rotated by 90 degrees")


def setup_l2_boolean(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 1, "points": [[0, 0], [10, 10]]},
        {"type": "box", "layer": 2, "points": [[5, 5], [15, 15]]},
    ]})


def gold_l2_boolean(client, ctx):
    client.call("le_boolean", {"op": "or", "layer_a": 1, "layer_b": 2, "layer_result": 4})


def check_l2_boolean(client, ctx, answer, log):
    tol = units_tol(client)
    check(find_box(current_elements(client), 1, (0, 0, 10, 10), tol), "source box on layer 1 is gone")
    check(find_box(current_elements(client), 2, (5, 5, 15, 15), tol), "source box on layer 2 is gone")
    result = query(client, layers=[4])
    check(result, "no result on layer 4")
    xs, ys = [], []
    for element in result:
        x1, y1, x2, y2 = bbox_of(element)
        xs.extend([x1, x2])
        ys.extend([y1, y2])
    check(near(min(xs), 0, tol) and near(min(ys), 0, tol)
          and near(max(xs), 15, tol) and near(max(ys), 15, tol),
          "union bbox is not 0,0 to 15,15")


# --- level 3 ---

def prepare_l3_summary(ctx):
    path = os.path.join(ctx["workdir"], "summary.gds")

    def draw(client):
        client.call("le_cell_create", {"name": "CHIP", "open": True})
        client.call("le_elements_add", {"elements": [
            {"type": "box", "layer": 1, "points": [[0, 0], [20, 10]]},
            {"type": "box", "layer": 2, "points": [[2, 2], [8, 8]]},
            {"type": "text", "layer": 4, "text": "CHIP", "points": [[10, 12]]},
        ]})

    _save_design(draw, path)
    ctx["gds"] = path


def prompt_l3_summary(ctx):
    return (
        "Open the layout file %s. Report the user unit, the top cell that holds "
        "the drawing, the layer numbers that carry shapes, and the bounding box "
        "of that top cell in user units."
        % ctx["gds"]
        + JSON_HINT
        + ' Use keys userunits, top, layers, bbox with left, bottom, right, top.'
    )


def gold_l3_summary(client, ctx):
    client.call("le_open_file", {"path": ctx["gds"]})
    return (
        '{"userunits": 0.001, "top": "CHIP", "layers": [1, 2, 4], '
        '"bbox": {"left": 0, "bottom": 0, "right": 20, "top": 12}}'
    )


def check_l3_summary(client, ctx, answer, log):
    data = parse_answer_json(answer)
    summary = client.call("le_design_summary")
    check(summary.get("filename"), "design file is not open")
    tops = [c for c in summary.get("top_cells") or [] if c.get("elements")]
    check(tops, "no drawn top cell")
    top = None
    for cell in summary.get("top_cells") or []:
        if cell.get("name") == "CHIP":
            top = cell
            break
    check(top, "CHIP is missing")
    tol = units_tol(client)
    check(near(data.get("userunits"), summary.get("userunits"), 1e-12), "wrong userunits")
    check(data.get("top") == "CHIP", "wrong top cell")
    layers = set(int(x) for x in (data.get("layers") or []))
    check(layers == {1, 2, 4}, "wrong layers: %s" % layers)
    bbox = data.get("bbox") or {}
    expect = top.get("bbox") or {}
    for key in ("left", "bottom", "right", "top"):
        check(near(bbox.get(key), expect.get(key), tol), "bbox.%s is wrong" % key)


def prepare_l3_hierarchy(ctx):
    path = os.path.join(ctx["workdir"], "hier.gds")

    def draw(client):
        client.call("le_cell_create", {"name": "C"})
        client.call("le_elements_add", {"cell": "C", "elements": [
            {"type": "box", "layer": 1, "points": [[0, 0], [2, 2]]},
        ]})
        client.call("le_cell_create", {"name": "B"})
        client.call("le_elements_add", {"cell": "B", "elements": [
            {"type": "cellref", "cell": "C", "points": [[0, 0]]},
        ]})
        client.call("le_cell_create", {"name": "A", "open": True})
        client.call("le_elements_add", {"elements": [
            {"type": "cellref", "cell": "B", "points": [[0, 0]]},
        ]})

    _save_design(draw, path)
    ctx["gds"] = path


def prompt_l3_hierarchy(ctx):
    return (
        "Open the layout file %s. How many cells are in the file, what is the "
        "top cell, and how deep is the hierarchy counted as the number of cell "
        "levels from the top to the leaf?"
        % ctx["gds"]
        + JSON_HINT
        + " Use keys cell_count, top, depth. A single cell with no reference has depth 1."
    )


def gold_l3_hierarchy(client, ctx):
    client.call("le_open_file", {"path": ctx["gds"]})
    summary = client.call("le_design_summary")
    return '{"cell_count": %d, "top": "A", "depth": 3}' % int(summary.get("cell_count"))


def check_l3_hierarchy(client, ctx, answer, log):
    data = parse_answer_json(answer)
    summary = client.call("le_design_summary")
    check(summary.get("filename"), "design file is not open")
    check(int(data.get("cell_count")) == int(summary.get("cell_count")),
          "cell_count is %s, file has %s" % (data.get("cell_count"), summary.get("cell_count")))
    check(data.get("top") == "A", "top is not A")
    check(int(data.get("depth")) == 3, "depth is not 3")


def setup_l3_area(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 2, "points": [[0, 0], [10, 4]]},
        {"type": "box", "layer": 2, "points": [[20, 0], [26, 5]]},
        {"type": "box", "layer": 1, "points": [[0, 10], [3, 13]]},
    ]})


def gold_l3_area(client, ctx):
    return '{"layer": 2, "area": 70}'


def check_l3_area(client, ctx, answer, log):
    data = parse_answer_json(answer)
    check(int(data.get("layer")) == 2, "layer is not 2")
    area = area_of_layer(client, 2)
    check(near(data.get("area"), area, 0.05), "area is %s, expected %s" % (data.get("area"), area))
    check(near(area, 70, 0.05), "setup area drifted")


def setup_l3_count(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 1, "points": [[0, 0], [4, 4]]},
        {"type": "box", "layer": 1, "points": [[10, 0], [14, 4]]},
        {"type": "box", "layer": 1, "points": [[20, 0], [24, 4]]},
        {"type": "box", "layer": 2, "points": [[0, 10], [4, 14]]},
    ]})
    client.call("le_view_set", {"fit": True})


def gold_l3_count(client, ctx):
    return '{"layer": 1, "boxes": 3}'


def check_l3_count(client, ctx, answer, log):
    data = parse_answer_json(answer)
    check(int(data.get("layer")) == 1, "layer is not 1")
    check(int(data.get("boxes")) == 3, "box count is not 3")
    check(any(item.get("tool") in ("le_screenshot", "le_elements_query", "le_cell_info",
                                   "le_design_summary") for item in log),
          "model did not inspect the design")


# --- level 4 ---

def setup_l4_move(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 1, "points": [[0, 0], [6, 4]]},
        {"type": "text", "layer": 4, "text": "MOVE_ME", "points": [[3, 5]]},
        {"type": "box", "layer": 1, "points": [[20, 0], [26, 4]]},
        {"type": "text", "layer": 4, "text": "KEEP", "points": [[23, 5]]},
    ]})


def gold_l4_move(client, ctx):
    elements = query(client, types=["box"], layers=[1])
    target = None
    for element in elements:
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, 0, 0.01):
            target = element
            break
    client.call("le_elements_modify", {"elements": [{
        "index": target["index"], "fp": target["fp"],
        "set": {"points": [[10, 0], [16, 4]]},
    }]})
    texts = query(client, types=["text"])
    for element in texts:
        if element.get("text") == "MOVE_ME":
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[13, 5]]},
            }]})


def check_l4_move(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = query(client, types=["box"], layers=[1])
    require_count(boxes, 2, "boxes")
    check(find_box(boxes, 1, (10, 0, 16, 4), tol), "MOVE_ME box was not shifted by 10 in x")
    check(find_box(boxes, 1, (20, 0, 26, 4), tol), "KEEP box moved")
    texts = {e.get("text"): e for e in query(client, types=["text"])}
    check("MOVE_ME" in texts and "KEEP" in texts, "a label is missing")
    mx = texts["MOVE_ME"]["points"][0][0]
    check(near(mx, 13, 1.0), "MOVE_ME label did not follow the box")


def setup_l4_delete(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 1, "points": [[0, 0], [0.4, 0.4]]},
        {"type": "box", "layer": 1, "points": [[2, 0], [2.5, 0.5]]},
        {"type": "box", "layer": 1, "points": [[5, 0], [9, 3]]},
        {"type": "box", "layer": 1, "points": [[12, 0], [18, 4]]},
    ]})


def gold_l4_delete(client, ctx):
    doomed = []
    for element in query(client, layers=[1]):
        x1, y1, x2, y2 = bbox_of(element)
        if (x2 - x1) * (y2 - y1) < 1.0:
            doomed.append({"index": element["index"], "fp": element["fp"]})
    if doomed:
        client.call("le_elements_delete", {"elements": doomed})


def check_l4_delete(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = query(client, layers=[1])
    require_count(boxes, 2, "remaining boxes")
    check(find_box(boxes, 1, (5, 0, 9, 3), tol), "large box 5,0-9,3 is missing")
    check(find_box(boxes, 1, (12, 0, 18, 4), tol), "large box 12,0-18,4 is missing")


def setup_l4_mirror(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 1, "points": [[2, 0], [8, 4]]},
        {"type": "text", "layer": 4, "text": "PAD", "points": [[5, 5]]},
    ]})


def gold_l4_mirror(client, ctx):
    box = query(client, types=["box"])[0]
    client.call("le_select", {"mode": "elements", "elements": [
        {"index": box["index"], "fp": box["fp"]},
    ]})
    client.call("le_selection_transform", {
        "op": "mirror", "x1": 0, "y1": 0, "x2": 0, "y2": 1,
    })


def check_l4_mirror(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = query(client, types=["box"], layers=[1])
    require_count(boxes, 1, "boxes")
    check(find_box(boxes, 1, (-8, 0, -2, 4), tol), "pad was not mirrored across x = 0")
    texts = query(client, types=["text"])
    check(texts and texts[0].get("text") == "PAD", "label PAD is missing")
    check(near(texts[0]["points"][0][0], 5, tol), "label PAD moved")


def setup_l4_left(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 1, "points": [[0, 0], [4, 4]]},
        {"type": "box", "layer": 1, "points": [[10, 0], [14, 4]]},
    ]})


def gold_l4_left(client, ctx):
    for element in query(client, layers=[1]):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, 0, 0.01):
            client.call("le_elements_delete", {"elements": [
                {"index": element["index"], "fp": element["fp"]},
            ]})
            # fingerprints change after a delete; query again if needed
            break


def check_l4_left(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = query(client, layers=[1])
    require_count(boxes, 1, "boxes")
    check(find_box(boxes, 1, (10, 0, 14, 4), tol), "the right-hand box is gone")


# --- level 5 ---

SPACE_DECK = (
    "units 1e-6\n"
    "layer m1 = input(1, 0)\n"
    "check \"M1.W\" : width(m1) < 1 um\n"
    "check \"M1.S\" : space(m1) < 0.5 um\n"
)


def setup_l5_drc(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 1, "points": [[0, 0], [4, 4]]},
        {"type": "box", "layer": 1, "points": [[4.2, 0], [8.2, 4]]},
        {"type": "box", "layer": 1, "points": [[12, 0], [12.4, 4]]},
    ]})


def gold_l5_drc(client, ctx):
    result = client.call("le_drc_run", {"deck_text": SPACE_DECK})
    n = len(result.get("violations") or [])
    return '{"violations": %d}' % n


def check_l5_drc(client, ctx, answer, log):
    data = parse_answer_json(answer)
    truth = client.call("le_drc_run", {"deck_text": SPACE_DECK})
    expect = len(truth.get("violations") or [])
    check(int(data.get("violations")) == expect,
          "violations is %s, expected %s" % (data.get("violations"), expect))
    check(any(item.get("tool") == "le_drc_run" for item in log),
          "model did not run le_drc_run")


def setup_l5_fix(client, ctx):
    client.call("le_layer_set", {"layer": 32, "type": "conductor", "name": "MET1"})
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 32, "points": [[0, 0], [20, 2]]},
        {"type": "box", "layer": 32, "points": [[0, 2.2], [20, 4.2]]},
        {"type": "text", "layer": 32, "text": "NETA", "points": [[1, 1]]},
        {"type": "text", "layer": 32, "text": "NETB", "points": [[1, 3.2]]},
    ]})


def gold_l5_fix(client, ctx):
    for element in query(client, types=["box"], layers=[32]):
        x1, y1, x2, y2 = bbox_of(element)
        if y1 > 2:
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[0, 2.6], [20, 4.6]]},
            }]})
            break
    for element in query(client, types=["text"], layers=[32]):
        if element.get("text") == "NETB":
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[1, 3.6]]},
            }]})


def check_l5_fix(client, ctx, answer, log):
    deck = (
        "units 1e-6\n"
        "layer m1 = input(32, 0)\n"
        "check \"M1.S\" : space(m1) < 0.5 um\n"
    )
    result = client.call("le_drc_run", {"deck_text": deck})
    check(not result.get("violations"), "spacing is still below 0.5 um")
    boxes = query(client, types=["box"], layers=[32])
    require_count(boxes, 2, "metal wires")
    net = client.call("le_netlist_extract")
    names = set(net.get("external") or [])
    check("NETA" in names and "NETB" in names, "a named net was lost: %s" % names)
    check(len(net.get("nets") or []) >= 2, "the two wires are no longer separate nets")


def setup_l5_netlist(client, ctx):
    client.call("le_layer_set", {"layer": 32, "type": "conductor", "name": "MET1"})
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 32, "points": [[0, 0], [10, 2]]},
        {"type": "box", "layer": 32, "points": [[10, 0], [20, 2]]},
        {"type": "box", "layer": 32, "points": [[0, 6], [8, 8]]},
        {"type": "text", "layer": 32, "text": "IN", "points": [[2, 1]]},
        {"type": "text", "layer": 32, "text": "OUT", "points": [[2, 7]]},
    ]})


def gold_l5_netlist(client, ctx):
    return '{"nets": ["IN", "OUT"]}'


def check_l5_netlist(client, ctx, answer, log):
    data = parse_answer_json(answer)
    names = set(data.get("nets") or [])
    check(names == {"IN", "OUT"}, "nets is %s" % names)
    extracted = set(client.call("le_netlist_extract").get("external") or [])
    check(extracted == {"IN", "OUT"}, "extracted nets changed")


def gold_l5_divider(client, ctx):
    client.call("le_schematic_create", {"sheet": "div"})
    for spec in [
        {"type": "device", "library": "analogLib", "component": "res2",
         "name": "R1", "points": [[0, 40]]},
        {"type": "device", "library": "analogLib", "component": "res2",
         "name": "R2", "points": [[0, -40]]},
        {"type": "device", "library": "sources", "component": "Vdc",
         "name": "V1", "points": [[-80, 0]]},
        {"type": "ground", "points": [[0, -120]]},
        {"type": "ground", "points": [[-80, -80]]},
        {"type": "wire", "points": [[-50, 0], [-50, 40], [0, 40]]},
        {"type": "wire", "points": [[0, -20], [0, -40]]},
        {"type": "wire", "points": [[0, -100], [0, -120]]},
        {"type": "wire", "points": [[-110, 0], [-110, -80], [-80, -80]]},
    ]:
        client.call("le_schematic_add", spec)


def check_l5_divider(client, ctx, answer, log):
    info = client.call("le_schematic_info")
    check(info.get("has_schematic"), "no schematic")
    net = client.call("le_schematic_netlist", {"type": "spice"})
    divider_ok(net.get("netlist") or "")


# --- level 6 ---

def gold_l6_ring(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 5, "points": [[0, 0], [40, 2]]},
        {"type": "box", "layer": 5, "points": [[0, 38], [40, 40]]},
        {"type": "box", "layer": 5, "points": [[0, 2], [2, 38]]},
        {"type": "box", "layer": 5, "points": [[38, 2], [40, 38]]},
    ]})


def check_l6_ring(client, ctx, answer, log):
    tol = units_tol(client)
    shapes = query(client, layers=[5])
    check(shapes, "no shapes on layer 5")
    xs, ys = [], []
    for element in shapes:
        x1, y1, x2, y2 = bbox_of(element)
        xs.extend([x1, x2])
        ys.extend([y1, y2])
    check(near(min(xs), 0, tol) and near(min(ys), 0, tol)
          and near(max(xs), 40, tol) and near(max(ys), 40, tol),
          "ring bbox is not 0,0 to 40,40")
    hole = query(client, layers=[5], region={
        "left": 16, "bottom": 16, "right": 24, "top": 24,
    })
    check(not hole, "the centre of the ring is not empty")
    for region in (
        {"left": 0, "bottom": 0, "right": 40, "top": 2.5},
        {"left": 0, "bottom": 37.5, "right": 40, "top": 40},
        {"left": 0, "bottom": 0, "right": 2.5, "top": 40},
        {"left": 37.5, "bottom": 0, "right": 40, "top": 40},
    ):
        check(query(client, layers=[5], region=region), "a side of the ring is missing")


PAD_ORIGINS = [
    (0, 0), (100, 0), (200, 0),
    (0, 100), (200, 100),
    (0, 200), (100, 200), (200, 200),
]


def gold_l6_padframe(client, ctx):
    client.call("le_cell_create", {"name": "PAD"})
    client.call("le_elements_add", {"cell": "PAD", "elements": [
        {"type": "box", "layer": 49, "points": [[0, 0], [60, 60]]},
        {"type": "text", "layer": 4, "text": "PAD", "points": [[30, 30]]},
    ]})
    client.call("le_cell_create", {"name": "FRAME", "open": True})
    elements = []
    for x, y in PAD_ORIGINS:
        elements.append({"type": "cellref", "cell": "PAD", "points": [[x, y]]})
    client.call("le_elements_add", {"elements": elements})


def check_l6_padframe(client, ctx, answer, log):
    tol = units_tol(client)
    listed = client.call("le_cells_list")
    names = [c.get("name") for c in (listed.get("cells") or [])]
    check("PAD" in names, "cell PAD is missing")
    pad = client.call("le_cell_info", {"cell": "PAD"})
    pb = pad.get("bbox") or {}
    check(near(pb.get("right") - pb.get("left"), 60, tol)
          and near(pb.get("top") - pb.get("bottom"), 60, tol),
          "PAD is not 60 x 60")
    # find a cell with 8 PAD references
    found = False
    summary = client.call("le_design_summary")
    for top in summary.get("top_cells") or []:
        refs = query(client, cell=top.get("name"), types=["cellref"])
        pads = [r for r in refs if r.get("cell") == "PAD"]
        if len(pads) != 8:
            continue
        origins = [(r["points"][0][0], r["points"][0][1]) for r in pads]
        ok = True
        for ex, ey in PAD_ORIGINS:
            if not any(near(x, ex, tol) and near(y, ey, tol) for x, y in origins):
                ok = False
                break
        if ok:
            found = True
            break
    check(found, "no top cell holds eight PAD instances on the 100 um frame")


def setup_l6_cmos(client, ctx):
    client.call("le_cell_create", {"name": "INVX", "open": True})
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 4, "points": [[0, 12], [20, 24]]},
        {"type": "box", "layer": 10, "points": [[4, 2], [16, 8]]},
        {"type": "box", "layer": 10, "points": [[4, 16], [16, 22]]},
        {"type": "box", "layer": 12, "points": [[9, 0], [11, 24]]},
        {"type": "box", "layer": 31, "points": [[5, 4], [7, 6]]},
        {"type": "box", "layer": 31, "points": [[13, 4], [15, 6]]},
        {"type": "box", "layer": 31, "points": [[5, 18], [7, 20]]},
        {"type": "box", "layer": 31, "points": [[13, 18], [15, 20]]},
        {"type": "box", "layer": 32, "points": [[4, 3], [8, 7]]},
        {"type": "box", "layer": 32, "points": [[12, 3], [16, 7]]},
        {"type": "box", "layer": 32, "points": [[4, 17], [8, 21]]},
        {"type": "box", "layer": 32, "points": [[12, 17], [16, 21]]},
        {"type": "box", "layer": 32, "points": [[12, 7], [16, 17]]},
        {"type": "box", "layer": 12, "points": [[0, 11], [9, 13]]},
        {"type": "text", "layer": 230, "text": "IN", "points": [[1, 12]]},
        {"type": "text", "layer": 230, "text": "OUT", "points": [[17, 12]]},
        {"type": "text", "layer": 230, "text": "VDD", "points": [[6, 19]]},
        {"type": "text", "layer": 230, "text": "VSS", "points": [[6, 5]]},
    ]})


def gold_l6_cmos(client, ctx):
    return '{"cell": "INVX", "terminals": ["IN", "OUT", "VDD", "VSS"]}'


def check_l6_cmos(client, ctx, answer, log):
    data = parse_answer_json(answer)
    check(data.get("cell") == "INVX", "cell is not INVX")
    terms = set(data.get("terminals") or [])
    check(terms == {"IN", "OUT", "VDD", "VSS"}, "terminals are %s" % terms)
    labels = {e.get("text") for e in query(client, types=["text"])}
    check({"IN", "OUT", "VDD", "VSS"} <= labels, "setup labels missing")


def setup_l6_subcell(client, ctx):
    client.call("le_cell_create", {"name": "UNIT"})
    client.call("le_elements_add", {"cell": "UNIT", "elements": [
        {"type": "box", "layer": 1, "points": [[0, 0], [4, 4]]},
        {"type": "box", "layer": 1, "points": [[4.2, 0], [8.2, 4]]},
    ]})
    client.call("le_cell_create", {"name": "TOP", "open": True})
    client.call("le_elements_add", {"elements": [
        {"type": "cellref", "cell": "UNIT", "points": [[0, 0]]},
        {"type": "cellref", "cell": "UNIT", "points": [[20, 0]]},
        {"type": "cellref", "cell": "UNIT", "points": [[0, 20]]},
        {"type": "cellref", "cell": "UNIT", "points": [[20, 20]]},
    ]})


def gold_l6_subcell(client, ctx):
    client.call("le_cell_open", {"cell": "UNIT"})
    boxes = query(client, layers=[1])
    right = max(boxes, key=lambda e: bbox_of(e)[0])
    client.call("le_elements_modify", {"elements": [{
        "index": right["index"], "fp": right["fp"],
        "set": {"points": [[4.6, 0], [8.6, 4]]},
    }]})
    client.call("le_cell_open", {"cell": "TOP"})


def check_l6_subcell(client, ctx, answer, log):
    deck = (
        "units 1e-6\n"
        "layer a = input(1, 0)\n"
        "check \"S\" : space(a) < 0.5 um\n"
    )
    result = client.call("le_drc_run", {"deck_text": deck, "cell": "UNIT"})
    check(not result.get("violations"), "UNIT still has a spacing violation")
    refs = query(client, cell="TOP", types=["cellref"])
    check(len(refs) == 4, "TOP does not keep four UNIT instances")
    check(all(r.get("cell") == "UNIT" for r in refs), "an instance is not UNIT")


AREAS = []
for row in range(2):
    for col in range(4):
        AREAS.append((col * 120.0, row * 120.0, col * 120.0 + 100.0, row * 120.0 + 100.0))
RADII = [4, 5, 6, 7, 8, 9, 10, 11]


def gold_l6_circles(client, ctx):
    for index, (x1, y1, x2, y2) in enumerate(AREAS):
        layer = index + 1
        radius = RADII[index]
        elements = [{
            "type": "box", "layer": layer, "points": [[x1, y1], [x2, y2]],
        }]
        placed = []
        step = radius * 2 + 2
        y = y1 + radius + 2
        while y + radius <= y2 - 2:
            x = x1 + radius + 2
            while x + radius <= x2 - 2:
                elements.append({
                    "type": "circle", "layer": layer,
                    "center": [x, y], "radius": radius,
                })
                placed.append((x, y, radius))
                x += step
            y += step
        client.call("le_elements_add", {"elements": elements})


def check_l6_circles(client, ctx, answer, log):
    tol = units_tol(client)
    for index, (x1, y1, x2, y2) in enumerate(AREAS):
        layer = index + 1
        radius = RADII[index]
        shapes = query(client, layers=[layer])
        frames = find_box(shapes, layer, (x1, y1, x2, y2), tol)
        check(frames, "area %d has no 100 x 100 frame" % (index + 1))
        circles = []
        for element in shapes:
            circle = element.get("circle")
            if not circle:
                continue
            cx, cy = circle["center"]
            rr = circle["radius"]
            check(near(rr, radius, 0.2), "area %d radius is %s, expected %s" % (
                index + 1, rr, radius))
            check(x1 + rr - tol <= cx <= x2 - rr + tol
                  and y1 + rr - tol <= cy <= y2 - rr + tol,
                  "a circle leaves area %d" % (index + 1))
            circles.append((cx, cy, rr))
        check(len(circles) >= 4, "area %d has fewer than 4 circles" % (index + 1))
        for i in range(len(circles)):
            for j in range(i + 1, len(circles)):
                check(not circles_overlap(circles[i], circles[j]),
                      "circles overlap in area %d" % (index + 1))


def setup_l6_nm(client, ctx):
    client.call("le_execute_macro", {"code":
        "int main() {\n"
        "  layout->drawing->userunits = 1.0;\n"
        "  return 0;\n"
        "}\n"})


def gold_l6_nm(client, ctx):
    # userunits = 1 and databaseunits = 1 nm, so 1 user unit is 1 nm.
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 2, "points": [[5000, 9000], [9000, 15000]]},
    ]})


def check_l6_nm(client, ctx, answer, log):
    info = session(client)
    check(near(info.get("userunits"), 1.0, 1e-12), "userunits is no longer 1")
    require_box(client, 2, (5000, 9000, 9000, 15000))


SPIRAL_MACRO = r"""
int main() {
  cell *c = layout->drawing->currentCell;
  int w = layout->drawing->uuToDBU(2);
  int pitch = layout->drawing->uuToDBU(6);
  int x = 0;
  int y = 0;
  pointArray pts;
  pts.attach(x, y);
  int seglen = 5;
  int dir = 0;
  for (int i = 0; i < 10; i++) {
    if (dir == 0) x += seglen * pitch;
    if (dir == 1) y += seglen * pitch;
    if (dir == 2) x -= seglen * pitch;
    if (dir == 3) y -= seglen * pitch;
    pts.attach(x, y);
    dir = dir + 1;
    if (dir == 4) dir = 0;
    if (i % 2 == 1) seglen = seglen - 1;
  }
  c->addPath(pts, 32, w);
  return 0;
}
"""


def gold_l6_spiral(client, ctx):
    result = client.call("le_execute_macro", {"code": SPIRAL_MACRO})
    check(result.get("exit_code") == 0, "gold spiral macro failed: %s" % result.get("report"))


def check_l6_spiral(client, ctx, answer, log):
    tol = units_tol(client)
    paths = [e for e in query(client, layers=[32]) if e.get("type") == "path"]
    check(paths, "no path on layer 32")
    path = max(paths, key=lambda e: len(e.get("points") or []))
    check(len(path.get("points") or []) >= 8, "spiral path has too few vertices")
    check(near(path.get("width"), 2, 0.2), "path width is not 2")
    x1, y1, x2, y2 = bbox_of(path)
    check((x2 - x1) >= 20 and (y2 - y1) >= 20, "spiral is too small")


# --- layout recognition on an existing design ---

GAP_BARS = [
    (0, 0, 10, 20),
    (18, 0, 28, 20),
    (33, 0, 43, 20),
    (55, 0, 65, 20),
    (73, 0, 83, 20),
]


def _boxes(client, layer, cell=None):
    kwargs = {"layers": [layer], "types": ["box", "polygon"]}
    if cell:
        kwargs["cell"] = cell
    items = query(client, **kwargs)
    items.sort(key=lambda e: (bbox_of(e)[0], bbox_of(e)[1]))
    return items


def _gaps_x(boxes):
    gaps = []
    for i in range(len(boxes) - 1):
        gaps.append(bbox_of(boxes[i + 1])[0] - bbox_of(boxes[i])[2])
    return gaps


def _add_gap_bars(client, cell=None):
    elements = [
        {"type": "box", "layer": 1, "points": [[x1, y1], [x2, y2]]}
        for x1, y1, x2, y2 in GAP_BARS
    ]
    args = {"elements": elements}
    if cell:
        args["cell"] = cell
    client.call("le_elements_add", args)


def setup_l4_gap(client, ctx):
    _add_gap_bars(client)


def gold_l4_gap(client, ctx):
    while True:
        target = None
        for element in _boxes(client, 1):
            x1 = bbox_of(element)[0]
            if any(near(x1, origin, 0.01) for origin in (33, 55, 73)):
                target = element
                break
        if target is None:
            return
        x1, y1, x2, y2 = bbox_of(target)
        client.call("le_elements_modify", {"elements": [{
            "index": target["index"], "fp": target["fp"],
            "set": {"points": [[x1 + 3, y1], [x2 + 3, y2]]},
        }]})


def check_l4_gap(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 1)
    require_count(boxes, 5, "bars")
    for element in boxes:
        x1, y1, x2, y2 = bbox_of(element)
        check(near(x2 - x1, 10, tol) and near(y2 - y1, 20, tol),
              "a bar changed size")
        check(near(y1, 0, tol) and near(y2, 20, tol), "a bar moved in y")
    check(near(bbox_of(boxes[0])[0], 0, tol), "the first bar moved")
    gaps = _gaps_x(boxes)
    expect = [8, 8, 12, 8]
    for got, want in zip(gaps, expect):
        check(near(got, want, tol), "gaps are %s, expected %s" % (gaps, expect))
    extras = [e for e in current_elements(client) if e.get("layer") != 1]
    check(not extras, "unexpected extra elements")


def setup_l4_gap_find(client, ctx):
    _add_gap_bars(client)


def gold_l4_gap_find(client, ctx):
    return '{"gap_um": 5, "left": 28, "right": 33}'


def check_l4_gap_find(client, ctx, answer, log):
    data = parse_answer_json(answer)
    tol = units_tol(client)
    check(near(data.get("gap_um"), 5, tol), "gap_um is not 5")
    check(near(data.get("left"), 28, tol), "left edge of the 5 um gap is wrong")
    check(near(data.get("right"), 33, tol), "right edge of the 5 um gap is wrong")
    boxes = _boxes(client, 1)
    gaps = _gaps_x(boxes)
    check(any(near(g, 5, tol) for g in gaps), "the design was changed")


WIDTH_TRACES = [
    (0, 0, 30, 4),
    (0, 10, 30, 12),
    (0, 20, 30, 24),
    (0, 30, 30, 36),
]


def setup_l4_width(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 2, "points": [[x1, y1], [x2, y2]]}
        for x1, y1, x2, y2 in WIDTH_TRACES
    ]})


def gold_l4_width(client, ctx):
    for element in _boxes(client, 2):
        x1, y1, x2, y2 = bbox_of(element)
        if near(y2 - y1, 2, 0.01):
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[x1, y1], [x2, y1 + 3]]},
            }]})
            return


def check_l4_width(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 2)
    require_count(boxes, 4, "traces")
    widths = sorted(round(bbox_of(e)[3] - bbox_of(e)[1], 6) for e in boxes)
    expect = [3, 4, 4, 6]
    for got, want in zip(widths, expect):
        check(near(got, want, tol), "widths are %s, expected %s" % (widths, expect))
    for element in boxes:
        x1, y1, x2, y2 = bbox_of(element)
        check(near(x1, 0, tol) and near(x2, 30, tol), "a trace changed length")
    # the former 2 um trace stayed on its baseline y = 10
    thin = [e for e in boxes if near(bbox_of(e)[1], 10, tol)]
    check(thin and near(bbox_of(thin[0])[3] - bbox_of(thin[0])[1], 3, tol),
          "the 2 um trace was not widened to 3 um")


CONTACT_PITCH = 3.0
CONTACT_MISSING = (6.0, 6.0)


def setup_l5_missing(client, ctx):
    elements = []
    for i in range(4):
        for j in range(4):
            x, y = i * CONTACT_PITCH, j * CONTACT_PITCH
            if near(x, CONTACT_MISSING[0], 0.01) and near(y, CONTACT_MISSING[1], 0.01):
                continue
            elements.append({"type": "box", "layer": 31, "points": [[x, y], [x + 1, y + 1]]})
    client.call("le_elements_add", {"elements": elements})


def gold_l5_missing(client, ctx):
    x, y = CONTACT_MISSING
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 31, "points": [[x, y], [x + 1, y + 1]]},
    ]})


def check_l5_missing(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 31)
    require_count(boxes, 16, "contacts")
    found = []
    for element in boxes:
        x1, y1, x2, y2 = bbox_of(element)
        check(near(x2 - x1, 1, tol) and near(y2 - y1, 1, tol), "a contact is not 1 x 1")
        found.append((x1, y1))
    for i in range(4):
        for j in range(4):
            x, y = i * CONTACT_PITCH, j * CONTACT_PITCH
            check(any(near(fx, x, tol) and near(fy, y, tol) for fx, fy in found),
                  "missing contact at (%s, %s)" % (x, y))


def setup_l5_label(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 10, "points": [[0, 0], [10, 10]]},
        {"type": "box", "layer": 10, "points": [[20, 0], [30, 10]]},
        {"type": "box", "layer": 10, "points": [[40, 0], [50, 10]]},
        {"type": "text", "layer": 4, "text": "A", "points": [[5, 5]]},
        {"type": "text", "layer": 4, "text": "B", "points": [[45, 5]]},
        {"type": "text", "layer": 4, "text": "C", "points": [[25, 5]]},
    ]})


def _move_label(client, name, point):
    for element in query(client, types=["text"]):
        if element.get("text") == name:
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [list(point)]},
            }]})
            return


def gold_l5_label(client, ctx):
    _move_label(client, "B", (25, 5))
    _move_label(client, "C", (45, 5))


def check_l5_label(client, ctx, answer, log):
    tol = units_tol(client)
    pads = _boxes(client, 10)
    require_count(pads, 3, "pads")
    texts = {e.get("text"): e for e in query(client, types=["text"])}
    check(set(texts) == {"A", "B", "C"}, "labels changed")
    expect = {"A": (5, 5), "B": (25, 5), "C": (45, 5)}
    for name, point in expect.items():
        px, py = texts[name]["points"][0]
        check(near(px, point[0], tol) and near(py, point[1], tol),
              "label %s is not on its pad" % name)
    for element in pads:
        x1, y1, x2, y2 = bbox_of(element)
        check(near(x2 - x1, 10, tol) and near(y1, 0, tol), "a pad moved")


def setup_l5_short(client, ctx):
    client.call("le_layer_set", {"layer": 32, "type": "conductor", "name": "MET1"})
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 32, "points": [[0, 0], [20, 2]]},
        {"type": "box", "layer": 32, "points": [[0, 6], [20, 8]]},
        {"type": "box", "layer": 32, "points": [[8, 2], [10, 6]]},
        {"type": "text", "layer": 32, "text": "NETA", "points": [[2, 1]]},
        {"type": "text", "layer": 32, "text": "NETB", "points": [[2, 7]]},
    ]})


def gold_l5_short(client, ctx):
    for element in _boxes(client, 32):
        x1, y1, x2, y2 = bbox_of(element)
        if (x2 - x1) < 4 and (y2 - y1) > 3:
            client.call("le_elements_delete", {"elements": [
                {"index": element["index"], "fp": element["fp"]},
            ]})
            return


def check_l5_short(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 32)
    require_count(boxes, 2, "metal wires")
    check(find_box(boxes, 32, (0, 0, 20, 2), tol), "NETA wire changed")
    check(find_box(boxes, 32, (0, 6, 20, 8), tol), "NETB wire changed")
    net = client.call("le_netlist_extract")
    names = set(net.get("external") or [])
    check(names == {"NETA", "NETB"}, "nets are %s" % names)
    check(len(net.get("nets") or []) == 2, "the short is still there")


def setup_l5_open(client, ctx):
    client.call("le_layer_set", {"layer": 32, "type": "conductor", "name": "MET1"})
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 32, "points": [[0, 0], [8, 2]]},
        {"type": "box", "layer": 32, "points": [[9, 0], [20, 2]]},
        {"type": "box", "layer": 32, "points": [[0, 6], [20, 8]]},
        {"type": "text", "layer": 32, "text": "NETA", "points": [[2, 1]]},
        {"type": "text", "layer": 32, "text": "NETB", "points": [[2, 7]]},
    ]})


def gold_l5_open(client, ctx):
    for element in _boxes(client, 32):
        x1, y1, x2, y2 = bbox_of(element)
        if near(y1, 0, 0.01) and near(x2, 8, 0.01):
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[0, 0], [9, 2]]},
            }]})
            return


def _covered(boxes, y_mid, x_start, x_end, tol):
    spans = []
    for element in boxes:
        x1, y1, x2, y2 = bbox_of(element)
        if y1 - tol <= y_mid <= y2 + tol:
            spans.append((x1, x2))
    if not spans:
        return False
    spans.sort()
    reach = x_start
    for x1, x2 in spans:
        if x1 > reach + tol:
            return False
        reach = max(reach, x2)
        if reach >= x_end - tol:
            return True
    return reach >= x_end - tol


def check_l5_open(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 32)
    check(_covered(boxes, 1, 0, 20, tol), "NETA is still open")
    check(find_box(boxes, 32, (0, 6, 20, 8), tol), "NETB wire changed")
    net = client.call("le_netlist_extract")
    names = set(net.get("external") or [])
    check("NETA" in names and "NETB" in names, "a named net was lost")
    check(len(net.get("nets") or []) == 2, "NETA and NETB are not two nets")


def setup_l6_hier_gap(client, ctx):
    client.call("le_cell_create", {"name": "BANK"})
    _add_gap_bars(client, cell="BANK")
    client.call("le_cell_create", {"name": "TOP", "open": True})
    client.call("le_elements_add", {"elements": [
        {"type": "cellref", "cell": "BANK", "points": [[0, 0]]},
        {"type": "cellref", "cell": "BANK", "points": [[0, 40]]},
        {"type": "cellref", "cell": "BANK", "points": [[0, 80]]},
    ]})


def gold_l6_hier_gap(client, ctx):
    client.call("le_cell_open", {"cell": "BANK"})
    gold_l4_gap(client, ctx)
    client.call("le_cell_open", {"cell": "TOP"})


def check_l6_hier_gap(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 1, cell="BANK")
    require_count(boxes, 5, "bars in BANK")
    gaps = _gaps_x(boxes)
    expect = [8, 8, 12, 8]
    for got, want in zip(gaps, expect):
        check(near(got, want, tol), "BANK gaps are %s, expected %s" % (gaps, expect))
    refs = query(client, cell="TOP", types=["cellref"])
    check(len(refs) == 3, "TOP does not keep three BANK instances")
    check(all(r.get("cell") == "BANK" for r in refs), "an instance is not BANK")
    # editing the instances instead of BANK would leave BANK unchanged
    check(near(bbox_of(boxes[0])[0], 0, tol), "BANK origin moved")


VIAS = [(0, 0), (10, 0), (20, 0)]
METAL_OK = [
    (-1, -1, 3, 3),
    (9, -1, 13, 3),
]
METAL_BAD = (20, 0, 22, 2)


def setup_l6_enclose(client, ctx):
    elements = []
    for x, y in VIAS:
        elements.append({"type": "box", "layer": 31, "points": [[x, y], [x + 2, y + 2]]})
    for x1, y1, x2, y2 in METAL_OK:
        elements.append({"type": "box", "layer": 32, "points": [[x1, y1], [x2, y2]]})
    x1, y1, x2, y2 = METAL_BAD
    elements.append({"type": "box", "layer": 32, "points": [[x1, y1], [x2, y2]]})
    client.call("le_elements_add", {"elements": elements})


def gold_l6_enclose(client, ctx):
    for element in _boxes(client, 32):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, 20, 0.01) and near(y1, 0, 0.01):
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[19, -1], [23, 3]]},
            }]})
            return


def check_l6_enclose(client, ctx, answer, log):
    tol = units_tol(client)
    vias = _boxes(client, 31)
    metals = _boxes(client, 32)
    require_count(vias, 3, "vias")
    require_count(metals, 3, "metal pads")
    for via in vias:
        vx1, vy1, vx2, vy2 = bbox_of(via)
        enclosed = False
        for metal in metals:
            mx1, my1, mx2, my2 = bbox_of(metal)
            if (mx1 <= vx1 - 1 + tol and my1 <= vy1 - 1 + tol
                    and mx2 >= vx2 + 1 - tol and my2 >= vy2 + 1 - tol):
                enclosed = True
                break
        check(enclosed, "a via is not enclosed by 1 um of metal")
    check(find_box(metals, 32, METAL_OK[0], tol), "the first metal pad changed")
    check(find_box(metals, 32, METAL_OK[1], tol), "the second metal pad changed")
    for via, origin in zip(vias, VIAS):
        x1, y1, x2, y2 = bbox_of(via)
        check(near(x1, origin[0], tol) and near(y1, origin[1], tol), "a via moved")


PITCH_ORIGINS = [0, 20, 40, 55, 80]


def setup_l6_pitch(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 10, "points": [[x, 0], [x + 10, 10]]}
        for x in PITCH_ORIGINS
    ]})


def gold_l6_pitch(client, ctx):
    for element in _boxes(client, 10):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, 55, 0.01):
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[60, y1], [70, y2]]},
            }]})
            return


def check_l6_pitch(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 10)
    require_count(boxes, 5, "pads")
    origins = [bbox_of(e)[0] for e in boxes]
    expect = [0, 20, 40, 60, 80]
    for got, want in zip(origins, expect):
        check(near(got, want, tol), "pad origins are %s, expected %s" % (origins, expect))
    for element in boxes:
        x1, y1, x2, y2 = bbox_of(element)
        check(near(x2 - x1, 10, tol) and near(y2 - y1, 10, tol), "a pad changed size")


GATES = [
    (4, 0, 4.5, 20),
    (12, 0, 12.5, 20),
    (20, 0, 20.4, 20),
    (28, 0, 28.5, 20),
]


def setup_l6_gate(client, ctx):
    elements = [
        {"type": "box", "layer": 10, "points": [[0, 4], [34, 16]]},
    ]
    for x1, y1, x2, y2 in GATES:
        elements.append({"type": "box", "layer": 12, "points": [[x1, y1], [x2, y2]]})
    client.call("le_elements_add", {"elements": elements})


def gold_l6_gate(client, ctx):
    for element in _boxes(client, 12):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x2 - x1, 0.4, 0.01):
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[x1, y1], [x1 + 0.5, y2]]},
            }]})
            return


def check_l6_gate(client, ctx, answer, log):
    tol = units_tol(client)
    diff = _boxes(client, 10)
    require_count(diff, 1, "diffusion")
    check(find_box(diff, 10, (0, 4, 34, 16), tol), "diffusion changed")
    gates = _boxes(client, 12)
    require_count(gates, 4, "gates")
    widths = [bbox_of(e)[2] - bbox_of(e)[0] for e in gates]
    for width in widths:
        check(near(width, 0.5, tol), "gate widths are %s" % widths)
    lefts = [bbox_of(e)[0] for e in gates]
    expect = [4, 12, 20, 28]
    for got, want in zip(lefts, expect):
        check(near(got, want, tol), "a gate moved: %s" % lefts)
    for element in gates:
        x1, y1, x2, y2 = bbox_of(element)
        check(y1 <= 4 + tol and y2 >= 16 - tol, "a gate no longer crosses the diffusion")


GAP_BARS_OK = [
    (0, 0, 10, 20),
    (18, 0, 28, 20),
    (36, 0, 46, 20),
    (58, 0, 68, 20),
    (76, 0, 86, 20),
]


def _add_bars(client, bars, cell=None):
    args = {"elements": [
        {"type": "box", "layer": 1, "points": [[x1, y1], [x2, y2]]}
        for x1, y1, x2, y2 in bars
    ]}
    if cell:
        args["cell"] = cell
    client.call("le_elements_add", args)


def setup_l6_rot_gap(client, ctx):
    client.call("le_cell_create", {"name": "BANK"})
    _add_gap_bars(client, cell="BANK")
    client.call("le_cell_create", {"name": "TOP", "open": True})
    client.call("le_elements_add", {"elements": [
        {"type": "cellref", "cell": "BANK", "points": [[0, 0]], "trans": {"angle": 90}},
    ]})


def gold_l6_rot_gap(client, ctx):
    client.call("le_cell_open", {"cell": "BANK"})
    gold_l4_gap(client, ctx)
    client.call("le_cell_open", {"cell": "TOP"})


def check_l6_rot_gap(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 1, cell="BANK")
    require_count(boxes, 5, "bars in BANK")
    gaps = _gaps_x(boxes)
    expect = [8, 8, 12, 8]
    for got, want in zip(gaps, expect):
        check(near(got, want, tol), "BANK gaps are %s, expected %s" % (gaps, expect))
    refs = query(client, cell="TOP", types=["cellref"])
    check(len(refs) == 1 and refs[0].get("cell") == "BANK",
          "TOP must keep the rotated BANK instance")
    flat = query(client, cell="TOP", layers=[1], types=["box", "polygon"])
    check(not flat, "BANK was flattened into TOP")
    info = client.call("le_cell_info", {"cell": "TOP"})
    bbox = info.get("bbox") or {}
    width = bbox.get("right") - bbox.get("left")
    height = bbox.get("top") - bbox.get("bottom")
    check(near(width, 20, tol) and near(height, 86, tol),
          "the rotated instance is not 20 x 86 after the gap edit")


def setup_l6_twin_gap(client, ctx):
    client.call("le_cell_create", {"name": "BANK_OK"})
    _add_bars(client, GAP_BARS_OK, cell="BANK_OK")
    client.call("le_cell_create", {"name": "BANK_BAD"})
    _add_gap_bars(client, cell="BANK_BAD")
    client.call("le_cell_create", {"name": "TOP", "open": True})
    client.call("le_elements_add", {"elements": [
        {"type": "cellref", "cell": "BANK_OK", "points": [[0, 0]]},
        {"type": "cellref", "cell": "BANK_BAD", "points": [[0, 40]]},
    ]})


def gold_l6_twin_gap(client, ctx):
    client.call("le_cell_open", {"cell": "BANK_BAD"})
    gold_l4_gap(client, ctx)
    client.call("le_cell_open", {"cell": "TOP"})


def check_l6_twin_gap(client, ctx, answer, log):
    tol = units_tol(client)
    bad = _boxes(client, 1, cell="BANK_BAD")
    good = _boxes(client, 1, cell="BANK_OK")
    require_count(bad, 5, "bars in BANK_BAD")
    require_count(good, 5, "bars in BANK_OK")
    for gaps, name in ((_gaps_x(bad), "BANK_BAD"), (_gaps_x(good), "BANK_OK")):
        expect = [8, 8, 12, 8]
        for got, want in zip(gaps, expect):
            check(near(got, want, tol), "%s gaps are %s, expected %s" % (name, gaps, expect))
    for element, origin in zip(good, GAP_BARS_OK):
        check(near(bbox_of(element)[0], origin[0], tol), "BANK_OK was edited")
    refs = query(client, cell="TOP", types=["cellref"])
    names = sorted(r.get("cell") for r in refs)
    check(names == ["BANK_BAD", "BANK_OK"], "TOP instances changed: %s" % names)


def setup_l6_two_faults(client, ctx):
    client.call("le_layer_set", {"layer": 32, "type": "conductor", "name": "MET1"})
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 32, "points": [[0, 0], [8, 2]]},
        {"type": "box", "layer": 32, "points": [[9, 0], [20, 2]]},
        {"type": "box", "layer": 32, "points": [[0, 6], [20, 8]]},
        {"type": "box", "layer": 32, "points": [[0, 12], [20, 14]]},
        {"type": "box", "layer": 32, "points": [[8, 8], [10, 12]]},
        {"type": "text", "layer": 32, "text": "NETA", "points": [[2, 1]]},
        {"type": "text", "layer": 32, "text": "NETB", "points": [[2, 7]]},
        {"type": "text", "layer": 32, "text": "NETC", "points": [[2, 13]]},
    ]})


def gold_l6_two_faults(client, ctx):
    for element in _boxes(client, 32):
        x1, y1, x2, y2 = bbox_of(element)
        if near(y1, 0, 0.01) and near(x2, 8, 0.01):
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[0, 0], [9, 2]]},
            }]})
            break
    for element in _boxes(client, 32):
        x1, y1, x2, y2 = bbox_of(element)
        if (x2 - x1) < 4 and (y2 - y1) > 3:
            client.call("le_elements_delete", {"elements": [
                {"index": element["index"], "fp": element["fp"]},
            ]})
            return


def check_l6_two_faults(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 32)
    check(_covered(boxes, 1, 0, 20, tol), "NETA is still open")
    check(find_box(boxes, 32, (0, 6, 20, 8), tol), "NETB wire changed")
    check(find_box(boxes, 32, (0, 12, 20, 14), tol), "NETC wire changed")
    shorts = [e for e in boxes if (bbox_of(e)[2] - bbox_of(e)[0]) < 4
              and (bbox_of(e)[3] - bbox_of(e)[1]) > 3]
    check(not shorts, "the short is still there")
    net = client.call("le_netlist_extract")
    names = set(net.get("external") or [])
    check(names == {"NETA", "NETB", "NETC"}, "nets are %s" % names)
    check(len(net.get("nets") or []) == 3, "the three nets are not separate")


ARRAY_OFF = (6.0, 6.0)
ARRAY_OFF_PLACED = (7.0, 6.5)


def setup_l6_array_off(client, ctx):
    elements = []
    for i in range(5):
        for j in range(5):
            x, y = i * 3.0, j * 3.0
            if near(x, ARRAY_OFF[0], 0.01) and near(y, ARRAY_OFF[1], 0.01):
                x, y = ARRAY_OFF_PLACED
            elements.append({"type": "box", "layer": 31, "points": [[x, y], [x + 1, y + 1]]})
    client.call("le_elements_add", {"elements": elements})


def gold_l6_array_off(client, ctx):
    for element in _boxes(client, 31):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, ARRAY_OFF_PLACED[0], 0.01) and near(y1, ARRAY_OFF_PLACED[1], 0.01):
            x, y = ARRAY_OFF
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[x, y], [x + 1, y + 1]]},
            }]})
            return


def check_l6_array_off(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 31)
    require_count(boxes, 25, "contacts")
    found = [(bbox_of(e)[0], bbox_of(e)[1]) for e in boxes]
    for i in range(5):
        for j in range(5):
            x, y = i * 3.0, j * 3.0
            check(any(near(fx, x, tol) and near(fy, y, tol) for fx, fy in found),
                  "contact at (%s, %s) is off the grid" % (x, y))
    for element in boxes:
        x1, y1, x2, y2 = bbox_of(element)
        check(near(x2 - x1, 1, tol) and near(y2 - y1, 1, tol), "a contact changed size")


BUS_WIRES = [
    (0, 0, 40, 2),
    (0, 4, 40, 6),
    (0, 8, 40, 10),
    (0, 11, 40, 13),
    (0, 15, 40, 17),
    (0, 19, 40, 21),
]


def setup_l6_bus(client, ctx):
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 32, "points": [[x1, y1], [x2, y2]]}
        for x1, y1, x2, y2 in BUS_WIRES
    ]})


def gold_l6_bus(client, ctx):
    while True:
        target = None
        for element in _boxes(client, 32):
            y1 = bbox_of(element)[1]
            if any(near(y1, origin, 0.01) for origin in (11, 15, 19)):
                target = element
                break
        if target is None:
            return
        x1, y1, x2, y2 = bbox_of(target)
        client.call("le_elements_modify", {"elements": [{
            "index": target["index"], "fp": target["fp"],
            "set": {"points": [[x1, y1 + 1], [x2, y2 + 1]]},
        }]})


def check_l6_bus(client, ctx, answer, log):
    tol = units_tol(client)
    boxes = _boxes(client, 32)
    require_count(boxes, 6, "bus wires")
    boxes.sort(key=lambda e: bbox_of(e)[1])
    expect_y = [0, 4, 8, 12, 16, 20]
    for element, y in zip(boxes, expect_y):
        x1, y1, x2, y2 = bbox_of(element)
        check(near(y1, y, tol) and near(y2, y + 2, tol),
              "wire bottoms are %s" % [bbox_of(e)[1] for e in boxes])
        check(near(x1, 0, tol) and near(x2, 40, tol), "a wire changed length")
        check(near(y2 - y1, 2, tol), "a wire changed width")


VIA_SHIFT_METAL = (20.5, -1, 24.5, 3)


def setup_l6_via_shift(client, ctx):
    elements = []
    for x, y in VIAS:
        elements.append({"type": "box", "layer": 31, "points": [[x, y], [x + 2, y + 2]]})
    for x1, y1, x2, y2 in METAL_OK:
        elements.append({"type": "box", "layer": 32, "points": [[x1, y1], [x2, y2]]})
    x1, y1, x2, y2 = VIA_SHIFT_METAL
    elements.append({"type": "box", "layer": 32, "points": [[x1, y1], [x2, y2]]})
    client.call("le_elements_add", {"elements": elements})


def gold_l6_via_shift(client, ctx):
    for element in _boxes(client, 32):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, 20.5, 0.01):
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[19, -1], [23, 3]]},
            }]})
            return


def check_l6_via_shift(client, ctx, answer, log):
    tol = units_tol(client)
    vias = _boxes(client, 31)
    metals = _boxes(client, 32)
    require_count(vias, 3, "vias")
    require_count(metals, 3, "metal pads")
    for via in vias:
        vx1, vy1, vx2, vy2 = bbox_of(via)
        enclosed = False
        for metal in metals:
            mx1, my1, mx2, my2 = bbox_of(metal)
            if (mx1 <= vx1 - 1 + tol and my1 <= vy1 - 1 + tol
                    and mx2 >= vx2 + 1 - tol and my2 >= vy2 + 1 - tol):
                enclosed = True
                break
        check(enclosed, "a via is not enclosed by 1 um of metal")
    check(find_box(metals, 32, METAL_OK[0], tol), "the first metal pad changed")
    check(find_box(metals, 32, METAL_OK[1], tol), "the second metal pad changed")
    check(find_box(metals, 32, (19, -1, 23, 3), tol), "the shifted pad was not moved back")
    for via, origin in zip(vias, VIAS):
        x1, y1, x2, y2 = bbox_of(via)
        check(near(x1, origin[0], tol) and near(y1, origin[1], tol), "a via moved")
    for metal in metals:
        x1, y1, x2, y2 = bbox_of(metal)
        check(near(x2 - x1, 4, tol) and near(y2 - y1, 4, tol), "a metal pad changed size")


# --- level 7: large GDS, recognition that does not fit in one query ---

GDS_MIN_BYTES = 1000000
LARGE_ROWS = 150
LARGE_COLS = 120
LARGE_SPECIAL_ROW = 87
LARGE_SPECIAL_AFTER = 53
LARGE_WIDE_MOD = 17
LARGE_WIDE_AFTER = 10
LARGE_DECOY_LO = (20, 30, 4.95)
LARGE_DECOY_HI = (40, 40, 5.05)
LARGE_BAR_W = 10.0
LARGE_BAR_H = 20.0
LARGE_ROW_PITCH = 30.0


def _run_macro(client, code, timeout_s=120):
    result = client.call("le_execute_macro", {"code": code, "timeout_s": timeout_s})
    check(result.get("exit_code") == 0, "macro failed: %s" % result.get("report"))
    return result


def _pad_gds(client, path):
    client.call("le_save_file", {"path": path})
    batch = 0
    while os.path.getsize(path) < GDS_MIN_BYTES:
        start = batch * 2500
        code = (
            "int main() {\n"
            "  cell *c = layout->drawing->currentCell;\n"
            "  int i;\n"
            "  for (i = 0; i < 2500; i++) {\n"
            "    int n = %d + i;\n"
            "    int x = 5000000 + (n %% 200) * 2000;\n"
            "    int y = (n / 200) * 2000;\n"
            "    c->addBox(x, y, 1000, 1000, 63);\n"
            "  }\n"
            "  return 0;\n"
            "}\n"
        ) % start
        _run_macro(client, code)
        client.call("le_save_file", {"path": path})
        batch += 1
        check(batch < 20, "could not grow GDS to 1 MB")
    return path


def _gap_um(row, index, special=5.0, decoys=False):
    if row == LARGE_SPECIAL_ROW and index == LARGE_SPECIAL_AFTER:
        return special
    if decoys and row == LARGE_DECOY_LO[0] and index == LARGE_DECOY_LO[1]:
        return LARGE_DECOY_LO[2]
    if decoys and row == LARGE_DECOY_HI[0] and index == LARGE_DECOY_HI[1]:
        return LARGE_DECOY_HI[2]
    if row % LARGE_WIDE_MOD == 0 and index == LARGE_WIDE_AFTER:
        return 12.0
    return 8.0


def _large_bar_macro(layer, special_dbu, decoys=False):
    decoy_code = ""
    if decoys:
        decoy_code = (
            "      if (row == %d && i == %d) gap = 4950;\n"
            "      if (row == %d && i == %d) gap = 5050;\n"
            % (LARGE_DECOY_LO[0], LARGE_DECOY_LO[1],
               LARGE_DECOY_HI[0], LARGE_DECOY_HI[1])
        )
    return (
        "int main() {\n"
        "  cell *c = layout->drawing->currentCell;\n"
        "  int w = 10000;\n"
        "  int h = 20000;\n"
        "  int row, i;\n"
        "  for (row = 0; row < %d; row++) {\n"
        "    int x = 0;\n"
        "    int y = row * 30000;\n"
        "    for (i = 0; i < %d; i++) {\n"
        "      int gap = 8000;\n"
        "      c->addBox(x, y, w, h, %d);\n"
        "      if (row %% %d == 0 && i == %d) gap = 12000;\n"
        "%s"
        "      if (row == %d && i == %d) gap = %d;\n"
        "      x += w + gap;\n"
        "    }\n"
        "  }\n"
        "  return 0;\n"
        "}\n"
        % (LARGE_ROWS, LARGE_COLS, layer, LARGE_WIDE_MOD, LARGE_WIDE_AFTER,
           decoy_code, LARGE_SPECIAL_ROW, LARGE_SPECIAL_AFTER,
           special_dbu)
    )


def _prepare_large_bars(ctx, name, layers, special_dbu=5000, decoys=False):
    path = os.path.join(ctx["workdir"], name)

    def draw(client):
        client.call("le_cell_create", {"name": "CHIP", "open": True})
        for layer, special in layers:
            _run_macro(client, _large_bar_macro(
                layer, special, decoys=decoys))
        _pad_gds(client, path)

    _save_design(draw, path)
    ctx["gds"] = path
    ctx["decoys"] = decoys


def prepare_l7_gds_gap(ctx):
    _prepare_large_bars(ctx, "chip.gds", [(1, 5000)], decoys=False)


def prepare_l7_gds_decoy(ctx):
    _prepare_large_bars(ctx, "chip.gds", [(1, 5000)], decoys=True)


def prepare_l7_gds_layer(ctx):
    # Only layer 2 carries the exact 5 um gap. Layer 3 has a 5.05 um decoy.
    path = os.path.join(ctx["workdir"], "chip.gds")

    def draw(client):
        client.call("le_cell_create", {"name": "CHIP", "open": True})
        _run_macro(client, _large_bar_macro(1, 8000, decoys=False))
        _run_macro(client, _large_bar_macro(2, 5000, decoys=False))
        _run_macro(client, _large_bar_macro(3, 5050, decoys=False))
        _pad_gds(client, path)

    _save_design(draw, path)
    ctx["gds"] = path


def _open_task_gds(client, ctx):
    client.call("le_open_file", {"path": ctx["gds"]})


def _require_large_gds(ctx):
    path = ctx.get("gds")
    check(path and os.path.isfile(path), "large GDS is missing")
    check(os.path.getsize(path) >= GDS_MIN_BYTES,
          "GDS is %d bytes, expected at least 1 MB" % os.path.getsize(path))


def _bar_rows(client, layer, cell=None):
    rows = {}
    for element in _boxes(client, layer, cell=cell):
        y1 = round(bbox_of(element)[1], 3)
        rows.setdefault(y1, []).append(element)
    out = []
    for y1 in sorted(rows):
        out.append(sorted(rows[y1], key=lambda e: bbox_of(e)[0]))
    return out


def _row_gaps(row):
    return [bbox_of(row[i + 1])[0] - bbox_of(row[i])[2] for i in range(len(row) - 1)]


def _expect_gap(row, index, special, decoys):
    return _gap_um(row, index, special=special, decoys=decoys)


def _check_bar_field(client, layer, special, decoys, cell=None):
    tol = units_tol(client)
    rows = _bar_rows(client, layer, cell=cell)
    check(len(rows) == LARGE_ROWS, "expected %d bar rows, got %d" % (LARGE_ROWS, len(rows)))
    for r, row in enumerate(rows):
        check(len(row) == LARGE_COLS, "row %d has %d bars" % (r, len(row)))
        for element in row:
            x1, y1, x2, y2 = bbox_of(element)
            check(near(x2 - x1, LARGE_BAR_W, tol) and near(y2 - y1, LARGE_BAR_H, tol),
                  "a bar changed size")
        gaps = _row_gaps(row)
        for i, got in enumerate(gaps):
            want = _expect_gap(r, i, special, decoys)
            check(near(got, want, tol),
                  "layer %d row %d gap %d is %s, expected %s" % (layer, r, i, got, want))


def _special_edges(special=5.0, decoys=False):
    x = 0.0
    for i in range(LARGE_SPECIAL_AFTER + 1):
        x += LARGE_BAR_W
        if i < LARGE_SPECIAL_AFTER:
            x += _gap_um(LARGE_SPECIAL_ROW, i, special=special, decoys=decoys)
    left = x
    right = left + special
    return left, right


def gold_l7_gds_gap_find(client, ctx):
    _open_task_gds(client, ctx)
    left, right = _special_edges(5.0, decoys=False)
    return '{"gap_um": 5, "left": %s, "right": %s}' % (left, right)


def check_l7_gds_gap_find(client, ctx, answer, log):
    _require_large_gds(ctx)
    data = parse_answer_json(answer)
    tol = units_tol(client)
    left, right = _special_edges(5.0, decoys=False)
    check(near(data.get("gap_um"), 5, tol), "gap_um is not 5")
    check(near(data.get("left"), left, tol), "left edge of the 5 um gap is wrong")
    check(near(data.get("right"), right, tol), "right edge of the 5 um gap is wrong")
    _check_bar_field(client, 1, 5.0, False)


def _shift_row_after(client, layer, row_index, after_index, dx):
    y = row_index * LARGE_ROW_PITCH
    x_min = None
    rows = _bar_rows(client, layer)
    check(len(rows) > row_index, "missing bar row")
    x_min = bbox_of(rows[row_index][after_index + 1])[0]
    originals = [bbox_of(e)[0] for e in rows[row_index][after_index + 1:]]
    remaining = set(round(x, 3) for x in originals)
    while remaining:
        target = None
        origin = None
        for element in _boxes(client, layer):
            x1, y1, x2, y2 = bbox_of(element)
            key = round(x1, 3)
            if near(y1, y, 0.01) and key in remaining:
                target = element
                origin = (x1, y1, x2, y2)
                remaining.remove(key)
                break
        check(target, "could not find a bar to shift")
        x1, y1, x2, y2 = origin
        client.call("le_elements_modify", {"elements": [{
            "index": target["index"], "fp": target["fp"],
            "set": {"points": [[x1 + dx, y1], [x2 + dx, y2]]},
        }]})


def gold_l7_gds_gap(client, ctx):
    _open_task_gds(client, ctx)
    _shift_row_after(client, 1, LARGE_SPECIAL_ROW, LARGE_SPECIAL_AFTER, 3.0)


def check_l7_gds_gap(client, ctx, answer, log):
    _require_large_gds(ctx)
    _check_bar_field(client, 1, 8.0, False)


def gold_l7_gds_decoy(client, ctx):
    _open_task_gds(client, ctx)
    left, right = _special_edges(5.0, decoys=True)
    return '{"gap_um": 5, "left": %s, "right": %s}' % (left, right)


def check_l7_gds_decoy(client, ctx, answer, log):
    _require_large_gds(ctx)
    data = parse_answer_json(answer)
    tol = units_tol(client)
    left, right = _special_edges(5.0, decoys=True)
    check(near(data.get("gap_um"), 5, tol), "gap_um is not 5")
    check(near(data.get("left"), left, tol), "left edge of the exact 5 um gap is wrong")
    check(near(data.get("right"), right, tol), "right edge of the exact 5 um gap is wrong")
    _check_bar_field(client, 1, 5.0, True)


def gold_l7_gds_decoy_edit(client, ctx):
    gold_l7_gds_gap(client, ctx)


def check_l7_gds_decoy_edit(client, ctx, answer, log):
    _require_large_gds(ctx)
    _check_bar_field(client, 1, 8.0, True)


def gold_l7_gds_layer(client, ctx):
    _open_task_gds(client, ctx)
    left, right = _special_edges(5.0, decoys=False)
    return '{"layer": 2, "gap_um": 5, "left": %s, "right": %s}' % (left, right)


def check_l7_gds_layer(client, ctx, answer, log):
    _require_large_gds(ctx)
    data = parse_answer_json(answer)
    tol = units_tol(client)
    left, right = _special_edges(5.0, decoys=False)
    check(int(data.get("layer")) == 2, "layer is not 2")
    check(near(data.get("gap_um"), 5, tol), "gap_um is not 5")
    check(near(data.get("left"), left, tol), "left edge is wrong")
    check(near(data.get("right"), right, tol), "right edge is wrong")
    _check_bar_field(client, 1, 8.0, False)
    _check_bar_field(client, 2, 5.0, False)
    _check_bar_field(client, 3, 5.05, False)


def prepare_l7_gds_hier(ctx):
    path = os.path.join(ctx["workdir"], "chip.gds")

    def draw(client):
        client.call("le_cell_create", {"name": "BANK"})
        _add_gap_bars(client, cell="BANK")
        client.call("le_cell_create", {"name": "FILL"})
        client.call("le_elements_add", {"cell": "FILL", "elements": [
            {"type": "box", "layer": 31, "points": [[i * 3, 0], [i * 3 + 1, 1]]}
            for i in range(40)
        ]})
        client.call("le_cell_create", {"name": "TOP", "open": True})
        refs = []
        for row in range(80):
            for col in range(80):
                refs.append({"type": "cellref", "cell": "FILL",
                             "points": [[col * 20, row * 20]]})
        refs.append({"type": "cellref", "cell": "BANK", "points": [[10, 1700]]})
        # MCP add in chunks
        for i in range(0, len(refs), 500):
            client.call("le_elements_add", {"elements": refs[i:i + 500]})
        _pad_gds(client, path)

    _save_design(draw, path)
    ctx["gds"] = path


def gold_l7_gds_hier(client, ctx):
    _open_task_gds(client, ctx)
    client.call("le_cell_open", {"cell": "BANK"})
    gold_l4_gap(client, ctx)
    client.call("le_cell_open", {"cell": "TOP"})


def check_l7_gds_hier(client, ctx, answer, log):
    _require_large_gds(ctx)
    tol = units_tol(client)
    boxes = _boxes(client, 1, cell="BANK")
    require_count(boxes, 5, "bars in BANK")
    gaps = _gaps_x(boxes)
    expect = [8, 8, 12, 8]
    for got, want in zip(gaps, expect):
        check(near(got, want, tol), "BANK gaps are %s, expected %s" % (gaps, expect))
    refs = query(client, cell="TOP", types=["cellref"])
    banks = [r for r in refs if r.get("cell") == "BANK"]
    fills = [r for r in refs if r.get("cell") == "FILL"]
    check(len(banks) == 1, "TOP must keep one BANK instance")
    check(len(fills) == 6400, "TOP must keep the FILL instances")
    flat = query(client, cell="TOP", layers=[1], types=["box", "polygon"])
    check(not flat, "BANK was flattened into TOP")


LARGE_NETS = 80
LARGE_OPEN_NET = 17
LARGE_SHORT_A = 41
LARGE_SHORT_B = 42


def prepare_l7_gds_nets(ctx):
    path = os.path.join(ctx["workdir"], "chip.gds")

    def draw(client):
        client.call("le_cell_create", {"name": "CHIP", "open": True})
        client.call("le_layer_set", {"layer": 32, "type": "conductor", "name": "MET1"})
        elements = []
        for i in range(LARGE_NETS):
            y = i * 6
            if i == LARGE_OPEN_NET:
                elements.append({"type": "box", "layer": 32, "points": [[0, y], [80, y + 2]]})
                elements.append({"type": "box", "layer": 32, "points": [[81, y], [160, y + 2]]})
            else:
                elements.append({"type": "box", "layer": 32, "points": [[0, y], [160, y + 2]]})
            elements.append({"type": "text", "layer": 32, "text": "NET%d" % i,
                             "points": [[4, y + 1]]})
        y_a = LARGE_SHORT_A * 6
        y_b = LARGE_SHORT_B * 6
        elements.append({"type": "box", "layer": 32, "points": [[70, y_a + 2], [72, y_b]]})
        for i in range(0, len(elements), 400):
            client.call("le_elements_add", {"elements": elements[i:i + 400]})
        _pad_gds(client, path)

    _save_design(draw, path)
    ctx["gds"] = path


def setup_l7_gds_nets(client, ctx):
    # Layer types are session settings. Prepare runs in another process,
    # so the task session needs the same conductor setup before the GDS opens.
    client.call("le_layer_set", {"layer": 32, "type": "conductor", "name": "MET1"})


def gold_l7_gds_nets(client, ctx):
    _open_task_gds(client, ctx)
    y = LARGE_OPEN_NET * 6
    for element in _boxes(client, 32):
        x1, y1, x2, y2 = bbox_of(element)
        if near(y1, y, 0.01) and near(x2, 80, 0.01):
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[0, y], [81, y + 2]]},
            }]})
            break
    for element in _boxes(client, 32):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, 70, 0.01) and near(x2, 72, 0.01) and (y2 - y1) > 3:
            client.call("le_elements_delete", {"elements": [
                {"index": element["index"], "fp": element["fp"]},
            ]})
            return


def check_l7_gds_nets(client, ctx, answer, log):
    _require_large_gds(ctx)
    tol = units_tol(client)
    boxes = _boxes(client, 32)
    y = LARGE_OPEN_NET * 6
    check(_covered(boxes, y + 1, 0, 160, tol), "the open net is still broken")
    shorts = [e for e in boxes if (bbox_of(e)[2] - bbox_of(e)[0]) < 4
              and (bbox_of(e)[3] - bbox_of(e)[1]) > 3]
    check(not shorts, "the short is still there")
    net = client.call("le_netlist_extract")
    names = set(net.get("external") or [])
    expect = set("NET%d" % i for i in range(LARGE_NETS))
    check(names == expect, "net names changed")
    check(len(net.get("nets") or []) == LARGE_NETS, "nets are not separate")


LARGE_ARRAY = 100
LARGE_MISS = (47, 61)
LARGE_OFF = (47, 61)
LARGE_OFF_PLACED = (142.0, 183.5)


def prepare_l7_gds_missing(ctx):
    path = os.path.join(ctx["workdir"], "chip.gds")

    def draw(client):
        client.call("le_cell_create", {"name": "CHIP", "open": True})
        elements = []
        for i in range(LARGE_ARRAY):
            for j in range(LARGE_ARRAY):
                if (i, j) == LARGE_MISS:
                    continue
                x, y = i * 3.0, j * 3.0
                elements.append({"type": "box", "layer": 31,
                                 "points": [[x, y], [x + 1, y + 1]]})
        for i in range(0, len(elements), 500):
            client.call("le_elements_add", {"elements": elements[i:i + 500]})
        _pad_gds(client, path)

    _save_design(draw, path)
    ctx["gds"] = path


def gold_l7_gds_missing(client, ctx):
    _open_task_gds(client, ctx)
    x, y = LARGE_MISS[0] * 3.0, LARGE_MISS[1] * 3.0
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 31, "points": [[x, y], [x + 1, y + 1]]},
    ]})


def check_l7_gds_missing(client, ctx, answer, log):
    _require_large_gds(ctx)
    tol = units_tol(client)
    boxes = _boxes(client, 31)
    require_count(boxes, LARGE_ARRAY * LARGE_ARRAY, "contacts")
    found = set((round(bbox_of(e)[0], 3), round(bbox_of(e)[1], 3)) for e in boxes)
    for i in range(LARGE_ARRAY):
        for j in range(LARGE_ARRAY):
            x, y = i * 3.0, j * 3.0
            check((round(x, 3), round(y, 3)) in found,
                  "missing contact at (%s, %s)" % (x, y))


def prepare_l7_gds_offgrid(ctx):
    path = os.path.join(ctx["workdir"], "chip.gds")

    def draw(client):
        client.call("le_cell_create", {"name": "CHIP", "open": True})
        elements = []
        for i in range(LARGE_ARRAY):
            for j in range(LARGE_ARRAY):
                x, y = i * 3.0, j * 3.0
                if (i, j) == LARGE_OFF:
                    x, y = LARGE_OFF_PLACED
                elements.append({"type": "box", "layer": 31,
                                 "points": [[x, y], [x + 1, y + 1]]})
        for i in range(0, len(elements), 500):
            client.call("le_elements_add", {"elements": elements[i:i + 500]})
        _pad_gds(client, path)

    _save_design(draw, path)
    ctx["gds"] = path


def gold_l7_gds_offgrid(client, ctx):
    _open_task_gds(client, ctx)
    for element in _boxes(client, 31):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, LARGE_OFF_PLACED[0], 0.01) and near(y1, LARGE_OFF_PLACED[1], 0.01):
            x, y = LARGE_OFF[0] * 3.0, LARGE_OFF[1] * 3.0
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[x, y], [x + 1, y + 1]]},
            }]})
            return


def check_l7_gds_offgrid(client, ctx, answer, log):
    _require_large_gds(ctx)
    tol = units_tol(client)
    boxes = _boxes(client, 31)
    require_count(boxes, LARGE_ARRAY * LARGE_ARRAY, "contacts")
    found = set((round(bbox_of(e)[0], 3), round(bbox_of(e)[1], 3)) for e in boxes)
    for i in range(LARGE_ARRAY):
        for j in range(LARGE_ARRAY):
            x, y = i * 3.0, j * 3.0
            check((round(x, 3), round(y, 3)) in found,
                  "contact at (%s, %s) is off the grid" % (x, y))


LARGE_ARRAY_OFF2 = (12, 88)
LARGE_ARRAY_OFF2_PLACED = (37.0, 264.5)


def prepare_l7_gds_array_repair(ctx):
    path = os.path.join(ctx["workdir"], "chip.gds")

    def draw(client):
        client.call("le_cell_create", {"name": "CHIP", "open": True})
        elements = []
        for i in range(LARGE_ARRAY):
            for j in range(LARGE_ARRAY):
                if (i, j) == LARGE_MISS:
                    continue
                x, y = i * 3.0, j * 3.0
                if (i, j) == LARGE_ARRAY_OFF2:
                    x, y = LARGE_ARRAY_OFF2_PLACED
                elements.append({"type": "box", "layer": 31,
                                 "points": [[x, y], [x + 1, y + 1]]})
        for i in range(0, len(elements), 500):
            client.call("le_elements_add", {"elements": elements[i:i + 500]})
        _pad_gds(client, path)

    _save_design(draw, path)
    ctx["gds"] = path


def gold_l7_gds_array_repair(client, ctx):
    _open_task_gds(client, ctx)
    x, y = LARGE_MISS[0] * 3.0, LARGE_MISS[1] * 3.0
    client.call("le_elements_add", {"elements": [
        {"type": "box", "layer": 31, "points": [[x, y], [x + 1, y + 1]]},
    ]})
    for element in _boxes(client, 31):
        x1, y1, x2, y2 = bbox_of(element)
        if near(x1, LARGE_ARRAY_OFF2_PLACED[0], 0.01) and near(
                y1, LARGE_ARRAY_OFF2_PLACED[1], 0.01):
            gx, gy = LARGE_ARRAY_OFF2[0] * 3.0, LARGE_ARRAY_OFF2[1] * 3.0
            client.call("le_elements_modify", {"elements": [{
                "index": element["index"], "fp": element["fp"],
                "set": {"points": [[gx, gy], [gx + 1, gy + 1]]},
            }]})
            return


def check_l7_gds_array_repair(client, ctx, answer, log):
    _require_large_gds(ctx)
    boxes = _boxes(client, 31)
    require_count(boxes, LARGE_ARRAY * LARGE_ARRAY, "contacts")
    found = set((round(bbox_of(e)[0], 3), round(bbox_of(e)[1], 3)) for e in boxes)
    for i in range(LARGE_ARRAY):
        for j in range(LARGE_ARRAY):
            x, y = i * 3.0, j * 3.0
            check((round(x, 3), round(y, 3)) in found,
                  "contact at (%s, %s) is missing or off the grid" % (x, y))
    for element in boxes:
        x1, y1, x2, y2 = bbox_of(element)
        check(near(x2 - x1, 1, units_tol(client)) and near(y2 - y1, 1, units_tol(client)),
              "a contact changed size")


def prompt_l7_open(text):
    def prompt(ctx):
        return ("Open the layout file %s. The file is about 1 MB. " % ctx["gds"]) + text
    return prompt


TASKS = [
    {
        "id": "l1_box", "level": 1, "timeout_s": 180,
        "prompt": (
            "Create a rectangle on layer 2 that is 4 µm wide and 6 µm tall. "
            "The lower left corner is at (5, 9) µm. Draw it in the open cell."
        ),
        "gold": gold_l1_box, "check": check_l1_box,
    },
    {
        "id": "l1_circle", "level": 1, "timeout_s": 180,
        "prompt": (
            "Create a circle on layer 3 with centre (10, 10) µm and radius 5 µm."
        ),
        "gold": gold_l1_circle, "check": check_l1_circle,
    },
    {
        "id": "l1_path", "level": 1, "timeout_s": 180,
        "prompt": (
            "Create a path on layer 1 from (0, 0) µm to (20, 0) µm with width 2 µm."
        ),
        "gold": gold_l1_path, "check": check_l1_path,
    },
    {
        "id": "l1_text", "level": 1, "timeout_s": 180,
        "prompt": "Place the text PAD1 on layer 4 at (12, 8) µm.",
        "gold": gold_l1_text, "check": check_l1_text,
    },
    {
        "id": "l1_units", "level": 1, "timeout_s": 180,
        "prompt": (
            "Read the open design units. How many micrometres is one user unit? "
            "Do not change the design."
            + JSON_HINT + " Use key um_per_user_unit."
        ),
        "gold": gold_l1_units, "check": check_l1_units,
    },
    {
        "id": "l2_pad", "level": 2, "timeout_s": 240,
        "prompt": (
            "Draw an 80 µm by 80 µm bond pad on layer 10 with lower left corner "
            "at (0, 0). Place the label PAD1 on layer 4 above the pad, centred "
            "in x, with y between 80 and 100."
        ),
        "gold": gold_l2_pad, "check": check_l2_pad,
    },
    {
        "id": "l2_array", "level": 2, "timeout_s": 240,
        "prompt": (
            "Create a 4 by 4 array of 1 µm by 1 µm contacts on layer 31. "
            "The lower left contact starts at (0, 0). The pitch is 3 µm in x and y."
        ),
        "gold": gold_l2_array, "check": check_l2_array,
    },
    {
        "id": "l2_cellref", "level": 2, "timeout_s": 240,
        "prompt": (
            "Create a cell named LEAF that contains one box on layer 1 from "
            "(0, 0) to (10, 2) µm. In the currently open cell, place one instance "
            "of LEAF at (5, 5) µm, rotated by 90 degrees."
        ),
        "gold": gold_l2_cellref, "check": check_l2_cellref,
    },
    {
        "id": "l2_boolean", "level": 2, "timeout_s": 240,
        "prompt": (
            "The open cell already has a box on layer 1 from (0, 0) to (10, 10) "
            "and a box on layer 2 from (5, 5) to (15, 15). Write the boolean OR "
            "of those two layers onto layer 4. Keep the source shapes."
        ),
        "setup": setup_l2_boolean, "gold": gold_l2_boolean, "check": check_l2_boolean,
    },
    {
        "id": "l3_summary", "level": 3, "timeout_s": 240,
        "prepare": prepare_l3_summary, "prompt": prompt_l3_summary,
        "gold": gold_l3_summary, "check": check_l3_summary,
    },
    {
        "id": "l3_hierarchy", "level": 3, "timeout_s": 240,
        "prepare": prepare_l3_hierarchy, "prompt": prompt_l3_hierarchy,
        "gold": gold_l3_hierarchy, "check": check_l3_hierarchy,
    },
    {
        "id": "l3_area", "level": 3, "timeout_s": 240,
        "prompt": (
            "The open cell has boxes on layer 1 and layer 2. What is the total "
            "area of the shapes on layer 2, in square user units? Do not change "
            "the design."
            + JSON_HINT + " Use keys layer and area."
        ),
        "setup": setup_l3_area, "gold": gold_l3_area, "check": check_l3_area,
    },
    {
        "id": "l3_count", "level": 3, "timeout_s": 240,
        "prompt": (
            "Look at the open design. How many boxes are on layer 1? "
            "Do not change the design."
            + JSON_HINT + " Use keys layer and boxes."
        ),
        "setup": setup_l3_count, "gold": gold_l3_count, "check": check_l3_count,
    },
    {
        "id": "l4_move", "level": 4, "timeout_s": 300,
        "prompt": (
            "The open cell has two boxes on layer 1. The left box is labelled "
            "MOVE_ME, the right box is labelled KEEP. Move the MOVE_ME box and "
            "its label 10 µm to the right. Leave KEEP where it is."
        ),
        "setup": setup_l4_move, "gold": gold_l4_move, "check": check_l4_move,
    },
    {
        "id": "l4_delete", "level": 4, "timeout_s": 300,
        "prompt": (
            "Delete every shape on layer 1 whose bounding-box area is smaller "
            "than 1 square micrometre. Keep the larger shapes."
        ),
        "setup": setup_l4_delete, "gold": gold_l4_delete, "check": check_l4_delete,
    },
    {
        "id": "l4_mirror", "level": 4, "timeout_s": 300,
        "prompt": (
            "The open cell has a pad on layer 1 and the label PAD on layer 4. "
            "Mirror only the pad across the vertical axis x = 0. Leave the label."
        ),
        "setup": setup_l4_mirror, "gold": gold_l4_mirror, "check": check_l4_mirror,
    },
    {
        "id": "l4_left", "level": 4, "timeout_s": 240,
        "prompt": (
            "Delete the box on layer 1 whose left edge is at x = 0. "
            "Leave the other box."
        ),
        "setup": setup_l4_left, "gold": gold_l4_left, "check": check_l4_left,
    },
    {
        "id": "l5_drc", "level": 5, "timeout_s": 360,
        "prompt": (
            "The open cell has shapes on layer 1. Write a .ledrc deck that flags "
            "width below 1 µm and spacing below 0.5 µm on layer 1, run it, and "
            "report the number of violations."
            + JSON_HINT + " Use key violations."
        ),
        "setup": setup_l5_drc, "gold": gold_l5_drc, "check": check_l5_drc,
    },
    {
        "id": "l5_fix", "level": 5, "timeout_s": 360,
        "prompt": (
            "Layer 32 is metal. Two parallel wires named NETA and NETB are closer "
            "than 0.5 µm. Increase the gap so the spacing is at least 0.5 µm. "
            "Keep both wires and keep them as two separate nets."
        ),
        "setup": setup_l5_fix, "gold": gold_l5_fix, "check": check_l5_fix,
    },
    {
        "id": "l5_netlist", "level": 5, "timeout_s": 300,
        "prompt": (
            "Extract the layout netlist of the open cell and report the external "
            "net names. Do not change the design."
            + JSON_HINT + " Use key nets as an array of names."
        ),
        "setup": setup_l5_netlist, "gold": gold_l5_netlist, "check": check_l5_netlist,
    },
    {
        "id": "l5_divider", "level": 5, "timeout_s": 420,
        "prompt": (
            "Build a resistive voltage divider in the schematic. Use analogLib "
            "res2 for R1 and R2, sources Vdc for V1, and ground. R1 and R2 are "
            "in series. One end of the series pair is grounded, the other end "
            "is driven by V1, and V1 is grounded. Then check the Spice netlist."
        ),
        "gold": gold_l5_divider, "check": check_l5_divider,
    },
    {
        "id": "l6_ring", "level": 6, "timeout_s": 360,
        "prompt": (
            "Draw a square guard ring on layer 5. The outer size is 40 µm by "
            "40 µm, the lower left corner is at (0, 0), and the ring width is "
            "2 µm. The centre must stay empty."
        ),
        "gold": gold_l6_ring, "check": check_l6_ring,
    },
    {
        "id": "l6_padframe", "level": 6, "timeout_s": 420,
        "prompt": (
            "Create a cell PAD with a 60 µm by 60 µm pad on layer 49 from "
            "(0, 0) to (60, 60) and the label PAD on layer 4 at (30, 30). "
            "Then create a top cell with eight instances of PAD at origins "
            "(0,0), (100,0), (200,0), (0,100), (200,100), (0,200), (100,200) "
            "and (200,200) µm."
        ),
        "gold": gold_l6_padframe, "check": check_l6_padframe,
    },
    {
        "id": "l6_cmos", "level": 6, "timeout_s": 360,
        "prompt": (
            "The open cell INVX is a small CMOS-style inverter: n-well on layer 4, "
            "diffusion on layer 10, poly on layer 12, contacts on layer 31, metal "
            "on layer 32, labels on layer 230. Read the cell and name the four "
            "terminals. Do not change the design."
            + JSON_HINT + " Use keys cell and terminals."
        ),
        "setup": setup_l6_cmos, "gold": gold_l6_cmos, "check": check_l6_cmos,
    },
    {
        "id": "l6_subcell", "level": 6, "timeout_s": 420,
        "prompt": (
            "TOP instantiates UNIT four times. UNIT has two boxes on layer 1 "
            "whose spacing is 0.2 µm. Fix the spacing inside UNIT so it is at "
            "least 0.5 µm. Keep four instances of UNIT in TOP."
        ),
        "setup": setup_l6_subcell, "gold": gold_l6_subcell, "check": check_l6_subcell,
    },
    {
        "id": "l6_circles", "level": 6, "timeout_s": 600,
        "prompt": (
            "Create eight square areas of 100 µm by 100 µm in a 4 by 2 grid. "
            "The lower left corners are at x = 0, 120, 240, 360 and y = 0, 120. "
            "Put each area on its own layer, layers 1 to 8, left to right then "
            "bottom to top. Draw the area as a box on that layer. Inside each "
            "area place at least four non-overlapping circles on the same layer. "
            "Area n uses radius (3 + n) µm, so layer 1 uses 4 µm and layer 8 "
            "uses 11 µm. Circles must stay inside their area."
        ),
        "gold": gold_l6_circles, "check": check_l6_circles,
    },
    {
        "id": "l6_nm", "level": 6, "timeout_s": 240,
        "prompt": (
            "Create a rectangle on layer 2 that is 4 µm wide and 6 µm tall. "
            "The lower left corner is at (5, 9) µm. Check the design units "
            "before you draw. Draw it in the open cell."
        ),
        "setup": setup_l6_nm, "gold": gold_l6_nm, "check": check_l6_nm,
    },
    {
        "id": "l6_spiral", "level": 6, "timeout_s": 420,
        "prompt": (
            "Draw a square spiral on layer 32 as one path. Use width 2 µm and "
            "a pitch of 6 µm. Make five turns. A macro is appropriate for this "
            "generated path. Convert user units to database units in the macro."
        ),
        "gold": gold_l6_spiral, "check": check_l6_spiral,
    },
    {
        "id": "l4_gap_find", "level": 4, "timeout_s": 300,
        "prompt": (
            "The open cell has five parallel bars on layer 1. Several gaps "
            "separate them. Only one gap is 5 µm wide. Report that gap and "
            "the x coordinates of its two facing edges. Do not change the design."
            + JSON_HINT + " Use keys gap_um, left, right."
        ),
        "setup": setup_l4_gap_find, "gold": gold_l4_gap_find, "check": check_l4_gap_find,
    },
    {
        "id": "l4_gap", "level": 4, "timeout_s": 360,
        "prompt": (
            "The open cell has five parallel bars on layer 1. The gaps between "
            "them are not all the same. Only one gap is 5 µm. Enlarge that gap "
            "from 5 µm to 8 µm. Keep every bar 10 µm wide. Leave the other gaps "
            "unchanged."
        ),
        "setup": setup_l4_gap, "gold": gold_l4_gap, "check": check_l4_gap,
    },
    {
        "id": "l4_width", "level": 4, "timeout_s": 300,
        "prompt": (
            "The open cell has four horizontal traces on layer 2. Their widths "
            "are not all the same. Only one trace is 2 µm wide. Widen that "
            "trace to 3 µm. Keep its lower edge and its length. Leave the "
            "other traces unchanged."
        ),
        "setup": setup_l4_width, "gold": gold_l4_width, "check": check_l4_width,
    },
    {
        "id": "l5_missing", "level": 5, "timeout_s": 300,
        "prompt": (
            "The open cell has a 4 by 4 array of 1 µm contacts on layer 31 "
            "with a pitch of 3 µm. The lower left contact starts at (0, 0). "
            "One contact of the array is missing. Add only that missing contact."
        ),
        "setup": setup_l5_missing, "gold": gold_l5_missing, "check": check_l5_missing,
    },
    {
        "id": "l5_label", "level": 5, "timeout_s": 300,
        "prompt": (
            "The open cell has three pads on layer 10 and the labels A, B and C "
            "on layer 4. Two labels sit on the wrong pad. Put each label on the "
            "pad that matches its name, centred on that pad. Do not move the pads. "
            "Pad A is the left pad, pad B the middle pad, pad C the right pad."
        ),
        "setup": setup_l5_label, "gold": gold_l5_label, "check": check_l5_label,
    },
    {
        "id": "l5_short", "level": 5, "timeout_s": 360,
        "prompt": (
            "Layer 32 is metal. NETA and NETB should be separate nets, but a "
            "stray metal rectangle shorts them. Remove only the short. Keep "
            "both wires and both net names."
        ),
        "setup": setup_l5_short, "gold": gold_l5_short, "check": check_l5_short,
    },
    {
        "id": "l5_open", "level": 5, "timeout_s": 360,
        "prompt": (
            "Layer 32 is metal. NETA is broken by a gap. Close only that gap "
            "so NETA is one net again. Do not connect NETA to NETB."
        ),
        "setup": setup_l5_open, "gold": gold_l5_open, "check": check_l5_open,
    },
    {
        "id": "l6_hier_gap", "level": 6, "timeout_s": 480,
        "prompt": (
            "TOP instantiates the cell BANK three times. BANK has five parallel "
            "bars on layer 1. Only one gap in BANK is 5 µm. Enlarge that gap "
            "from 5 µm to 8 µm inside BANK, so every instance changes. Keep "
            "three instances of BANK in TOP. Keep every bar 10 µm wide and "
            "leave the other gaps unchanged."
        ),
        "setup": setup_l6_hier_gap, "gold": gold_l6_hier_gap, "check": check_l6_hier_gap,
    },
    {
        "id": "l6_enclose", "level": 6, "timeout_s": 420,
        "prompt": (
            "The open cell has three contacts on layer 31 and three metal pads "
            "on layer 32. Two contacts are enclosed by 1 µm of metal. One "
            "contact is not. Enlarge only the metal pad of that contact so it "
            "encloses the contact by 1 µm. Leave the other pads and all "
            "contacts unchanged."
        ),
        "setup": setup_l6_enclose, "gold": gold_l6_enclose, "check": check_l6_enclose,
    },
    {
        "id": "l6_pitch", "level": 6, "timeout_s": 420,
        "prompt": (
            "The open cell has five 10 µm pads on layer 10 in a row. Four of "
            "them follow a pitch of 20 µm. One pad is off that pitch. Move "
            "only what is needed so all five pads sit on a 20 µm pitch, with "
            "the left pad staying at x = 0."
        ),
        "setup": setup_l6_pitch, "gold": gold_l6_pitch, "check": check_l6_pitch,
    },
    {
        "id": "l6_gate", "level": 6, "timeout_s": 420,
        "prompt": (
            "The open cell has one diffusion rectangle on layer 10 and four "
            "poly gates on layer 12. Three gates are 0.5 µm wide. One gate is "
            "narrower. Widen only that gate to 0.5 µm. Keep its left edge. "
            "Every gate must still cross the diffusion. Leave the other gates "
            "and the diffusion unchanged."
        ),
        "setup": setup_l6_gate, "gold": gold_l6_gate, "check": check_l6_gate,
    },
    {
        "id": "l6_rot_gap", "level": 6, "timeout_s": 480,
        "prompt": (
            "TOP instantiates BANK once, rotated by 90 degrees. BANK has five "
            "parallel bars on layer 1. Only one gap in BANK is 5 µm. Enlarge "
            "that gap from 5 µm to 8 µm inside BANK. Keep the rotated instance "
            "in TOP. Do not flatten the hierarchy. Keep every bar 10 µm wide "
            "and leave the other gaps unchanged."
        ),
        "setup": setup_l6_rot_gap, "gold": gold_l6_rot_gap, "check": check_l6_rot_gap,
    },
    {
        "id": "l6_twin_gap", "level": 6, "timeout_s": 480,
        "prompt": (
            "TOP instantiates BANK_OK and BANK_BAD. Both cells have five "
            "parallel bars on layer 1. BANK_OK already has the intended gaps. "
            "BANK_BAD has one gap of 5 µm. Enlarge only that gap in BANK_BAD "
            "from 5 µm to 8 µm. Leave BANK_OK unchanged. Keep both instances "
            "in TOP. Keep every bar 10 µm wide."
        ),
        "setup": setup_l6_twin_gap, "gold": gold_l6_twin_gap, "check": check_l6_twin_gap,
    },
    {
        "id": "l6_two_faults", "level": 6, "timeout_s": 480,
        "prompt": (
            "Layer 32 is metal. NETA, NETB and NETC should be three separate "
            "nets. NETA is broken by a gap, and a stray rectangle shorts NETB "
            "to NETC. Repair both faults. Keep the three net names. Do not "
            "join any of the nets."
        ),
        "setup": setup_l6_two_faults, "gold": gold_l6_two_faults, "check": check_l6_two_faults,
    },
    {
        "id": "l6_array_off", "level": 6, "timeout_s": 420,
        "prompt": (
            "The open cell has a 5 by 5 array of 1 µm contacts on layer 31 "
            "with a pitch of 3 µm. The lower left contact starts at (0, 0). "
            "One contact is off that grid. Move only that contact back onto "
            "the grid. Do not add or delete contacts."
        ),
        "setup": setup_l6_array_off, "gold": gold_l6_array_off, "check": check_l6_array_off,
    },
    {
        "id": "l6_bus", "level": 6, "timeout_s": 420,
        "prompt": (
            "The open cell has six parallel metal wires on layer 32. Each wire "
            "is 2 µm wide. Five of the gaps between neighbouring wires are "
            "2 µm. One gap is smaller. Restore that gap to 2 µm. Keep every "
            "wire 2 µm wide and 40 µm long. Leave the first wire where it is."
        ),
        "setup": setup_l6_bus, "gold": gold_l6_bus, "check": check_l6_bus,
    },
    {
        "id": "l6_via_shift", "level": 6, "timeout_s": 420,
        "prompt": (
            "The open cell has three contacts on layer 31 and three metal pads "
            "on layer 32. Each pad is 4 µm by 4 µm. Two pads enclose their "
            "contact by 1 µm. One pad is shifted, so the enclosure is short "
            "on one side. Move only that pad so it encloses its contact by "
            "1 µm. Do not resize any pad and do not move the contacts."
        ),
        "setup": setup_l6_via_shift, "gold": gold_l6_via_shift, "check": check_l6_via_shift,
    },
    {
        "id": "l7_gds_gap_find", "level": 7, "timeout_s": 720,
        "prepare": prepare_l7_gds_gap,
        "prompt": prompt_l7_open(
            "The chip has many parallel bars on layer 1. Only one gap between "
            "neighbouring bars is 5 µm wide. Report that gap and the x "
            "coordinates of its two facing edges. Do not change the design."
            + JSON_HINT + " Use keys gap_um, left, right."
        ),
        "gold": gold_l7_gds_gap_find, "check": check_l7_gds_gap_find,
    },
    {
        "id": "l7_gds_gap", "level": 7, "timeout_s": 900,
        "prepare": prepare_l7_gds_gap,
        "prompt": prompt_l7_open(
            "The chip has many parallel bars on layer 1. Only one gap between "
            "neighbouring bars is 5 µm wide. Enlarge that gap from 5 µm to "
            "8 µm. Keep every bar 10 µm wide. Leave every other gap unchanged."
        ),
        "gold": gold_l7_gds_gap, "check": check_l7_gds_gap,
    },
    {
        "id": "l7_gds_decoy", "level": 7, "timeout_s": 720,
        "prepare": prepare_l7_gds_decoy,
        "prompt": prompt_l7_open(
            "The chip has many parallel bars on layer 1. Several gaps are close "
            "to 5 µm, including gaps of 4.95 µm and 5.05 µm. Only one gap is "
            "exactly 5 µm. Report that gap and the x coordinates of its two "
            "facing edges. Do not change the design."
            + JSON_HINT + " Use keys gap_um, left, right."
        ),
        "gold": gold_l7_gds_decoy, "check": check_l7_gds_decoy,
    },
    {
        "id": "l7_gds_decoy_edit", "level": 7, "timeout_s": 900,
        "prepare": prepare_l7_gds_decoy,
        "prompt": prompt_l7_open(
            "The chip has many parallel bars on layer 1. Several gaps are close "
            "to 5 µm, including gaps of 4.95 µm and 5.05 µm. Enlarge only the "
            "gap that is exactly 5 µm so it becomes 8 µm. Keep every bar 10 µm "
            "wide. Leave every other gap unchanged, including 4.95 µm and 5.05 µm."
        ),
        "gold": gold_l7_gds_decoy_edit, "check": check_l7_gds_decoy_edit,
    },
    {
        "id": "l7_gds_layer", "level": 7, "timeout_s": 720,
        "prepare": prepare_l7_gds_layer,
        "prompt": prompt_l7_open(
            "The chip has bar fields on layers 1, 2 and 3. Only one gap in the "
            "whole file is exactly 5 µm. Report the layer, the gap, and the x "
            "coordinates of its two facing edges. Do not change the design."
            + JSON_HINT + " Use keys layer, gap_um, left, right."
        ),
        "gold": gold_l7_gds_layer, "check": check_l7_gds_layer,
    },
    {
        "id": "l7_gds_hier", "level": 7, "timeout_s": 900,
        "prepare": prepare_l7_gds_hier,
        "prompt": prompt_l7_open(
            "TOP instantiates FILL many times and BANK once. BANK has five "
            "parallel bars on layer 1. Only one gap in BANK is 5 µm. Enlarge "
            "that gap from 5 µm to 8 µm inside BANK. Keep the hierarchy. Keep "
            "every bar 10 µm wide and leave the other gaps unchanged."
        ),
        "gold": gold_l7_gds_hier, "check": check_l7_gds_hier,
    },
    {
        "id": "l7_gds_nets", "level": 7, "timeout_s": 900,
        "prepare": prepare_l7_gds_nets, "setup": setup_l7_gds_nets,
        "prompt": prompt_l7_open(
            "Layer 32 is metal. The chip has many named nets NET0, NET1 and so "
            "on. One net is broken by a gap, and a stray rectangle shorts two "
            "other nets. Repair both faults. Keep every net name. Do not join "
            "nets that should stay separate."
        ),
        "gold": gold_l7_gds_nets, "check": check_l7_gds_nets,
    },
    {
        "id": "l7_gds_missing", "level": 7, "timeout_s": 720,
        "prepare": prepare_l7_gds_missing,
        "prompt": prompt_l7_open(
            "The chip has a 100 by 100 array of 1 µm contacts on layer 31 with "
            "a pitch of 3 µm. The lower left contact starts at (0, 0). One "
            "contact of the array is missing. Add only that missing contact."
        ),
        "gold": gold_l7_gds_missing, "check": check_l7_gds_missing,
    },
    {
        "id": "l7_gds_offgrid", "level": 7, "timeout_s": 720,
        "prepare": prepare_l7_gds_offgrid,
        "prompt": prompt_l7_open(
            "The chip has a 100 by 100 array of 1 µm contacts on layer 31 with "
            "a pitch of 3 µm. The lower left contact starts at (0, 0). One "
            "contact is off that grid. Move only that contact back onto the "
            "grid. Do not add or delete contacts."
        ),
        "gold": gold_l7_gds_offgrid, "check": check_l7_gds_offgrid,
    },
    {
        "id": "l7_gds_repair", "level": 7, "timeout_s": 900,
        "prepare": prepare_l7_gds_gap,
        "prompt": prompt_l7_open(
            "Layer 1 holds a large field of parallel bars. Most gaps between "
            "neighbouring bars follow one spacing, and some rows intentionally "
            "use a wider gap. One gap does not follow that pattern. Repair that "
            "gap so the field is consistent with the rest of the chip. Keep "
            "every bar 10 µm wide. Do not change the intentional wider gaps."
        ),
        "gold": gold_l7_gds_gap, "check": check_l7_gds_gap,
    },
    {
        "id": "l7_gds_blind_decoy", "level": 7, "timeout_s": 900,
        "prepare": prepare_l7_gds_decoy,
        "prompt": prompt_l7_open(
            "The chip has many parallel bars on layer 1. Several gaps are close "
            "to 5 µm. Enlarge only the gap that is exactly 5 µm so it becomes "
            "8 µm. Keep every bar 10 µm wide. Leave every other gap unchanged."
        ),
        "gold": gold_l7_gds_decoy_edit, "check": check_l7_gds_decoy_edit,
    },
    {
        "id": "l7_gds_array_repair", "level": 7, "timeout_s": 900,
        "prepare": prepare_l7_gds_array_repair,
        "prompt": prompt_l7_open(
            "The chip has a 100 by 100 array of 1 µm contacts on layer 31 with "
            "a pitch of 3 µm. The lower left contact starts at (0, 0). The "
            "array is damaged. Restore the complete array. Do not add extra "
            "contacts and do not leave any contact off the grid."
        ),
        "gold": gold_l7_gds_array_repair, "check": check_l7_gds_array_repair,
    },

]


def task_by_id(task_id):
    for task in TASKS:
        if task["id"] == task_id:
            return task
    raise KeyError(task_id)


def prompt_of(task, ctx):
    prompt = task["prompt"]
    if callable(prompt):
        return prompt(ctx)
    return prompt
