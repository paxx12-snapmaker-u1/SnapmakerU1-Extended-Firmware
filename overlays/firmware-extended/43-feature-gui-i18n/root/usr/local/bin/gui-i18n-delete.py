#!/usr/bin/env python3
# Deletes one uploaded touchscreen language. Input (--bundle) is JSON {"code": "cs-CZ"} sent by the firmware-config page.
# Only the two files of that code under the uploads directory are removed; built-in languages are never touched.
# The last line "DELETED <code>" (only on success) is read by the calling script.
import json, os, re, sys

DEST, MAXB = '/oem/printer_data/gui-i18n', 4096
CODE = re.compile(r'[a-z]{2}-[A-Z]{2}\Z')
args, bundle = sys.argv[1:], None
while args:
    a = args.pop(0)
    if a == '--bundle': bundle = args.pop(0)
    elif a == '--dest': DEST = args.pop(0)
    else: sys.exit('Unknown argument: ' + a)
if not bundle: sys.exit('Usage: gui-i18n-delete.py --bundle file.json')

def main():
    try:
        if os.path.islink(bundle) or os.path.getsize(bundle) > MAXB: raise ValueError('file too large or a symlink')
        with open(bundle, encoding='utf-8') as f: code = json.load(f)['code']
    except Exception as e:
        print('ERROR: invalid request (%s)' % e); return 1
    if not isinstance(code, str) or not CODE.match(code): print('ERROR: bad language code'); return 1
    files = [p for p in (os.path.join(DEST, 'locales', code + '.json'), os.path.join(DEST, 'text', 'exception_%s.json' % code)) if os.path.lexists(p)]
    if not files: print('ERROR: %s is not an uploaded language' % code); return 1
    for p in files: os.remove(p)
    print('OK %s removed' % code); print('DELETED ' + code); return 0
sys.exit(main())
