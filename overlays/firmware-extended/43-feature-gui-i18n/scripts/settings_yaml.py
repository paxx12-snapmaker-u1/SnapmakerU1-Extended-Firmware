#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Prints the `firmware-config` setting for the touchscreen language, with one
# option per bundled language, named by its `language_name`.
#
# Usage: settings_yaml.py <gui-i18n dir>
import glob, json, os, sys


def option(value, label, confirm, message):
    """One option of the setting. JSON strings are valid YAML scalars."""
    cmd = (f"/usr/local/bin/extended-config.py add /oem/printer_data/config/extended/extended2.cfg components gui_language {value}\n"
           f"echo \"\"\n"
           f"echo \">> {message} Restarting the touchscreen UI...\"\n"
           f"/etc/init.d/S90lmd restart\n")
    return (f"          {value}:\n"
            f"            label: {json.dumps(label, ensure_ascii=False)}\n"
            f"            confirm: {json.dumps(confirm, ensure_ascii=False)}\n"
            f"            cmd: [\"bash\", \"-xec\", {json.dumps(cmd, ensure_ascii=False)}]\n")


description = ("Shows the selected language on the stock touchscreen UI in place of English. "
               "Select English on the touchscreen to see it; the other stock languages are unchanged.")
text = (f"# Generated at build time by overlays/firmware-extended/43-feature-gui-i18n/scripts/settings_yaml.py\n"
        f"# from the bundled languages in /usr/local/share/gui-i18n.\n"
        f"\n"
        f"settings:\n"
        f"  snapmaker_components:\n"
        f"    items:\n"
        f"      gui_language:\n"
        f"        label: Touchscreen Language\n"
        f"        description: {json.dumps(description)}\n"
        f"        help_url: https://snapmakeru1-extended-firmware.pages.dev/touchscreen_translations\n"
        f"        get_cmd: [\"/usr/local/bin/extended-config.py\", \"get\", \"/oem/printer_data/config/extended/extended2.cfg\", \"components\", \"gui_language\", \"stock\"]\n"
        f"        default: stock\n"
        f"        options:\n")
text += option("stock", "Stock", "Show English on the touchscreen again?\n\nThe touchscreen UI restarts to apply the change.",
               "Stock touchscreen languages selected.")
for path in sorted(glob.glob(os.path.join(sys.argv[1], "locales/*.json"))):
    code = os.path.basename(path)[:-5]
    name = json.load(open(path, encoding="utf-8"))["language_name"]
    text += option(code, f"{name} ({code})",
                   f"Show {name} on the touchscreen?\n\nSelect English on the touchscreen to see it. Only the stock "
                   "Snapmaker UI is translated, not HelixScreen.\n\nThe touchscreen UI restarts to apply the change.",
                   f"{name} ({code}) selected.")
sys.stdout.write(text)
