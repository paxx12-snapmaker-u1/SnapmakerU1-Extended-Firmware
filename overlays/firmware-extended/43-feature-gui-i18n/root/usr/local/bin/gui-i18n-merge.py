#!/usr/bin/env python3
# Fills an uploaded language file from the stock English file of the running firmware:
#   gui-i18n-merge.py <stock en-GB file> <uploaded file> <output file>
# A text that the upload does not have (added by a firmware update), or that no longer matches the stock
# text in type or in the number of # and %, is taken from English.
import json, os, sys


def merge(stock, user):
    if isinstance(stock, dict):
        user = user if isinstance(user, dict) else {}
        return {k: v if k == '_meta' else merge(v, user.get(k)) for k, v in stock.items()}
    if isinstance(stock, list):
        user = user if isinstance(user, list) else []
        return [merge(v, user[i] if i < len(user) else None) for i, v in enumerate(stock)]
    if type(user) is not type(stock):
        return stock
    if isinstance(stock, str) and (user.count('#') != stock.count('#') or user.count('%') != stock.count('%')):
        return stock
    return user


def main(stock, user, out):
    data = []
    for path in (stock, user):
        with open(path, encoding='utf-8') as f:
            data.append(json.load(f))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(merge(*data), f, ensure_ascii=False)
    os.chmod(out + '.tmp', 0o644)
    os.replace(out + '.tmp', out)


main(*sys.argv[1:4])
