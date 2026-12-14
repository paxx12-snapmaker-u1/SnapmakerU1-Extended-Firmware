# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @xtronets
#
# Show a bundled language on the stock touchscreen GUI when
# `[components] gui_language` selects one (e.g. `pl-PL`).
#
# The stock GUI has a fixed, compiled-in list of languages, so the selected
# translation is bind-mounted read-only over every stock language file in
# /home/lava/resource (`locales/<code>.json` and `text/exception_<code>.json`).
# Whichever of those languages is chosen on the touchscreen then shows the
# selected language. Nothing on disk changes; `stock` restores the stock files
# on the next `lmd` start.
#
# Languages that the GUI draws with their own font are left alone, because the
# translation would not be displayed correctly: Hebrew (Hebrew font, right to
# left), Korean (Nanum Gothic), Japanese and Chinese (Source Han Sans). The
# build step `scripts/01-validate-translations.py` fails when a stock language
# that is not listed here cannot be drawn with the Roboto font.
#
# Ordered after `30-helixscreen.sh`; nothing is mounted while HelixScreen is
# the selected GUI. This file is sourced by `S90lmd`, so it must never `exit`.
if [ "$1" = start ]; then
	GUII18N_DIR=/usr/local/share/gui-i18n
	GUII18N_CFG=/oem/printer_data/config/extended/extended2.cfg
	GUII18N_RES=/home/lava/resource
	GUII18N_SKIP=" he-IL ko-KR ja-JP zh-CN zh-TW "

	# Always start from the stock files, so a changed language is picked up on an `lmd` restart as well.
	for GUII18N_MP in $(awk '{ print $2 }' /proc/mounts); do
		case "$GUII18N_MP" in
		"$GUII18N_RES"/locales/*.json | "$GUII18N_RES"/text/exception_*.json)
			umount "$GUII18N_MP" 2>/dev/null || umount -l "$GUII18N_MP" 2>/dev/null
			;;
		esac
	done

	GUII18N_LANG=$(/usr/local/bin/extended-config.py get "$GUII18N_CFG" components gui_language stock 2>/dev/null)
	GUII18N_GUI=$(/usr/local/bin/extended-config.py get "$GUII18N_CFG" components gui snapmaker 2>/dev/null)

	case "$GUII18N_LANG" in
	stock | "") ;;
	[a-z][a-z]-[A-Z][A-Z])
		if [ "$GUII18N_GUI" = helixscreen ]; then
			:
		elif [ -f "$GUII18N_DIR/locales/$GUII18N_LANG.json" ] && [ -f "$GUII18N_DIR/text/exception_$GUII18N_LANG.json" ]; then
			GUII18N_N=0
			for GUII18N_F in "$GUII18N_RES"/locales/[a-z][a-z]-[A-Z][A-Z].json "$GUII18N_RES"/text/exception_[a-z][a-z]-[A-Z][A-Z].json; do
				[ -f "$GUII18N_F" ] || continue
				GUII18N_CODE=${GUII18N_F##*/}
				GUII18N_CODE=${GUII18N_CODE#exception_}
				GUII18N_CODE=${GUII18N_CODE%.json}
				case "$GUII18N_SKIP" in *" $GUII18N_CODE "*) continue ;; esac
				case "$GUII18N_F" in
				"$GUII18N_RES"/locales/*) GUII18N_SRC="$GUII18N_DIR/locales/$GUII18N_LANG.json" ;;
				*) GUII18N_SRC="$GUII18N_DIR/text/exception_$GUII18N_LANG.json" ;;
				esac
				if mount -o ro --bind "$GUII18N_SRC" "$GUII18N_F" 2>/dev/null; then
					GUII18N_N=$((GUII18N_N + 1))
				else
					logger -p user.warn -t "lmd[$$]" -- "Touchscreen language: cannot mount over $GUII18N_F"
				fi
			done
			logger -p user.info -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG mounted over $GUII18N_N stock files"
		else
			logger -p user.warn -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG not available, using stock languages"
		fi
		;;
	*)
		logger -p user.warn -t "lmd[$$]" -- "Invalid gui_language '$GUII18N_LANG', using stock languages"
		;;
	esac

	unset GUII18N_DIR GUII18N_CFG GUII18N_RES GUII18N_SKIP GUII18N_MP GUII18N_LANG GUII18N_GUI
	unset GUII18N_N GUII18N_F GUII18N_CODE GUII18N_SRC
fi
