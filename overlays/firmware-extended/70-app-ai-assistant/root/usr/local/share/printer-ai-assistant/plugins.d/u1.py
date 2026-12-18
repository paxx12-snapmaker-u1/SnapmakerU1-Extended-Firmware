# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""The Snapmaker U1 itself, for ai-assistant (plugins.d): its four toolheads, the
filament each one uses and the firmware's feeding sequences, and `requires:` of
drop-ins against extended2.cfg. Each feature of this firmware adds its own plugin
next to this one (Firmware Config, RFID, cameras, Remote Screen, AFC, pushraker)."""

import configparser
import re

EXTENDED_CFG = "/home/lava/printer_data/config/extended/extended2.cfg"
FALSY = {"", "none", "false", "off", "no", "0", "disabled"}
ACTIVE_STATES = ("printing", "paused")


def setting(section, option, path=EXTENDED_CFG):
    parser = configparser.ConfigParser(strict=False, interpolation=None, allow_no_value=True)
    try:
        parser.read(path)
        return parser.get(section, option, fallback=None)
    except (configparser.Error, OSError):
        return None


def requirement_met(expr, path=EXTENDED_CFG):
    """`requires:` of a drop-in: `section.option` (set to something other than
    none/false/off/no/0), `section.option=a|b` (one of) or `section.option!=a|b`.
    Malformed counts as met."""
    m = re.fullmatch(r"\s*([A-Za-z0-9_ -]+)\.([A-Za-z0-9_-]+)\s*(?:(!?=)\s*(.*?))?\s*", expr or "")
    if not m:
        return True
    section, option, op, values = m.groups()
    value = (setting(section.strip(), option, path) or "").strip().lower()
    if not op:
        return value not in FALSY
    wanted = {v.strip().lower() for v in values.split("|")}
    return (value in wanted) == (op == "=")


def _name(*parts):
    return " ".join(str(p) for p in parts if p not in (None, "", "NONE")).strip()


def tool_filament(st, index):
    """get_printer_status' filament of one tool: `configured` (print_task_config) and
    `tag` (filament_detect)."""
    ptc = st.get("print_task_config") or {}

    def at(key):
        values = ptc.get(key) or []
        return values[index] if index < len(values) else None

    out = {}
    if at("filament_type") not in (None, "", "NONE"):
        rgba = str(at("filament_color_rgba") or "")
        out["configured"] = {k: v for k, v in (
            ("vendor", at("filament_vendor")), ("type", at("filament_type")), ("sub_type", at("filament_sub_type")),
            ("color", "#" + rgba[:6] if len(rgba) >= 6 else None), ("spoolman_spool", at("filament_spool_id") or None),
            ("official", at("filament_official"))) if v not in (None, "")}
    info = (st.get("filament_detect") or {}).get("info") or []
    t = info[index] if index < len(info) and isinstance(info[index], dict) else {}
    if t.get("MAIN_TYPE") not in (None, "", "NONE"):
        out["tag"] = {k: t[k] for k in ("VENDOR", "MAIN_TYPE", "SUB_TYPE", "RGB_1", "HOTEND_MIN_TEMP",
                                         "HOTEND_MAX_TEMP", "BED_TEMP") if t.get(k) not in (None, "", "NONE")}
    conf, tag = out.get("configured") or {}, out.get("tag") or {}
    # the tag's temperature range only when the tag is the filament the printer uses
    if tag.get("HOTEND_MIN_TEMP") and tag.get("HOTEND_MAX_TEMP") and \
            (not conf or str(conf.get("type", "")).upper() == str(tag.get("MAIN_TYPE", "")).upper()):
        out["hotend_range"] = [tag["HOTEND_MIN_TEMP"], tag["HOTEND_MAX_TEMP"]]
    summary = _name(conf.get("vendor"), conf.get("type"), conf.get("sub_type"))
    if conf.get("spoolman_spool"):
        summary += f" (Spoolman spool {conf['spoolman_spool']})"
    tag_name = _name(tag.get("VENDOR"), tag.get("MAIN_TYPE"), tag.get("SUB_TYPE"))
    if tag_name and tag_name != _name(conf.get("vendor"), conf.get("type"), conf.get("sub_type")):
        summary += f"; tag: {tag_name}"
    if summary.strip("; "):
        out["summary"] = summary.strip("; ").replace("; tag", "tag", 1) if not conf else summary
    return out


def register(ctx, extended_cfg=EXTENDED_CFG):
    ToolError = ctx.ToolError

    # ---- G-code ------------------------------------------------------------------

    ctx.add_motion_commands("T0", "T1", "T2", "T3", "AUTO_FEEDING", "MANUAL_FEEDING", "CHANGE_TOOL")

    # ---- documents -----------------------------------------------------------------

    ctx.doc_requires(lambda expr: requirement_met(expr, extended_cfg))

    # ---- filament per tool: what the printer uses, and what the tag says -----------
    # print_task_config is how the printer is configured (from the tag, a Spoolman spool
    # or set by hand): slicing, temperatures and Spoolman follow it. filament_detect is
    # only what the RFID tag holds; with a Spoolman spool the two can differ.

    ctx.query_objects(filament_detect=None, print_task_config=[
        "filament_vendor", "filament_type", "filament_sub_type", "filament_color_rgba", "filament_official",
        "filament_spool_id", "filament_exist"])
    ctx.filament(tool_filament)

    # ---- filament: the firmware's own sequences, idle only -------------------------

    def tool_number(value):
        try:
            n = int(str(value).upper().lstrip("T"))
        except ValueError:
            n = -1
        if not 0 <= n <= 3:
            raise ToolError("tool must be 0-3 (T0-T3)")
        return n

    def idle_only(what):
        state = (ctx.status().get("print_stats") or {}).get("state")
        if state in ACTIVE_STATES:
            raise ToolError(f"{what} is not available while a print is {state}: the firmware only "
                            "feeds filament when the printer is idle (or on its own runout handling).")

    def feeding(load):
        verb = "LOAD" if load else "UNLOAD"

        def handler(tool):
            n = tool_number(tool)
            idle_only("Loading filament" if load else "Unloading filament")
            script = f"AUTO_FEEDING EXTRUDER={n} {verb}=1"
            ctx.confirm(f"{'Load filament on' if load else 'Unload filament from'} T{n}?",
                        {"gcode": script,
                         "note": "Needs filament in the lane (it must be detected); heats and feeds by itself."
                         if load else "Heats the nozzle to the unload temperature, retracts the filament, "
                                      "takes a few minutes."})
            ctx.act(lambda: ctx.gcode(script, timeout=600))
            return (f"T{n}: load finished (it only starts when the lane has detected filament). "
                    "Check get_printer_status." if load else f"T{n}: unloaded.")
        return handler

    tool_schema = {"tool": {"type": "integer", "minimum": 0, "maximum": 3, "description": "0-3 for T0-T3"}}
    ctx.add_tool("load_filament", "confirm",
                 "Load filament on a tool (T0-T3) with the firmware's own feeding sequence (AUTO_FEEDING "
                 "LOAD=1): it heats and feeds by itself. Idle printer only; the lane must have filament.",
                 tool_schema, ["tool"], feeding(True))
    ctx.add_tool("unload_filament", "confirm",
                 "Unload the filament of a tool (T0-T3): AUTO_FEEDING UNLOAD=1, which heats the nozzle and "
                 "retracts. Idle printer only.", tool_schema, ["tool"], feeding(False))

