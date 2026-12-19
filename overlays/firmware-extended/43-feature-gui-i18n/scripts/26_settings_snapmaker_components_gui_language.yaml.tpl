# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @xtronets
#
# Template: `scripts/01-gui-i18n.sh` appends one option per bundled language.

settings:
  snapmaker_components:
    items:
      gui_language:
        label: Touchscreen Language
        description: Shows the selected language on the stock touchscreen UI in place of English. Select English on the touchscreen to see it; the other stock languages are unchanged.
        help_url: https://snapmakeru1-extended-firmware.pages.dev/touchscreen_translations
        get_cmd:
          - /usr/local/bin/extended-config.py
          - get
          - /oem/printer_data/config/extended/extended2.cfg
          - components
          - gui_language
          - stock
        default: stock
        options:
          stock:
            label: Stock
            confirm: "Show English on the touchscreen again?\n\nThe touchscreen UI restarts to apply the change."
            cmd:
              - bash
              - -xec
              - |
                /usr/local/bin/extended-config.py add /oem/printer_data/config/extended/extended2.cfg components gui_language stock
                echo ""
                echo ">> Stock touchscreen languages selected. Restarting the touchscreen UI..."
                /usr/local/bin/gui-restart.sh
