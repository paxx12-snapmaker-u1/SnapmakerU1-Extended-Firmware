# SPDX-License-Identifier: GPL-3.0-or-later
# Joins Arabic letters before the touchscreen UI draws them.
# The stock UI does not join Arabic letters. It draws joined forms (Unicode presentation forms U+FB50-U+FEFF)
# from right to left when they are in the Hebrew (he-IL) files. The text stays in logical order.
import unicodedata

FORMS, LAM_ALEF = {}, {}
for cp in [*range(0xFB50, 0xFDFF), *range(0xFE70, 0xFEFD)]:
    d = unicodedata.decomposition(chr(cp)).split()
    if not d or d[0] not in ('<isolated>', '<final>', '<initial>', '<medial>'):
        continue
    base = tuple(chr(int(x, 16)) for x in d[1:])
    if len(base) == 1:
        FORMS.setdefault(base[0], {})[d[0][1:-1]] = chr(cp)
    elif len(base) == 2 and base[0] == '\u0644' and base[1] in '\u0622\u0623\u0625\u0627':
        LAM_ALEF.setdefault(base, {})[d[0][1:-1]] = chr(cp)

JOINER = ('\u0640', '\u200d')  # tatweel, zero width joiner


def _joins_prev(c):
    return c in JOINER or bool(FORMS.get(c, {}).keys() & {'final', 'medial'})


def _joins_next(c):
    return c in JOINER or bool(FORMS.get(c, {}).keys() & {'initial', 'medial'})


def shape(text):
    out = list(text)
    base = [i for i, c in enumerate(text) if unicodedata.category(c) != 'Mn']  # marks do not break joining
    k = 0
    while k < len(base):
        i = base[k]
        c = text[i]
        prev = text[base[k - 1]] if k else ''
        nxt = text[base[k + 1]] if k + 1 < len(base) else ''
        before = bool(prev) and _joins_next(prev) and _joins_prev(c)
        if (c, nxt) in LAM_ALEF:
            out[i] = LAM_ALEF[(c, nxt)]['final' if before else 'isolated']
            out[base[k + 1]] = ''
            k += 2
            continue
        after = bool(nxt) and _joins_next(c) and _joins_prev(nxt)
        kind = 'medial' if before and after else 'final' if before else 'initial' if after else 'isolated'
        if c in FORMS:
            out[i] = FORMS[c].get(kind, c)
        k += 1
    return ''.join(out)


def shape_tree(node):
    """Shapes every text of a language file; "_meta" and "language_name" (shown on the web page) stay as they are."""
    if isinstance(node, dict):
        return {k: v if k in ('_meta', 'language_name') else shape_tree(v) for k, v in node.items()}
    if isinstance(node, list):
        return [shape_tree(v) for v in node]
    return shape(node) if isinstance(node, str) else node
