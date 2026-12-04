# Show an extra language on the stock touchscreen GUI when
# `[components] gui_language` selects one (e.g. `pl-PL`).
#
# The stock GUI has a fixed, compiled-in list of languages, so an extra
# language takes the place of Turkish: its texts from
# /usr/local/share/gui-i18n are bind-mounted over the `tr-TR` files, and the
# user selects "Türkçe" in the printer's language menu. Nothing on disk
# changes; `stock` (or a reboot without the setting) restores the stock files.
#
# Adding a language only needs `locales/<code>.json` and, optionally,
# `text/exception_<code>.json` in /usr/local/share/gui-i18n, plus an option
# in the firmware-config settings.
#
# Ordered after `30-helixscreen.sh`; nothing is mounted while HelixScreen is
# the selected GUI.
if [ "$1" = start ]; then
	GUII18N_DIR=/usr/local/share/gui-i18n
	GUII18N_CFG=/oem/printer_data/config/extended/extended2.cfg
	GUII18N_RES=/home/lava/resource
	GUII18N_SLOT=tr-TR

	GUII18N_LANG=$(/usr/local/bin/extended-config.py get "$GUII18N_CFG" components gui_language stock 2>/dev/null)
	GUII18N_GUI=$(/usr/local/bin/extended-config.py get "$GUII18N_CFG" components gui snapmaker 2>/dev/null)

	guii18n_unbind() { ! grep -q " $1 " /proc/mounts || umount "$1" || umount -l "$1"; }

	# Always start from the stock files, so a changed language is picked up
	# on an lmd restart as well.
	guii18n_unbind "$GUII18N_RES/locales/$GUII18N_SLOT.json"
	guii18n_unbind "$GUII18N_RES/text/exception_$GUII18N_SLOT.json"

	case "$GUII18N_LANG" in
	stock | "") ;;
	[a-z][a-z]-[A-Z][A-Z])
		if [ "$GUII18N_GUI" = helixscreen ]; then
			:
		elif [ -f "$GUII18N_DIR/locales/$GUII18N_LANG.json" ]; then
			mount -o ro --bind "$GUII18N_DIR/locales/$GUII18N_LANG.json" "$GUII18N_RES/locales/$GUII18N_SLOT.json"
			if [ -f "$GUII18N_DIR/text/exception_$GUII18N_LANG.json" ]; then
				mount -o ro --bind "$GUII18N_DIR/text/exception_$GUII18N_LANG.json" "$GUII18N_RES/text/exception_$GUII18N_SLOT.json"
			fi
			logger -p user.info -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG shown in place of $GUII18N_SLOT"
		else
			logger -p user.warn -t "lmd[$$]" -- "Touchscreen language $GUII18N_LANG not available, using stock languages"
		fi
		;;
	*)
		logger -p user.warn -t "lmd[$$]" -- "Invalid gui_language '$GUII18N_LANG', using stock languages"
		;;
	esac

	unset GUII18N_DIR GUII18N_CFG GUII18N_RES GUII18N_SLOT GUII18N_LANG GUII18N_GUI
	unset -f guii18n_unbind
fi
