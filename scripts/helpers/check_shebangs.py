#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

import argparse
import os
import sys


def regular_files(directory):
    with os.scandir(directory) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                yield from regular_files(entry.path)
            elif entry.is_file(follow_symlinks=False):
                yield entry.path


def main():
    parser = argparse.ArgumentParser(description="Reject CRLF shebangs before packaging.")
    parser.add_argument("rootfs")
    args = parser.parse_args()
    invalid = False
    try:
        for path in regular_files(args.rootfs):
            with open(path, "rb") as source:
                if source.read(2) == b"#!" and source.readline().rstrip(b"\n").endswith(b"\r"):
                    print(f"Invalid CRLF shebang in staged runtime file: {path!r}", file=sys.stderr)
                    invalid = True
    except OSError as exc:
        print(f"Could not complete staged shebang check: {exc}", file=sys.stderr)
        return 1
    return int(invalid)


if __name__ == "__main__":
    sys.exit(main())
