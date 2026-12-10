#!/bin/bash
# Test harness for 15-fix-mqtt-certs (Paxx issue #864).
#
# Runs the REAL patched /etc/init.d/S49mqtt-broker (no printer) inside a
# user+mount namespace (unshare --user --map-root-user --mount) with the
# printer paths bind-mounted onto a fake tree, and PATH shims standing in
# for `python` (ca_tool.py), `chown`, `logger`, `mosquitto_passwd` and
# `sync`. The host filesystem is left untouched: the namespace's mkdir/touch
# of the mount points (/oem, /home/lava, /etc/FULLVERSION, /etc/BASE_VERSION)
# is removed again by the trap below.
#
# Usage:
#   ./mqtt_certs_test.sh [path-to-patched-S49mqtt-broker]
# Default S49 path is the extracted stock rootfs copy:
#   tmp/extracted-2.1.2/rootfs/etc/init.d/S49mqtt-broker
# (run `make extract` first). Exits 0 only if every scenario passes.
#
# Scenarios:
#   1 stock-no-certs      stock version, no certs            -> date 20261110, certs created
#   2 extended-with-base  extended version + BASE_VERSION    -> date 20261110 (BASE preferred)
#   3 extended-no-base    extended version, no BASE_VERSION  -> date 20250101 (fallback)
#   4 empty-version       empty FULLVERSION                  -> date 20250101 (fallback)
#   5 fail-preserves      invalid certs + generation fails  -> old certs byte-identical, temp gone
#   6 valid-no-regen      certs already valid                -> no generate call at all
#   7 success-replaces    invalid certs + generation succeeds -> new certs, temp gone, stale temp cleaned

set -u
cd "$(dirname "$(realpath "$0")")/../../../.." || exit 1
REPO_ROOT="$PWD"

S49="${1:-$REPO_ROOT/tmp/extracted-2.1.2/rootfs/etc/init.d/S49mqtt-broker}"
[ -f "$S49" ] || { echo "FAIL: S49 file not found: $S49 (run 'make extract' first)"; exit 1; }

command -v unshare >/dev/null || { echo "FAIL: unshare not found"; exit 1; }

# The harness creates these mount points on the host (they are removed by
# the trap). Refuse to run if any of them already exists, so we never
# delete something we did not create.
for p in /oem /home/lava /etc/FULLVERSION /etc/BASE_VERSION; do
  [ -e "$p" ] && { echo "FAIL: $p already exists on this host, refusing to use it as a mount point"; exit 1; }
done
# The namespace creates these mount points on the host; remove them again
# no matter how the harness exits.
trap 'rmdir /oem /home/lava 2>/dev/null; rm -f /etc/FULLVERSION /etc/BASE_VERSION' EXIT

PASS=0
FAIL=0
check() { # check <name> <expected> <actual>
  if [ "$2" = "$3" ]; then PASS=$((PASS+1)); echo "  ok: $1";
  else FAIL=$((FAIL+1)); echo "  FAIL: $1 (expected '$2', got '$3')"; fi
}

run_scenario() {
  # run_scenario <name> <fullversion> <baseversion-or-EMPTY> <certs-state> <ca_tool_mode>
  # certs-state: empty | valid | invalid-key | invalid-key+stale-tmp
  local name="$1" fullversion="$2" baseversion="$3" certs_state="$4" mode="$5"
  echo "== $name =="
  local T; T=$(mktemp -d /tmp/mqtt-certs-test.XXXXXX)
  local CERTS="$T/fake/oem/printer_data/certs"
  local SHIM_LOG="$T/shim.log"
  mkdir -p "$T/fake/etc" "$CERTS" "$T/fake/home/lava/bin" "$T/fake/home/lava/printer_data/mqtt" "$T/shim"
  printf '%s' "$fullversion" > "$T/fake/etc/FULLVERSION"
  local have_base=0
  if [ "$baseversion" != "EMPTY" ]; then
    printf '%s' "$baseversion" > "$T/fake/etc/BASE_VERSION"; have_base=1
  fi
  : > "$T/fake/home/lava/bin/ca_tool.py"   # never executed; the `python` shim intercepts
  # Pre-existing certificates for this scenario.
  local before_sum=""
  case "$certs_state" in
    empty) ;;
    valid)
      for f in mqtt_ca.crt mqtt_ca.key mqtt_server.crt mqtt_server.key mqtt_cli0.crt mqtt_cli0.key; do
        printf 'OLD %s\n' "$f" > "$CERTS/$f"
      done
      ;;
    invalid-key|invalid-key+stale-tmp)
      for f in mqtt_ca.crt mqtt_ca.key mqtt_server.crt mqtt_server.key mqtt_cli0.crt mqtt_cli0.key; do
        printf 'OLD %s\n' "$f" > "$CERTS/$f"
      done
      : > "$CERTS/mqtt_server.key"   # empty key -> valid_key fails -> regeneration triggered
      ;;
  esac
  if [ "$certs_state" = "invalid-key+stale-tmp" ]; then
    mkdir -p "$CERTS/.mqtt-tmp.OLDSTALE"
    printf 'stale\n' > "$CERTS/.mqtt-tmp.OLDSTALE/junk.crt"
  fi
  before_sum=$(cd "$CERTS" && find . -type f | sort | xargs -r sha256sum 2>/dev/null | sha256sum | cut -d' ' -f1)

  # --- PATH shims ---
  cat > "$T/shim/python" <<'SHIM'
#!/bin/bash
# Stands in for `python /home/lava/bin/ca_tool.py ...`.
# validate <file> cert|key : exit 0 iff the file exists and is non-empty.
# generate <dir> <date> <days> <type> <name> : record the date; create the
#   two files unless CA_TOOL_MODE=fail, in which case exit 1.
echo "python $*" >> "$SHIM_LOG"
cmd="$2"
if [ "$cmd" = "validate" ]; then
  [ -s "$3" ] && exit 0 || exit 1
elif [ "$cmd" = "generate" ]; then
  outdir="$3"; date="$4"; days="$5"; type="$6"; name="$7"
  echo "GENERATE date=$date type=$type name=$name" >> "$SHIM_LOG"
  if [ "$CA_TOOL_MODE" = "fail" ]; then exit 1; fi
  printf 'CERT %s %s\n' "$name" "$date" > "$outdir/$name.crt"
  printf 'KEY %s\n' "$name" > "$outdir/$name.key"
  exit 0
fi
exit 1
SHIM
  cat > "$T/shim/chown" <<'SHIM'
#!/bin/bash
echo "chown $*" >> "$SHIM_LOG"
exit 0
SHIM
  cat > "$T/shim/logger" <<'SHIM'
#!/bin/bash
echo "logger $*" >> "$SHIM_LOG"
exit 0
SHIM
  cat > "$T/shim/mosquitto_passwd" <<'SHIM'
#!/bin/bash
# mosquitto_passwd -c -b <file> cli0 snapmaker
echo "mosquitto_passwd $*" >> "$SHIM_LOG"
while [ $# -gt 0 ]; do
  if [ "$1" = "-b" ]; then shift; printf 'cli0:sentinel\n' > "$1"; break; fi
  shift
done
exit 0
SHIM
  cat > "$T/shim/sync" <<'SHIM'
#!/bin/bash
exit 0
SHIM
  chmod +x "$T/shim"/*

  cp "$S49" "$T/S49mqtt-broker"
  chmod +x "$T/S49mqtt-broker"
  : > "$SHIM_LOG"

  # --- namespace runner: bind the fake tree onto the real printer paths ---
  cat > "$T/run-in-ns.sh" <<RUNNER
#!/bin/bash
set -u
T="$T"
mkdir -p /oem /home/lava
touch /etc/FULLVERSION
mount --bind "\$T/fake/oem" /oem
mount --bind "\$T/fake/home/lava" /home/lava
mount --bind "\$T/fake/etc/FULLVERSION" /etc/FULLVERSION
RUNNER
  if [ "$have_base" = "1" ]; then
    cat >> "$T/run-in-ns.sh" <<RUNNER
touch /etc/BASE_VERSION
mount --bind "\$T/fake/etc/BASE_VERSION" /etc/BASE_VERSION
RUNNER
  fi
  cat >> "$T/run-in-ns.sh" <<RUNNER
export PATH="\$T/shim:/usr/bin:/bin"
export SHIM_LOG="\$T/shim.log"
export CA_TOOL_MODE="$mode"
exec sh "\$T/S49mqtt-broker" start
RUNNER
  chmod +x "$T/run-in-ns.sh"

  # Run it; the mounts die with the namespace. The trap below removes the
  # mount points the namespace created on the host.
  unshare --user --map-root-user --mount bash "$T/run-in-ns.sh" > "$T/stdout.log" 2>&1
  local ns_status=$?

  # --- assertions (read from the fake tree + shim log) ---
  local after_sum; after_sum=$(cd "$CERTS" && find . -type f | sort | xargs -r sha256sum 2>/dev/null | sha256sum | cut -d' ' -f1)
  local gen_dates; gen_dates=$(grep -h '^GENERATE' "$SHIM_LOG" 2>/dev/null | sed 's/.*date=\([0-9]*\).*/\1/' | sort -u | tr '\n' ' ')
  local gen_count; gen_count=$(grep -c '^GENERATE' "$SHIM_LOG" 2>/dev/null || true)
  local tmp_left; tmp_left=$(find "$CERTS" -maxdepth 1 -name '.mqtt-tmp.*' | wc -l)
  local fail_logged; grep -q 'leaving existing certificates untouched' "$SHIM_LOG" 2>/dev/null && fail_logged=yes || fail_logged=no

  case "$name" in
    stock-no-certs)
      check "script ran (ns exit $ns_status)" 0 "$ns_status"
      check "date passed to ca_tool" "20261110 " "$gen_dates"
      check "three generate calls" 3 "$gen_count"
      for f in mqtt_ca.crt mqtt_ca.key mqtt_server.crt mqtt_server.key mqtt_cli0.crt mqtt_cli0.key; do
        check "created $f" 1 "$([ -f "$CERTS/$f" ] && echo 1 || echo 0)"
      done
      check "no temp dir left" 0 "$tmp_left"
      ;;
    extended-with-base)
      check "date passed to ca_tool (BASE_VERSION preferred)" "20261110 " "$gen_dates"
      check "three generate calls" 3 "$gen_count"
      check "no temp dir left" 0 "$tmp_left"
      ;;
    extended-no-base|empty-version)
      check "date passed to ca_tool (fallback)" "20250101 " "$gen_dates"
      check "three generate calls" 3 "$gen_count"
      check "no temp dir left" 0 "$tmp_left"
      ;;
    fail-preserves)
      check "generate attempted" 1 "$([ "$gen_count" -ge 1 ] && echo 1 || echo 0)"
      check "old certs byte-identical" "$before_sum" "$after_sum"
      check "failure logged" yes "$fail_logged"
      check "no temp dir left" 0 "$tmp_left"
      ;;
    valid-no-regen)
      check "no generate call" 0 "$gen_count"
      check "certs untouched" "$before_sum" "$after_sum"
      check "no temp dir left" 0 "$tmp_left"
      ;;
    success-replaces)
      check "date passed to ca_tool (fallback)" "20250101 " "$gen_dates"
      check "three generate calls" 3 "$gen_count"
      check "certs replaced (not the old bytes)" "changed" "$([ "$before_sum" = "$after_sum" ] && echo same || echo changed)"
      check "stale temp dir cleaned" 0 "$tmp_left"
      check "server key no longer empty" 1 "$([ -s "$CERTS/mqtt_server.key" ] && echo 1 || echo 0)"
      ;;
  esac

  # Remove the mount points the namespace created on the host (they are
  # empty dirs / empty files we created; the pre-run check above guarantees
  # none of them existed before this harness ran).
  rmdir /oem /home/lava 2>/dev/null
  rm -f /etc/FULLVERSION /etc/BASE_VERSION
  rm -rf "$T"
}

run_scenario stock-no-certs       "2.1.2.159_20261110113009" "EMPTY"                    empty                success
run_scenario extended-with-base  "2.0.0-paxx12-24"          "2.1.2.159_20261110113009" empty                success
run_scenario extended-no-base    "2.0.0-paxx12-24"          "EMPTY"                    empty                success
run_scenario empty-version       ""                         "EMPTY"                    empty                success
run_scenario fail-preserves      "2.0.0-paxx12-24"          "EMPTY"                    invalid-key          fail
run_scenario valid-no-regen      "2.1.2.159_20261110113009" "EMPTY"                    valid                success
run_scenario success-replaces    "2.0.0-paxx12-24"          "EMPTY"                    invalid-key+stale-tmp success

echo
echo "PASS: $PASS  FAIL: $FAIL"
[ "$FAIL" = 0 ] && exit 0 || exit 1
