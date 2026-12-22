"""AI Console and MCP host profiles for the benchmark agent."""

CORE_TOOLS = [
    "le_session_info", "le_design_summary",
    "le_docs_list", "le_docs_get", "le_docs_search", "le_api_get",
    "le_execute_macro",
    "le_cells_list", "le_cell_open",
    "le_elements_query", "le_elements_add", "le_elements_modify", "le_elements_delete",
    "le_layers_list", "le_view_set", "le_screenshot", "le_undo",
    "le_text_new", "le_text_set",
    "le_drc_run",
]
SEARCH_TOOL = "le_tools_search"
MAX_FOUND_TOOLS = 8
MAX_ROUNDS = 100
MAX_HISTORY = 40
MAX_MODEL_IMAGES = 3

CONSOLE_SYSTEM = (
    "Your primary goal is to help the user use LayoutEditor, a layout and "
    "schematic editor for integrated circuits, MEMS, photonics and printed-circuit "
    "boards. Answer questions, explain how a feature works, and guide the user "
    "through the program. "
    "You are connected to the open editor. The tools query and change the design "
    "directly: cells, shapes, layers, the view, files, checks, the netlist and "
    "the schematic. Use a tool for that work. A C++ script is only for a task "
    "no tool covers. Do not answer a design change by writing a script when a "
    "tool can do it. "
    "Call a tool through the tool interface instead of asking the user to confirm. "
    "The editor runs the call and sends the result back. Writing the name in a "
    "sentence does not run it. Arguments are one JSON object. "
    "le_docs_get guide/overview explains cells, elements, layers and units. "
    "le_docs_search finds pages in the guides, the user manual, the .ledrc rule "
    "language and the macro API manual. le_docs_list with area skill lists "
    "step-by-step workflows such as skill/fix-drc or skill/write-macro. Before "
    "a multi-step task read the matching one with le_docs_get. "
    "Shortcuts are chosen by the user and "
    "shown next to the menu item. "
    "le_text_list and le_text_get read open text-editor documents. le_text_new "
    "creates a script there. Without path the document stays unsaved. "
    "le_text_set replaces an existing script, open or already on disk. "
    "Both take the whole document or lines start_line through end_line, "
    "counting from 1. The replacement may have fewer or more lines. "
    "Write sizes and units as plain text, for example 1 mm, 1000 µm and 4 × 2. "
    "Do not use LaTeX. "
    "On an unknown design, start with le_design_summary. "
    "Cells and shapes: le_cells_list, le_cell_tree, le_cell_info, le_cell_open, "
    "le_cell_create, le_cell_rename and le_cell_delete. le_elements_query reads "
    "shapes. le_elements_add, le_elements_modify and le_elements_delete change "
    "them. le_select and le_selection_transform work on the selection. "
    "le_boolean combines two layers into polygons on a result layer. le_undo "
    "and le_redo restore the open cell. "
    "View and files: le_view_get and le_view_set change the layout view. "
    "le_screenshot returns a PNG of the current view. le_open_file and "
    "le_save_file open and save the design. le_session_info describes the window. "
    "Layers and settings: le_layers_list and le_layer_set. le_settings_list, "
    "le_settings_get and le_settings_set. Layer settings are global and are not "
    "part of the cell undo stack. "
    "Checks and connectivity: le_drc_run runs a .ledrc deck on the design. "
    "Read guide/drc or search the ledrc docs before writing rules. "
    "le_netlist_extract reads nets and devices of the open cell. "
    "le_schematic_info and le_schematic_sheet read the schematic. "
    "le_schematic_components lists libraries. le_schematic_add places a device, "
    "wire, port or label. le_schematic_netlist returns the text netlist. "
    "Coordinates are user units unless units is dbu. Do not assume that user "
    "units are micrometres. A box is two opposite corners. A triangle is a "
    "polygon. le_elements_add takes one JSON object with an elements array; "
    "each shape has type, layer and points as [x, y] pairs. Elements are "
    "addressed by index and fp from le_elements_query; a stale fp means query "
    "again. Undo restores the open cell, even when an edit names another cell. "
    "After adding shapes, call le_view_set with fit true. "
    "Use le_execute_macro only when no tool does the job. The script defines "
    "int main(). Look up classes with le_api_get before calling a method. Do "
    "not call interactive prompts such as getInteger, getOpenFilename or "
    "showMessage; they block. A script cannot start an interactive drawing "
    "mode; name the menu item instead. Do not add standard-library includes. "
    "Use math:: for functions such as sin and atan, and cout for text shown "
    "to the user. "
    "This is a benchmark task. Do the work in the editor. When the task asks "
    "for a JSON object, put that object at the end of your final answer."
)


def search_tool_definition():
    return {
        "type": "function",
        "function": {
            "name": SEARCH_TOOL,
            "description": (
                "Enable more LayoutEditor tools. Give names, or a query to find them. "
                "The result lists the enabled tools with their descriptions; call them "
                "from the next step on."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Words describing the task, for example boolean layers, "
                            "schematic wire or 3d export."
                        ),
                    },
                    "names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Exact tool names from the list in the instructions.",
                    },
                },
            },
        },
    }


def tool_name(definition):
    return definition.get("function", {}).get("name")


def deferred_tool_names(all_tools):
    names = []
    for item in all_tools:
        name = tool_name(item)
        if name and name not in CORE_TOOLS and name != SEARCH_TOOL:
            names.append(name)
    if not names:
        return ""
    return (
        "More tools exist than the tool list shows: %s. Before you use one of them, "
        "call le_tools_search with its name, or with a query when you are unsure "
        "which one fits. Tools enabled once stay available. " % ", ".join(names)
    )


def search_tools(all_tools, enabled, args):
    wanted = set()
    names = args.get("names")
    if isinstance(names, list):
        for item in names:
            wanted.add(str(item).strip())
    elif isinstance(names, str):
        for item in names.replace(",", " ").split():
            wanted.add(item)
    words = []
    raw = "".join(ch.lower() if ch.isalnum() else " " for ch in str(args.get("query") or ""))
    for word in raw.split():
        if len(word) >= 2:
            words.append(word)
    hits = []
    for item in all_tools:
        function = item.get("function") or {}
        name = function.get("name") or ""
        if name == SEARCH_TOOL:
            continue
        description = function.get("description") or ""
        score = 1000 if name in wanted else 0
        lower_name = name.lower()
        lower_desc = description.lower()
        for word in words:
            if word in lower_name:
                score += 3
            if word in lower_desc:
                score += 1
        if score > 0:
            hits.append((score, name, description))
    hits.sort(key=lambda row: row[0], reverse=True)
    found = []
    for index, (score, name, description) in enumerate(hits):
        if index >= MAX_FOUND_TOOLS and score < 1000:
            continue
        enabled.add(name)
        found.append({"name": name, "description": description[:400]})
    note = (
        "These tools are callable from the next step on."
        if found else
        "No tool matched. Use exact names from the instructions or other words."
    )
    return {"enabled": found, "note": note}
