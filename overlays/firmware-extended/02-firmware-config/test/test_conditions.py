#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Checks firmware-config's `if` conditions, and the ones in overlays/. Needs PyYAML."""

import glob
import importlib.util
import json
import os
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, '../root/usr/local/bin/firmware-config.py')
OVERLAYS = os.path.join(HERE, '../../..')

spec = importlib.util.spec_from_file_location('firmware_config', SCRIPT)
fc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fc)  # the server only starts under __main__

logs = []
fc.log = logs.append
handler = object.__new__(fc.FirmwareConfigHandler)
handler._config_cache = {}

with tempfile.TemporaryDirectory() as tmp:
    fc.EXTENDED_CFG = os.path.join(tmp, 'extended2.cfg')
    broken = os.path.join(tmp, 'broken.cfg')
    with open(fc.EXTENDED_CFG, 'w') as f:
        f.write('[web]\nflag: true\ncount: 1\n')
    with open(broken, 'w') as f:
        f.write('no section header\n')

    def visible(text):
        del logs[:]
        return handler._visible('entry', yaml.safe_load(text))

    on = '{config: [web, flag], is: true}'
    off = '{config: [web, flag], not: true}'
    for cond, want in (
            ('"true"', True),
            ('"false"', False),
            (on, True),
            (off, False),
            ('{config: [web, count], is: 1}', True),
            ('{config: [web, missing], default: none, is: none}', True),
            ('{config: [web, missing], is: ""}', True),
            ('{config: [web, count], is: [0, 1]}', True),
            ('{config: [web, count], not: [0, 1]}', False),
            (f'{{config: [web, count], is: 1, file: {tmp}/none.cfg}}', False),
            (f'[{on}, "true"]', True),
            (f'[{on}, "false"]', False),
            (f'{{all: [{on}, {off}]}}', False),
            (f'{{any: [{off}, {{all: ["true", {on}]}}]}}', True),
            (f'{{any: [{off}, "false"]}}', False)):
        assert visible(f'if: {cond}') is want and not logs, (cond, logs)

    assert visible('label: no condition')
    for cond in (
            'null', '""', '1', '[]', '{}', '{all: []}', '{any: []}', '{any: "true"}',
            f'{{any: [{on}], all: [{on}]}}', f'{{any: [{on}], extra: 1}}', '{setting: web, is: true}',
            '{config: [web, flag]}', '{config: [web, flag], is: true, not: false}',
            '{is: true}', '{config: web, is: true}', '{config: [web], is: true}',
            '{config: [web, flag], is: null}', '{config: [web, flag], is: []}',
            '{config: [web, flag], is: [[true]]}', '{config: [web, flag], default: null, is: true}',
            '{config: [web, flag], is: true, file: null}',
            # nested or after the condition that decides the result
            '{any: ["true", {unknown: 1}]}', '{all: ["false", []]}', '["false", null]',
            # fails to evaluate
            f'{{any: [{{config: [web, flag], is: true, file: {broken}}}, "true"]}}'):
        assert not visible(f'if: {cond}') and logs, cond

    handler.functions = {'links': {
        'bad': {'if': {'config': 1}},
        'empty': None,
        'good': {'url': '/', 'icon': '', 'label': 'Good'},
    }}
    sent = []
    handler.send_json = sent.append
    handler.handle_get_links()
    assert [link['label'] for link in sent[0]] == ['Good'], sent

    # like the script, [DEFAULT] is not a section
    with open(broken, 'w') as f:
        f.write('[DEFAULT]\nkey: value\n')
    handler._config_cache = {}
    assert handler._config_value(broken, 'DEFAULT', 'key') is None
    assert handler._config_value(fc.EXTENDED_CFG, 'web', 'count') == '1'

    # a setting without get_cmd shows its default
    handler.functions = {'settings': {'web': {'items': {
        'no-get': {'label': 'No get_cmd', 'default': 'a', 'options': {}},
    }}}}
    del sent[:]
    handler.handle_get_settings()
    assert '"a"' in json.dumps(sent[0]), sent


def check_entries(node, path):
    if not isinstance(node, dict):
        return
    removed = {'if_cmd', 'if_config', 'condition'} & set(node)
    assert not removed, (path, removed)
    if 'if' in node:
        cond = node['if']
        fc.validate_condition({'all': cond} if isinstance(cond, list) else cond)
    for child in node.values():
        check_entries(child, path)


paths = glob.glob(os.path.join(OVERLAYS, '**/firmware-config/functions/*.y*ml'), recursive=True)
assert paths
for path in paths:
    with open(path) as f:
        check_entries(yaml.safe_load(f), path)

print('OK')
