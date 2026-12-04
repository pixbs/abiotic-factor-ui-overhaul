"""
Runs INSIDE the Abiotic Factor Mod Editor (Unreal's Python), not with normal Python.
Use tools/dump_widgets.ps1 or see README: it is started headless with
    AbioticFactorEditorCooked-Win64-Test.exe -run=pythonscript -script=<this file> ...

Read-only: loads the game's widget blueprints and writes their design-time
layout (every element, its parent, its slot / position data and its main
visual properties) to JSON files. Nothing in the game or the editor is changed.

Environment variables:
    ABF_DUMP_OUT     output folder (required)
    ABF_DUMP_FILTER  optional regex on the asset path (default: every widget blueprint)
"""
import json
import os
import re
import traceback

import unreal

OUT = os.environ["ABF_DUMP_OUT"]
FILTER = os.environ.get("ABF_DUMP_FILTER", "")

# Properties worth recording, tried on every widget (missing ones are skipped).
WIDGET_PROPS = [
    "visibility", "render_opacity", "render_transform", "render_transform_pivot", "is_enabled",
    "tool_tip_text", "clipping", "is_variable",
    # text
    "text", "font", "color_and_opacity", "justification", "auto_wrap_text", "wrap_text_at",
    "shadow_offset", "shadow_color_and_opacity", "min_desired_width", "text_transform_policy",
    "text_overflow_policy", "hint_text", "is_read_only", "is_password",
    # image / border / button
    "brush", "background", "brush_color", "content_color_and_opacity", "background_color",
    "padding", "widget_style", "style", "horizontal_alignment", "vertical_alignment",
    # boxes
    "width_override", "height_override", "min_desired_height", "max_desired_width",
    "max_desired_height", "min_aspect_ratio", "max_aspect_ratio", "override_width_override",
    "override_height_override", "size", "inner_slot_padding", "explicit_wrap_size", "wrap_size",
    "orientation", "stretch", "stretch_direction", "user_specified_scale", "scroll_bar_visibility",
    "consume_mouse_wheel", "always_show_scrollbar",
    # progress / slider / misc
    "percent", "fill_color_and_opacity", "bar_fill_type", "is_marquee", "value", "min_value",
    "max_value", "blur_strength", "apply_alpha_to_blur", "entry_widget_class", "entry_height",
    "entry_width", "selection_mode", "is_focusable",
]
SLOT_PROPS = [
    "layout_data", "auto_size", "z_order",                       # canvas
    "padding", "size", "horizontal_alignment", "vertical_alignment",  # box / overlay / border / button
    "row", "column", "row_span", "column_span", "layer", "nudge",  # grid
    "fill_empty_space", "fill_span_when_less_than", "force_new_line",  # wrap box
]


def plain(value, depth=0):
    """Turns an Unreal value into something JSON can hold."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, unreal.Text):
        return str(value)
    if isinstance(value, unreal.Name):
        return str(value)
    if isinstance(value, unreal.EnumBase):
        return value.name
    if isinstance(value, unreal.Object):
        try:
            return value.get_path_name()
        except Exception:
            return str(value)
    if isinstance(value, unreal.StructBase):
        try:
            return value.export_text()
        except Exception:
            return str(value)
    if isinstance(value, (list, tuple, unreal.Array)) and depth < 2:
        return [plain(v, depth + 1) for v in list(value)[:64]]
    try:
        return str(value)
    except Exception:
        return None


def props_of(obj, names):
    out = {}
    for name in names:
        try:
            value = obj.get_editor_property(name)
        except Exception:
            continue
        value = plain(value)
        if value is None or value == "" or value == []:
            continue
        out[name] = value
    return out


def describe(widget):
    cls = widget.get_class()
    entry = {
        "name": widget.get_name(),
        "class": cls.get_name(),
        "class_path": cls.get_path_name(),
        "props": props_of(widget, WIDGET_PROPS),
    }
    try:
        slot = widget.get_editor_property("slot")
    except Exception:
        slot = None
    if slot:
        entry["slot_class"] = slot.get_class().get_name()
        entry["slot"] = props_of(slot, SLOT_PROPS)
    try:
        parent = widget.get_parent()
        entry["parent"] = parent.get_name() if parent else None
        # position among the parent's children (draw / stacking order inside boxes)
        entry["index"] = parent.get_child_index(widget) if parent else 0
    except Exception:
        entry.setdefault("parent", None)
    return entry


def main():
    os.makedirs(OUT, exist_ok=True)
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    rx = re.compile(FILTER, re.I) if FILTER else None

    # Every widget blueprint the game ships (cooked: the asset is its generated class).
    targets = []
    for data in registry.get_all_assets():
        cls = str(data.asset_class_path.asset_name)
        if cls not in ("WidgetBlueprintGeneratedClass", "WidgetBlueprint"):
            continue
        package = str(data.package_name)
        if not package.startswith("/Game/"):
            continue
        if rx and not rx.search(package):
            continue
        targets.append((package, str(data.asset_name)))
    targets.sort()
    unreal.log("ABF dump: %d widget blueprints to read" % len(targets))

    index, failed = [], []
    loaded = {}
    for package, asset_name in targets:
        class_name = asset_name if asset_name.endswith("_C") else asset_name + "_C"
        class_path = "%s.%s" % (package, class_name)
        try:
            cls = unreal.load_object(None, class_path)
            if cls:
                loaded[class_path] = cls
            else:
                failed.append({"asset": package, "error": "class did not load"})
        except Exception as e:
            failed.append({"asset": package, "error": repr(e)})

    # The design-time elements of a widget blueprint are objects that live
    # inside its class, under "<class>:WidgetTree.<element name>".
    by_class = {path: [] for path in loaded}
    for widget in unreal.ObjectIterator(unreal.Widget):
        try:
            path = widget.get_path_name()
        except Exception:
            continue
        marker = path.find(":WidgetTree.")
        if marker < 0:
            continue
        owner = path[:marker]
        if owner in by_class and "." not in path[marker + len(":WidgetTree."):]:
            by_class[owner].append(widget)

    for class_path in sorted(by_class):
        package = class_path.rsplit(".", 1)[0]
        try:
            elements = [describe(w) for w in by_class[class_path]]
            names = {e["name"] for e in elements}
            roots = [e["name"] for e in elements if not e.get("parent") or e["parent"] not in names]
            cls = loaded[class_path]
            parent_class = None
            try:
                parent_class = unreal.SystemLibrary.get_path_name(cls.get_super_class()) if hasattr(cls, "get_super_class") else None
            except Exception:
                pass
            record = {
                "asset": package,
                "class_path": class_path,
                "parent_class": parent_class,
                "roots": roots,
                "elements": elements,
            }
            rel = package[len("/Game/"):] + ".json"
            target = os.path.join(OUT, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as f:
                json.dump(record, f, indent=1, ensure_ascii=False)
            uses = sorted({e["class_path"].rsplit(".", 1)[0] for e in elements if e["class_path"].startswith("/Game/")})
            index.append({"asset": package, "elements": len(elements), "uses": uses, "file": rel})
        except Exception:
            failed.append({"asset": package, "error": traceback.format_exc()})

    with open(os.path.join(OUT, "_index.json"), "w", encoding="utf-8") as f:
        json.dump({"widgets": index, "failed": failed}, f, indent=1, ensure_ascii=False)
    unreal.log("ABF dump: wrote %d widgets, %d failed" % (len(index), len(failed)))


try:
    main()
except Exception:
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "_error.txt"), "w", encoding="utf-8") as f:
        f.write(traceback.format_exc())
    raise
