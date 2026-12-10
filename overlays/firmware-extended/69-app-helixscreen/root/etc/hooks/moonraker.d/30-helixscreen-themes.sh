# Repair HelixScreen config permissions before Moonraker scans `config`.
#
# HelixScreen runs as root and creates `extended/helixscreen/themes` (and
# other files under that tree) with mode 750/640 under a root umask of 027;
# Moonraker runs as `lava`, so its recursive inotify scan of the `config`
# root aborts on `os.listdir()` with PermissionError and logs
# "Failed to scan inotify root node 'config'" (#860, #716). S61moonraker
# starts before S90lmd, so the lmd hook's repair would be too late for the
# scan that fails — fix the tree here, immediately before Moonraker starts,
# on every start.
#
# Unconditional on the GUI selection: the directory stays under
# `config/extended` (and keeps being scanned) even after switching back to
# the stock UI, so a bad mode left behind would keep breaking the scan.
# Scoped to the helixscreen tree only; nothing else under `config` is
# touched. No-ops when HelixScreen was never selected (no directory yet).
if [ "$1" = start ]; then
	HELIX_CFG_DIR=/oem/printer_data/config/extended/helixscreen
	if [ -d "$HELIX_CFG_DIR" ]; then
		chown -R lava:lava "$HELIX_CFG_DIR"
		find "$HELIX_CFG_DIR" -type d -exec chmod 755 {} \;
		find "$HELIX_CFG_DIR" -type f -exec chmod 644 {} \;
	fi
	unset HELIX_CFG_DIR
fi
