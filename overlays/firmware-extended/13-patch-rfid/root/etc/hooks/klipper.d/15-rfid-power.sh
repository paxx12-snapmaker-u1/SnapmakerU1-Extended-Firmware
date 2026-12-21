# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Link extended/klipper/rfid_slot34_reduced.cfg to the reduced-power config (slots 3 and 4)
# when `[rfid_power] slot34` is `reduced` in extended2.cfg and detection is
# `snapmaker`; otherwise no file is left. Errors here never stop Klipper.
if [ "$1" = start ]; then
    RFID_POWER_CFG="/oem/printer_data/config/extended/klipper/rfid_slot34_reduced.cfg"
    RFID_POWER_TWEAK="/usr/local/share/firmware-config/tweaks/klipper/rfid_slot34_reduced.cfg"
    RFID_EXT_CFG="/oem/printer_data/config/extended/extended2.cfg"

    rm -f "$RFID_POWER_CFG"
    RFID_POWER=$(/usr/local/bin/extended-config.py get "$RFID_EXT_CFG" rfid_power slot34 stock 2>/dev/null)
    case "$RFID_POWER" in
        ""|stock) ;;
        reduced)
            if [ "$(/usr/local/bin/extended-config.py get "$RFID_EXT_CFG" components rfid snapmaker 2>/dev/null)" = snapmaker ]; then
                ln -sf "$RFID_POWER_TWEAK" "$RFID_POWER_CFG" 2>/dev/null
                chown -h lava:lava "$RFID_POWER_CFG" 2>/dev/null
            fi
            ;;
        *) echo "rfid_power slot34: invalid value '$RFID_POWER', using stock" >&2 ;;
    esac
    unset RFID_POWER_CFG RFID_POWER_TWEAK RFID_EXT_CFG RFID_POWER
fi
