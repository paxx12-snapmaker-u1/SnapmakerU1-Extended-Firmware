#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

set -eu

OVERLAY_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
TEST_DIR="$(mktemp -d "${TMPDIR:-/tmp}/multiace-config-test.XXXXXX")"
trap 'rm -rf "$TEST_DIR"' EXIT

CONFIG_FILE="$TEST_DIR/ace.cfg"
cat > "$CONFIG_FILE" <<'EOF'
[ace]
ace_device_count: 2

[gcode_macro ACEH__Update_Check]
description: Check GitHub for a newer multiACE release (no install)
gcode:
  ACE_UPDATE_CHECK

[gcode_macro ACEH__Update_Apply]
description: Download + install the latest multiACE release
gcode:
  ACE_UPDATE_APPLY

[gcode_macro ACEG__Status]
description: Show active ACE, detected devices, and head mapping
gcode:
  ACE_HEAD_STATUS

[gcode_macro INNER_RESUME]
description: Resume the actual running print
gcode:
  RESUME
EOF

# common.sh only defines helpers when sourced. Override the firmware path with
# the temporary fixture before invoking the PAXX sanitizer.
MULTIACE_PRINTER_DATA="$TEST_DIR/printer_data"
MULTIACE_CONFIG_DIR="$MULTIACE_PRINTER_DATA/config"
MULTIACE_APP_DIR="$TEST_DIR/apps/multiace/latest"
MULTIACE_MANAGED_MARKER="$MULTIACE_CONFIG_DIR/extended/multiace/.multiace-managed"
. "$OVERLAY_DIR/root/usr/local/share/multiace/common.sh"

if [ "$MULTIACE_CONFIG_DIR" != "$TEST_DIR/printer_data/config" ]; then
    echo "MULTIACE_CONFIG_DIR must remain the printer config directory" >&2
    exit 1
fi
if [ "$MULTIACE_STATE_DIR" != "$MULTIACE_CONFIG_DIR/extended/multiace" ]; then
    echo "multiACE state directory does not follow the shared config contract" >&2
    exit 1
fi
multiace_export_environment
[ "$MULTIACE_MANAGED" = "1" ]
[ "$MULTIACE_MANAGED_MARKER" = "$TEST_DIR/printer_data/config/extended/multiace/.multiace-managed" ]
[ "$MULTIACE_APP_DIR" = "$TEST_DIR/apps/multiace/latest" ]
[ "$MULTIACE_CONFIG_DIR" = "$TEST_DIR/printer_data/config" ]
[ "$MULTIACE_PRINTER_DATA" = "$TEST_DIR/printer_data" ]

MULTIACE_CONFIG_FILE="$CONFIG_FILE"
multiace_sanitize_provider_config

if grep -q 'ACEH__Update_' "$CONFIG_FILE"; then
    echo "update wrapper macros were not removed" >&2
    exit 1
fi
grep -q '^ace_device_count: 2$' "$CONFIG_FILE"
grep -q '^\[gcode_macro ACEG__Status\]$' "$CONFIG_FILE"
grep -q '^\[gcode_macro INNER_RESUME\]$' "$CONFIG_FILE"

# The managed provider archive omits its standalone save_variables section;
# PAXX supplies the persistent location without overwriting an existing one.
multiace_ensure_save_variables
grep -Fqx "filename: $MULTIACE_STATE_DIR/ace_vars.cfg" "$CONFIG_FILE"

cp "$CONFIG_FILE" "$TEST_DIR/first.cfg"
multiace_sanitize_provider_config
multiace_ensure_save_variables
cmp -s "$CONFIG_FILE" "$TEST_DIR/first.cfg"

# Existing user config remains untouched when the current managed archive
# does not ship the provider's merger, then refreshes atomically once present.
MULTIACE_APP_ROOT="$TEST_DIR/app"
MULTIACE_CONFIG_FILE="$CONFIG_FILE"
TEST_BIN="$TEST_DIR/bin"
mkdir -p "$TEST_BIN" "$MULTIACE_APP_ROOT/config/extended" \
    "$MULTIACE_APP_ROOT/tools" "$MULTIACE_STATE_DIR"
printf '%s\n' '1.99.1' > "$MULTIACE_APP_ROOT/VERSION"
cat > "$MULTIACE_APP_ROOT/config/extended/ace.cfg" <<'EOF'
[ace]
new_default_option: true
EOF
rm -f "$MULTIACE_CONFIG_TEMPLATE_VERSION" \
    "$MULTIACE_CONFIG_MERGE_WARNING_VERSION"
cp "$CONFIG_FILE" "$TEST_DIR/before-merge.cfg"
if ! multiace_merge_config 2>"$TEST_DIR/missing-merge-helper.log"; then
    echo "missing optional provider merge helper should not break activation" >&2
    exit 1
fi
cmp -s "$CONFIG_FILE" "$TEST_DIR/before-merge.cfg"
grep -Fqx '1.99.1' "$MULTIACE_CONFIG_MERGE_WARNING_VERSION"

cat > "$TEST_BIN/python3" <<'EOF'
#!/bin/sh
helper="$1"
shift
exec "$helper" "$@"
EOF
chmod +x "$TEST_BIN/python3"
cat > "$MULTIACE_APP_ROOT/tools/merge_ace_cfg.py" <<'EOF'
#!/bin/sh
[ "$#" -eq 3 ] || exit 2
grep -Fq 'new_default_option: true' "$2" || exit 3
{
    cat "$1"
    printf '\n# refreshed with the package template\n'
} > "$3"
EOF
chmod +x "$MULTIACE_APP_ROOT/tools/merge_ace_cfg.py"
PATH="$TEST_BIN:$PATH"
export PATH
multiace_merge_config
grep -q '^ace_device_count: 2$' "$CONFIG_FILE"
grep -Fq '# refreshed with the package template' "$CONFIG_FILE"
grep -Fqx '1.99.1' "$MULTIACE_CONFIG_TEMPLATE_VERSION"
[ ! -e "$MULTIACE_CONFIG_MERGE_WARNING_VERSION" ]

# A failed merge must leave the user's original file intact and avoid marking
# that template version as applied.
rm -f "$MULTIACE_CONFIG_TEMPLATE_VERSION"
cp "$CONFIG_FILE" "$TEST_DIR/before-failed-merge.cfg"
cat > "$MULTIACE_APP_ROOT/tools/merge_ace_cfg.py" <<'EOF'
#!/bin/sh
exit 1
EOF
chmod +x "$MULTIACE_APP_ROOT/tools/merge_ace_cfg.py"
if multiace_merge_config 2>"$TEST_DIR/failed-merge.log"; then
    echo "failed provider config merge should fail" >&2
    exit 1
fi
cmp -s "$CONFIG_FILE" "$TEST_DIR/before-failed-merge.cfg"
[ ! -e "$MULTIACE_CONFIG_TEMPLATE_VERSION" ]
for temporary in "$CONFIG_FILE".multiace.*; do
    if [ -e "$temporary" ]; then
        echo "failed config merge left temporary file $temporary" >&2
        exit 1
    fi
done

# Keep the printer-specific USB permission fix persistent and only match the
# adapters supported upstream (CH340 and the four-port CH9104).
UDEV_RULE="$OVERLAY_DIR/root/etc/udev/rules.d/99-multiace-serial.rules"
grep -Fqx 'SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="7523", GROUP="lava", MODE="0660"' \
    "$UDEV_RULE"
grep -Fqx 'SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="55d5", GROUP="lava", MODE="0660"' \
    "$UDEV_RULE"

# Selecting the managed component must update an older installed package to
# the pin in the firmware rather than treating download as an upgrade.
SETTINGS_FILE="$OVERLAY_DIR/root/usr/local/share/firmware-config/functions/27_settings_multiace.yaml"
grep -Fq '/usr/local/bin/extended-pkg multiace needs_upgrade' "$SETTINGS_FILE"
grep -Fq '/usr/local/bin/extended-pkg multiace upgrade' "$SETTINGS_FILE"

# Show the multiACE page in Firmware Config's Quick Links only while the
# PAXX-managed multiACE component is selected.
LINKS_FILE="$OVERLAY_DIR/root/usr/local/share/firmware-config/functions/11_links_multiace.yaml"
grep -Fq 'url: /multiace/' "$LINKS_FILE"
grep -Fq 'setting: ace' "$LINKS_FILE"
grep -Fq 'value: multiace' "$LINKS_FILE"

# Keep the package pin on the provider's published release and validate the
# extra files required by the current managed payload.
PACKAGE_FILE="$OVERLAY_DIR/root/usr/local/share/extended-pkg/multiace"
grep -Fqx 'PKG_VERSION="1.99.1"' "$PACKAGE_FILE"
grep -Fqx 'PKG_URL="https://github.com/decay71/multiACE/releases/download/v1.99.1/multiace-managed-1.99.1.tar.gz"' "$PACKAGE_FILE"
grep -Fqx 'PKG_SHA256="c364fd362e1533f04a999ab30175ea2be75c6f754d6b29697973b749457142f5"' "$PACKAGE_FILE"
grep -Fq 'klipper/extras/ace_gen1_tunnel.py' "$PACKAGE_FILE"
grep -Fq 'klipper/extras/ace_bus_v2.py' "$PACKAGE_FILE"
grep -Fq 'tools/post_process_virtual_toolheads.py' "$PACKAGE_FILE"
grep -Fq 'requirements.txt" || return 1' "$PACKAGE_FILE"
grep -Fq "'import fastapi, uvicorn, httpx, pydantic, websockets, multipart, serial' || return 1" "$PACKAGE_FILE"
! grep -Fq 'v1.11b-test' "$PACKAGE_FILE"

# Config refresh is delegated to the provider helper when a managed release
# ships it; PAXX does not carry a second copy of the merge implementation.
COMMON_FILE="$OVERLAY_DIR/root/usr/local/share/multiace/common.sh"
grep -Fq 'tools/merge_ace_cfg.py' "$COMMON_FILE"
grep -Fq 'if ! multiace_merge_config; then' "$COMMON_FILE"
grep -Fq 'ace_gen1_tunnel.py' "$COMMON_FILE"
grep -Fq 'ace_bus_v2.py' "$COMMON_FILE"
DOCS_FILE="$OVERLAY_DIR/../../../../docs/multiace.md"
grep -Fq 'v1.99.1' "$DOCS_FILE"
grep -Fq 'ships `tools/merge_ace_cfg.py`' "$DOCS_FILE"
! grep -Fq 'v1.11b-test' "$DOCS_FILE"

echo "multiACE managed config sanitizer test passed"
