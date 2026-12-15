# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @xtronets
#
# Show a bundled language on the stock touchscreen GUI when
# `[components] gui_language` selects one (e.g. `pl-PL`).
#
# The stock GUI has a fixed, compiled-in list of languages, so the selected
# translation is bind-mounted read-only over the English files in
# /home/lava/resource (`locales/en-GB.json` and `text/exception_en-GB.json`).
# Selecting English on the touchscreen then shows the selected language; the
# other stock languages are unchanged. Nothing on disk changes; `stock`
# restores the English files on the next `lmd` start.
#
# Ordered after `30-helixscreen.sh`; nothing is mounted while HelixScreen is
# the selected GUI. This file is sourced by `S90lmd`, so it must never `exit`.
if [ "$1" = start ]; then
	GUII18N_DIR=/usr/local/share/gui-i18n
	GUII18N_CFG=/oem/printer_data/config/extended/extended2.cfg
	GUII18N_UI=/home/lava/resource/locales/en-GB.json
	GUII18N_ERR=/home/lava/resource/text/exception_en-GB.json

	# Always start from the stock files, so a changed language is picked up on an `lmd` restart as well.
	for GUII18N_F in "$GUII18N_UI" "$GUII18N_ERR"; do
		while grep -q " $GUII18N_F " /proc/mounts; do
			umount "$GUII18N_F" 2>/dev/null || umount -l "$GUII18N_F" 2>/dev/null || break
		done
	done

	GUII18N_LANG=$(/usr/local/bin/extended-config.py get "$GUII18N_CFG" components gui_language stock 2>/dev/null)
	GUII18N_GUI=$(/usr/local/bin/extended-config.py get "$GUII18N_CFG" components gui snapmaker 2>/dev/null)

	case "$GUII18N_LANG" in
	stock | "") ;;
	[a-z][a-z]-[A-Z][A-Z])
		if [ "$GUII18N_GUI" = helixscreen ]; then
			:
		elif [ -f "$GUII18N_DIR/locales/$GUII18N_LANG.json" ] && [ -f "$GUII18N_DIR/text/exception_$GUII18N_LANG.json" ]; then
			if mount -o ro --bind "$GUII18N_DIR/locales/$GUII18N_LANG.json" "$GUII18N_UI" &&
				mount -o ro --bind "$GUII18N_DIR/text/exception_$GUII18N_LANG.json" "$GUII18N_ERR"; then
				logger -p user.info -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG shown in place of English"
			else
				umount "$GUII18N_UI" 2>/dev/null
				logger -p user.warn -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG: mount failed, using stock languages"
			fi
		else
			logger -p user.warn -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG not available, using stock languages"
		fi
		;;
	*)
		logger -p user.warn -t "lmd[$$]" -- "Invalid gui_language '$GUII18N_LANG', using stock languages"
		;;
	esac

	unset GUII18N_DIR GUII18N_CFG GUII18N_UI GUII18N_ERR GUII18N_F GUII18N_LANG GUII18N_GUI
fi
