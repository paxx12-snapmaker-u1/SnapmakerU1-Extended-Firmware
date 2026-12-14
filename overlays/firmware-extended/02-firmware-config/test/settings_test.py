#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Validate Firmware Config YAML and the standard `extended` settings API."""

import importlib.util
import json
import shutil
import tempfile
from pathlib import Path

try:
    import yaml
except ImportError:
    print("SKIP Firmware Config settings: PyYAML not installed")
    raise SystemExit(0)

REPO = Path(__file__).resolve().parents[4]
FUNCTIONS_SOURCE = REPO / "overlays" / "firmware-extended"
FIRMWARE_CONFIG = (
    REPO
    / "overlays/firmware-extended/02-firmware-config/root/usr/local/bin/firmware-config.py"
)


def load_module():
    spec = importlib.util.spec_from_file_location("firmware_config", FIRMWARE_CONFIG)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_yaml_syntax():
    files = sorted(
        path
        for path in REPO.glob("overlays/**/root/usr/local/share/firmware-config/functions/*.yaml")
    )
    assert files, "no Firmware Config YAML files found"
    for path in files:
        with path.open() as stream:
            yaml.safe_load(stream)
    print(f"PASS YAML syntax: {len(files)} files")


def build_extended_functions(module):
    source_files = sorted(
        FUNCTIONS_SOURCE.glob("*/root/usr/local/share/firmware-config/functions/*.yaml")
    )
    assert source_files, "no standard extended Firmware Config YAML files found"

    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory)
        names = [path.name for path in source_files]
        assert len(names) == len(set(names)), "standard extended YAML filenames collide"
        for path in source_files:
            shutil.copy2(path, target / path.name)
        return module.load_functions_from_dir(target)


def api_settings(module, functions):
    response = {}
    handler = module.FirmwareConfigHandler.__new__(module.FirmwareConfigHandler)
    handler.functions = functions
    handler._check_condition = lambda _condition: True
    handler.send_json = lambda data: response.update(data=data)
    original_run = module.subprocess.run

    class FailedCommand:
        returncode = 1
        stdout = ""

    module.subprocess.run = lambda *args, **kwargs: FailedCommand()
    try:
        handler.handle_get_settings()
    finally:
        module.subprocess.run = original_run
    assert "data" in response, "settings API did not produce a response"
    return response["data"]


def labels(api, group):
    return [item["label"] for item in api[group]["items"]]


def check_taxonomy(api):
    assert labels(api, "snapmaker_components") == [
        "Filament Detection",
        "Heated Bed Type",
        "Filament Feeders",
        "Touchscreen GUI (Experimental)",
    ]
    assert labels(api, "integrations") == [
        "Firmware Upgrade",
        "AFC Lite via Fluidd/Mainsail",
        "Spoolman Integration",
        "Spoolman Tag Storage",
        "PandaBreath / DragonBreath Chamber Heater",
    ]
    assert labels(api, "tweaks") == [
        "Max Speed",
        "TMC AutoTune",
        "TMC Reduced Current",
        "RFID Reader Power (Slots 3 and 4)",
    ]
    assert labels(api, "remote_access") == [
        "SSH Access",
        "Web Authentication (Experimental)",
        "VPN Provider (Experimental)",
        "Cloud Access (Experimental)",
    ]
    assert labels(api, "monitoring_debugging") == ["Klipper Metrics Exporter"]
    print("PASS standard extended settings API taxonomy and order")


def main():
    check_yaml_syntax()
    module = load_module()
    functions = build_extended_functions(module)
    check_taxonomy(api_settings(module, functions))


if __name__ == "__main__":
    main()
