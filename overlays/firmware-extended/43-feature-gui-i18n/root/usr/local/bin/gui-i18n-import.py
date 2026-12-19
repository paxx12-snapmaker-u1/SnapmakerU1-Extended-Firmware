#!/usr/bin/env python3
# Imports a touchscreen language uploaded from the firmware-config page.
# The input file (--bundle) is JSON {"code": "cs-CZ", "ui": {...}, "err": {...}} built in the browser
# from two user files: locales/<code>.json (ui) and text/exception_<code>.json (err).
# Sprawdzenia: kod xx-XX, obiekty JSON, te same klucze/typy co stockowy de-DE (nie podmontowany),
# the same number of # and % in every text, 1 MB limit per file. Atomic write to <dest>.
# The last line "IMPORTED <code>" (only on success) is read by the calling script.
import json, os, re, sys, tempfile

DEST, REF, MAXB = '/oem/printer_data/gui-i18n', '/home/lava/resource', 1_000_000
CODE = re.compile(r'[a-z]{2}-[A-Z]{2}$')
args, bundle = sys.argv[1:], None
while args:
    a = args.pop(0)
    if a == '--bundle': bundle = args.pop(0)
    elif a == '--dest': DEST = args.pop(0)
    elif a == '--ref': REF = args.pop(0)
    else: sys.exit('Nieznany argument: ' + a)
if not bundle: sys.exit('Usage: gui-i18n-import.py --bundle file.json')

def flat(o, p=''):
    if isinstance(o, dict):
        for k, v in o.items(): yield from flat(v, p + '/' + k)
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from flat(v, '%s[%d]' % (p, i))
    else: yield p, o

def ref(rel):
    with open(os.path.join(REF, rel), encoding='utf-8') as f: return dict(flat(json.load(f)))

def compare(r, g):
    e = ['brak klucza ' + k for k in r if k not in g] + ['nadmiarowy klucz ' + k for k in g if k not in r]
    for k, v in r.items():
        if k in g:
            if type(g[k]) is not type(v): e.append('inny typ: ' + k)
            elif isinstance(v, str) and (v.count('#') != g[k].count('#') or v.count('%') != g[k].count('%')): e.append('inna liczba # lub %: ' + k)
    return e

def main():
    if os.path.islink(bundle) or os.path.getsize(bundle) > 2 * MAXB + 4096: print('ERROR: file too large or a symlink'); return 1
    try:
        with open(bundle, encoding='utf-8') as f: b = json.load(f)
        code, ui, err = b['code'], b['ui'], b['err']
    except Exception as e:
        print('ERROR: invalid bundle (%s)' % e); return 1
    if not isinstance(code, str) or not CODE.match(code): print('ERROR: bad language code (pattern xx-XX required, e.g. cs-CZ)'); return 1
    if not isinstance(ui, dict) or not isinstance(err, dict): print('ERROR: files must be JSON objects'); return 1
    if not isinstance(ui.get('language_name'), str) or not ui['language_name'].strip(): print('ERROR: missing "language_name" in the UI file'); return 1
    errs = ['ekran: ' + e for e in compare(ref('locales/de-DE.json'), dict(flat(ui)))] + \
           ['errors: ' + e for e in compare(ref('text/exception_de-DE.json'), dict(flat(err)))]
    if errs: print('ERROR %s: %d problems, e.g. %s' % (code, len(errs), '; '.join(errs[:4]))); return 1
    for rel, obj in (('locales/%s.json' % code, ui), ('text/exception_%s.json' % code, err)):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        if len(data) > MAXB: print('ERROR: %s is larger than 1 MB' % rel); return 1
        dst = os.path.join(DEST, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(dst)); os.close(fd)
        with open(tmp, 'wb') as d: d.write(data)
        os.chmod(tmp, 0o644); os.replace(tmp, dst)
    print('OK %s (%s)' % (code, ui['language_name'])); print('IMPORTED ' + code); return 0
sys.exit(main())
