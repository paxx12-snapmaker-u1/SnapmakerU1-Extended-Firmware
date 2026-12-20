#!/bin/bash
# Touchscreen language status: selected language, its source, whether files and fonts are mounted, which languages are installed.
CFG=/oem/printer_data/config/extended/extended2.cfg
B=/usr/local/share/gui-i18n; U=/oem/printer_data/gui-i18n; R=/home/lava/resource
L=$(/usr/local/bin/extended-config.py get "$CFG" components gui_language stock 2>/dev/null)
mounted() { grep -q " $1 " /proc/mounts && echo yes || echo no; }
name() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1],encoding="utf-8")).get("language_name","?"))' "$1" 2>/dev/null || echo "?"; }
echo "Selected touchscreen language: $L"
if [ "$L" = stock ]; then echo "Source: stock (English file is the original)"
elif [ -f "$B/locales/$L.json" ]; then echo "Source: built-in (firmware image), name: $(name "$B/locales/$L.json")"
elif [ -f "$U/locales/$L.json" ]; then echo "Source: uploaded ($U), name: $(name "$U/locales/$L.json")"
else echo "Source: NOT AVAILABLE - the touchscreen uses stock languages"; fi
case "$L" in ar-*) S=he-IL; SLOT=Hebrew ;; *) S=en-GB; SLOT=English ;; esac
echo "Language files mounted over $SLOT: UI $(mounted $R/locales/$S.json), errors $(mounted $R/text/exception_$S.json)"
if [ -d "$B/fonts/$L" ]; then echo "Fonts for $L in image: $(ls "$B/fonts/$L" | tr '\n' ' ')"; else echo "Fonts for $L: none (stock Roboto)"; fi
echo "Fonts mounted: Roboto-Medium $(mounted $R/font/Roboto-Medium.ttf), Roboto-Bold $(mounted $R/font/Roboto-Bold.ttf)"
echo; echo "Built-in languages:"
for f in "$B"/locales/*.json; do [ -f "$f" ] && echo "  $(basename "$f" .json)  $(name "$f")"; done
echo "Uploaded languages:"
n=0; for f in "$U"/locales/*.json; do [ -f "$f" ] && { echo "  $(basename "$f" .json)  $(name "$f")"; n=1; }; done; [ $n = 0 ] && echo "  (none)"
echo; echo "Remote screen preview: $( /usr/local/bin/extended-config.py get "$CFG" web remote_screen false 2>/dev/null) (setting Remote Screen)"
