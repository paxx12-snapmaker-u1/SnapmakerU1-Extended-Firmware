# 17-feature-sudo-shim tests

`sudo_shim_test.py` is a stdlib-only behavioural harness for the sudo
shim (issue #783). It compiles the real `src/sudo-shim.c` natively and
drives it through the invocations that matter — no printer needed.
The power targets are fake recorder scripts (compile-time overrides
`SUDO_SHIM_REBOOT` / `SUDO_SHIM_POWEROFF` / `SUDO_SHIM_HALT`), so no
case can reboot the machine running the harness.

Run it:

```bash
# Patched shim: 9 positive + 23 negative cases
python3 sudo_shim_test.py --mode patched
# -> 32 passed, 0 failed

# Stock (negative control): the exact Moonraker invocations fail with
# FileNotFoundError when no sudo exists, reproducing the reported
# moonraker.log failure; also asserts the stock rootfs has no
# /usr/bin/sudo and no /usr/bin/systemctl
python3 sudo_shim_test.py --mode stock --rootfs /path/to/stock/rootfs
# -> 4 passed, 0 failed
```

Exit code 0 means every case behaved as expected for that mode.

The harness only covers the shim's argv dispatch. Two properties are
verified outside it (see the Pass 1 record): the build script installs
`/usr/bin/sudo` with mode 4755 root:root, and the setuid-elevation
mechanism itself is the same one the stock rootfs already relies on
(`/bin/busybox` is mode 4755 root:root). Setuid elevation cannot be
exercised in a sandboxed build VM that sets "no new privileges"
(the VM's own `/usr/bin/sudo` refuses for exactly that reason).
