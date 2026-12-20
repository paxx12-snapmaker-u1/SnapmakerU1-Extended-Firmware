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
# Arabic (`ar-*`) is mounted over the Hebrew files instead: the stock GUI draws
# right-to-left text only there. Selecting Hebrew on the touchscreen then shows Arabic.
#
# Ordered after `30-helixscreen.sh`; nothing is mounted while HelixScreen is
# the selected GUI. This file is sourced by `S90lmd`, so it must never `exit`.
if [ "$1" = start ]; then
	GUII18N_DIR=/usr/local/share/gui-i18n
	GUII18N_USER=/oem/printer_data/gui-i18n   # languages added by the user (uploaded from the firmware-config page)
	GUII18N_CFG=/oem/printer_data/config/extended/extended2.cfg
	GUII18N_UI=/home/lava/resource/locales/en-GB.json
	GUII18N_ERR=/home/lava/resource/text/exception_en-GB.json

	# Always start from the stock files, so a changed language is picked up on an `lmd` restart as well.
	for GUII18N_F in "$GUII18N_UI" "$GUII18N_ERR" /home/lava/resource/locales/he-IL.json /home/lava/resource/text/exception_he-IL.json; do
		while grep -q " $GUII18N_F " /proc/mounts; do
			umount "$GUII18N_F" 2>/dev/null || umount -l "$GUII18N_F" 2>/dev/null || break
		done
	done

	GUII18N_LANG=$(/usr/local/bin/extended-config.py get "$GUII18N_CFG" components gui_language stock 2>/dev/null)
	GUII18N_GUI=$(/usr/local/bin/extended-config.py get "$GUII18N_CFG" components gui snapmaker 2>/dev/null)

	case "$GUII18N_LANG" in
	ar-*) GUII18N_UI=/home/lava/resource/locales/he-IL.json
		GUII18N_ERR=/home/lava/resource/text/exception_he-IL.json
		GUII18N_SLOT=Hebrew ;;
	*) GUII18N_SLOT=English ;;
	esac

	GUII18N_SRC=$GUII18N_DIR/locales/$GUII18N_LANG.json

	# not a built-in language -> look in the user directory; the file must be valid JSON
	if [ ! -f "$GUII18N_SRC" ] && [ -f "$GUII18N_USER/locales/$GUII18N_LANG.json" ] &&
		python3 -c 'import json,sys; [json.load(open(f,encoding="utf-8")) for f in sys.argv[1:]]' \
			"$GUII18N_USER/locales/$GUII18N_LANG.json" "$GUII18N_USER/text/exception_$GUII18N_LANG.json" 2>/dev/null; then
		GUII18N_DIR=$GUII18N_USER
		GUII18N_SRC=$GUII18N_DIR/locales/$GUII18N_LANG.json
	fi

	# An uploaded language is filled up from the stock English files (mounts are off at this point),
	# so texts added by a firmware update are shown in English until the upload is updated.
	GUII18N_SRCERR=$GUII18N_DIR/text/exception_$GUII18N_LANG.json
	if [ "$GUII18N_DIR" = "$GUII18N_USER" ] && [ "$GUII18N_GUI" != helixscreen ] &&
		python3 /usr/local/bin/gui-i18n-merge.py /home/lava/resource/locales/en-GB.json "$GUII18N_SRC" /tmp/gui-i18n/ui.json &&
		python3 /usr/local/bin/gui-i18n-merge.py /home/lava/resource/text/exception_en-GB.json "$GUII18N_SRCERR" /tmp/gui-i18n/err.json; then
		GUII18N_SRC=/tmp/gui-i18n/ui.json
		GUII18N_SRCERR=/tmp/gui-i18n/err.json
	fi

	if [ "$GUII18N_LANG" = stock ] || [ "$GUII18N_GUI" = helixscreen ]; then
		:
	elif ! expr "$GUII18N_LANG" : '[a-z][a-z]-[A-Z][A-Z]$' >/dev/null || [ ! -f "$GUII18N_SRC" ] || [ ! -f "$GUII18N_SRCERR" ]; then
		logger -p user.warn -t "lmd[$$]" -- "Touchscreen language '$GUII18N_LANG' not available, using stock languages"
	elif mount -o ro --bind "$GUII18N_SRC" "$GUII18N_UI" &&
		mount -o ro --bind "$GUII18N_SRCERR" "$GUII18N_ERR"; then
		logger -p user.info -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG shown in place of $GUII18N_SLOT"
	else
		umount "$GUII18N_UI" 2>/dev/null
		logger -p user.warn -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG: mount failed, using stock languages"
	fi

	unset GUII18N_USER GUII18N_DIR GUII18N_CFG GUII18N_UI GUII18N_ERR GUII18N_F GUII18N_LANG GUII18N_GUI GUII18N_SRC GUII18N_SRCERR GUII18N_SLOT
fi
