---
title: rsync and OpenSSL
---

# rsync and OpenSSL

Why the extended firmware builds rsync from source instead of shipping
a prebuilt binary, and what the build must keep true.

## Where it lives

- Installer: `overlays/firmware-extended/01-system-utils/scripts/rsync_install.sh`
  (builds rsync 3.2.7 from the upstream source tarball, installs the
  binary to `/usr/local/bin/rsync`).
- Overlay notes: `overlays/firmware-extended/01-system-utils/README.md`.
- Test: `overlays/firmware-extended/01-system-utils/test/test_rsync.sh`
  (linkage checks against the stock rootfs + `qemu-aarch64` run, no
  printer needed).

## The bug (#632)

The firmware ships OpenSSL 3.2.1. Its rootfs has `libcrypto.so.3` only —
there is no `libcrypto.so.1.1` anywhere in the stock rootfs (verified by
extracting stock firmware `U1_2.1.2.159` with
`scripts/extract_squashfs.sh`).

The rsync binary the overlay used to install came from the prebuilt
CentOS 8 aarch64 tarball on `download.samba.org`
(`rsync-3.2.7.tar.gz`, SHA-256
`2b8f21d006aaf94648bcc608717997cd34f27ba7f4b549f45d1a1dae63b78daa`).
CentOS 8 ships OpenSSL 1.1, so that binary was compiled against
OpenSSL 1.1:

```
$ readelf -d rsync | grep NEEDED
  Shared library: [libcrypto.so.1.1]
  Shared library: [libc.so.6]
```

and it records the version requirement `OPENSSL_1_1_0`. On the printer
it failed exactly as reported in #632:

```
rsync: error while loading shared libraries: libcrypto.so.1.1:
  cannot open shared object file: No such file or directory
```

and after symlinking `libcrypto.so` to `libcrypto.so.1.1`:

```
rsync: /lib64/libcrypto.so.1.1: version `OPENSSL_1_1_0' not found
  (required by rsync)
```

The symlink cannot help: the versioned symbols the binary wants do not
exist in OpenSSL 3. There is no prebuilt aarch64 rsync on
`download.samba.org` built against OpenSSL 3 (the only newer builds
there are x86_64/macOS/Cygwin), so swapping the download URL cannot fix
this — the binary has to be built.

## Behaviour after the fix

`rsync_install.sh` downloads the upstream **source** tarball
(`https://download.samba.org/pub/rsync/src/rsync-3.2.7.tar.gz`, SHA-256
`4e7d9d3f6ed10878c58c5fb724a67dacf4b6aac7340b13e488fb2dc41346f2bb` —
the same hash Debian records for the pristine upstream tarball) and
cross-compiles it with the repo's aarch64 toolchain against the arm64
OpenSSL 3 development files from the build image
(`libssl-dev:arm64`, already installed by `.github/dev/Dockerfile`).

Three invariants (all enforced by the script or the test):

1. **The binary links the OpenSSL the firmware ships.** The built
   binary records `NEEDED libcrypto.so.3` (plus `libc.so.6` only) and
   the version requirement `OPENSSL_3.0.0`, which the stock
   `libcrypto.so.3` (OpenSSL 3.2.1) provides. The installer refuses to
   install a binary that does not link `libcrypto.so.3` or that still
   links `libcrypto.so.1.1`, so a future environment change fails the
   build instead of shipping a binary that cannot start.
2. **No other library can sneak in from the build host.** Every
   optional library the firmware does not ship (xxhash, zstd, lz4, ACLs,
   xattrs) is explicitly disabled at configure time. The old prebuilt
   binary linked none of them either, so the feature set is unchanged:
   `rsync --version` reports `openssl-crypto` and the checksum list
   `md5 md4 sha1 none`, same as before.
3. **The binary stays small and target-only.** It is stripped with the
   cross `strip` (same convention as `60-app-camera`'s `01-v4l2-mpp.sh`)
   and the final rootfs check in `create_firmware.sh` rejects non-ARM
   binaries.

One build detail worth knowing: Debian's `libcrypto.so.3` itself needs
`libz` and `libzstd` at link time, so the build passes
`-Wl,-rpath-link,<multiarch-lib-dir>`. That flag is link-time only —
the binary records no rpath, and at run time the firmware's own
(Buildroot) `libcrypto.so.3` is loaded, which needs only `libc.so.6`.

## Verification

`test/test_rsync.sh <stock-rootfs-dir> <rsync-binary>
[old-rsync-binary]` runs without a printer: it checks the `NEEDED`
entries, checks every `GLIBC_*` / `OPENSSL_*` version requirement
against the stock rootfs libraries, runs `rsync --version` under
`qemu-aarch64` with the stock rootfs as sysroot, and does a functional
`rsync -a --checksum` sync (contents, symlink, clean rerun). With the
old binary as third argument it also runs the negative control: the old
binary must fail in the same harness with the #632
`libcrypto.so.1.1` error, proving the harness catches the bug.
