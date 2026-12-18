# System utils

Small command-line tools the extended firmware adds to `/usr/local/bin`,
installed by the scripts in `scripts/` (run by `create_firmware.sh` in
overlay order). Each script downloads its tool with a pinned SHA-256
(`scripts/helpers/cache_file.sh`) and installs only the binary — no
package manager runs on the printer.

## rsync — `scripts/rsync_install.sh`

Installs rsync 3.2.7 to `/usr/local/bin/rsync`, **built from source** for
aarch64 against the OpenSSL 3 the firmware ships. See
`docs/design/rsync_openssl.md` for the full story.

The short version: the previously shipped prebuilt CentOS 8 binary was
compiled against OpenSSL 1.1 (`libcrypto.so.1.1`, `OPENSSL_1_1_0`) while
the firmware ships OpenSSL 3.2.1 (`libcrypto.so.3`), so rsync could not
start at all (#632). Building from the upstream source tarball with the
repo's aarch64 cross compiler and the build image's arm64 OpenSSL 3
development files (`libssl-dev:arm64`) fixes the linkage, and the script
refuses to install a binary that does not link `libcrypto.so.3`.

Build requirements (all already in `.github/dev/Dockerfile`):

- `gcc-aarch64-linux-gnu` (cross compiler)
- `libssl-dev:arm64` (arm64 OpenSSL 3 headers + `libcrypto.so`)

Optional libraries the firmware does not ship (xxhash, zstd, lz4, ACLs,
xattrs) are explicitly disabled at configure time, so the build can never
silently pick one up from the build host.

Test: `test/test_rsync.sh <stock-rootfs-dir> <rsync-binary>
[old-rsync-binary]` — checks the linkage against the stock rootfs
libraries, runs the binary under `qemu-aarch64` with the stock rootfs as
sysroot, and does a functional `--checksum` sync. With the old binary it
also runs the negative control: the old binary must fail with the #632
`libcrypto.so.1.1` error in the same harness.

## curl — `scripts/curl_install.sh`

Installs a statically-linked curl binary to `/usr/local/bin/curl`
(from the `stunnel/static-curl` releases, pinned SHA-256). Static, so it
has no OpenSSL linkage problem of its own.

## timelapse recovery — `scripts/fix_timelapse_install.sh`

Installs the timelapse recovery tool (`fix_timelapse.py`, from
`horzadome/snapmaker-u1-timelapse-recovery`) to `/usr/local/bin/fix_timelapse`.
