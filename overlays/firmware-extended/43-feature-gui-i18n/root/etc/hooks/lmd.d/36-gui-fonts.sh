# SPDX-License-Identifier: GPL-3.0-or-later
#
# Optional fonts for a touchscreen language: when `[components] gui_language` has a directory
# /usr/local/share/gui-i18n/fonts/<code>/, its Roboto-Medium.ttf and Roboto-Bold.ttf are bind-mounted
# read-only over the stock fonts in /home/lava/resource/font (needed for glyphs Roboto lacks, e.g. Romanian Ț/ț).
# Same method as 35-gui-i18n.sh: nothing on disk changes, `stock` removes the mounts at the next `lmd` start.
# This file is sourced by `S90lmd`, so it must never `exit`.
if [ "$1" = start ]; then
	GUIFONT_DIR=/usr/local/share/gui-i18n/fonts
	GUIFONT_DST=/home/lava/resource/font
	for GUIFONT_N in Roboto-Medium.ttf Roboto-Bold.ttf; do
		while grep -q " $GUIFONT_DST/$GUIFONT_N " /proc/mounts; do
			umount "$GUIFONT_DST/$GUIFONT_N" 2>/dev/null || umount -l "$GUIFONT_DST/$GUIFONT_N" 2>/dev/null || break
		done
	done
	GUIFONT_LANG=$(/usr/local/bin/extended-config.py get /oem/printer_data/config/extended/extended2.cfg components gui_language stock 2>/dev/null)
	if expr "$GUIFONT_LANG" : '[a-z][a-z]-[A-Z][A-Z]$' >/dev/null && [ -d "$GUIFONT_DIR/$GUIFONT_LANG" ]; then
		for GUIFONT_N in Roboto-Medium.ttf Roboto-Bold.ttf; do
			if [ -f "$GUIFONT_DIR/$GUIFONT_LANG/$GUIFONT_N" ] && mount -o ro --bind "$GUIFONT_DIR/$GUIFONT_LANG/$GUIFONT_N" "$GUIFONT_DST/$GUIFONT_N"; then
				logger -p user.info -t "lmd[$$]" -- "Touchscreen font $GUIFONT_N for $GUIFONT_LANG mounted"
			else
				logger -p user.warn -t "lmd[$$]" -- "Touchscreen font $GUIFONT_N for $GUIFONT_LANG not mounted, using stock font"
			fi
		done
	fi
	unset GUIFONT_DIR GUIFONT_DST GUIFONT_N GUIFONT_LANG
fi
