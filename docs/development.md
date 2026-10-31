---
title: Building from Source
---

# Building from Source

## Understanding Overlays

The custom firmware uses an overlay system to modify the base Snapmaker firmware. Overlays are modular modifications that:

- Add patches to modify existing firmware files
- Copy additional files to the firmware root filesystem
- Run build-time scripts to install components
- Enable features without changing the base firmware source

Each overlay is self-contained and numbered to control application order. This modular approach makes it easy to:
- Enable/disable features by including/excluding overlays
- Add custom modifications without conflicts

For external third-party components, see [Third-Party Integrations](design/third_party.md).

For external RFID API and mapping details, see [External RFID Support](design/filament_detect.md).

For features that depend on the mainboard, see [Printer Versions](design/printer_versions.md).

## Prerequisites

- Docker installed on your system

The `./dev.sh` script automatically sets up a Debian Trixie ARM64 environment with all required dependencies.

## Source Repository

The project is hosted on GitHub with a mirror on Codeberg:

- **GitHub**: [https://github.com/paxx12](https://github.com/paxx12)
- **Codeberg**: [https://codeberg.org/paxx12-snapmaker-u1](https://codeberg.org/paxx12-snapmaker-u1)

### Using Codeberg Mirror

To use Codeberg as the source instead of GitHub, configure git to automatically remap GitHub URLs:

```bash
git config --global url."https://codeberg.org/paxx12-snapmaker-u1/".insteadOf "https://github.com/paxx12/"
```

This remaps all GitHub repository URLs to Codeberg automatically, including submodules and dependencies.

## Quick Start

Build tools and download firmware:

```bash
./dev.sh make tools
./dev.sh make firmware
```

Build extended firmware:

```bash
./dev.sh make build PROFILE=extended OUTPUT_FILE=firmware/U1_extended.bin
```

The release workflows set `FIRMWARE_SOURCE_URL` to the URL of the repository
they run in, and the image stores it in `/etc/FIRMWARE_SOURCE_URL`. Other
builds do not have this file.

Open a shell in the development environment:

```bash
./dev.sh bash
```

## Mods

The `PROFILE` argument is parsed as `<firmware>[-<mod>]*`: a single required
firmware name, followed by zero or more optional mod names, each joined
with a `-`. The firmware name selects overlays from `overlays/firmware-<firmware>/`,
and each mod name adds overlays from `overlays/mods/<mod>/`. Mods
can be freely combined, e.g. `extended-devel`, `extended-qemu`, or
`extended-devel-qemu`.

Run `make mods` to list the firmwares and mods currently available.

See [Mods](mods.md) for naming conventions and the rules around
contributing your own mod.

## Overlays

Overlays are organized into categories based on their scope and build mods. Each overlay is numbered to indicate its application order within its category.

### Overlay Categories

- **common/** - Core modifications applied to all firmware builds
- **firmware-\<name\>/** - Modifications specific to a firmware, e.g. `firmware-extended/`
- **mods/\<name\>/** - Optional, composable overlays enabled by adding `-<name>` to `PROFILE`, e.g. `mods/devel/`

## Build Options

- `extended-devel` - Add the `devel` mod overlays from `overlays/mods/devel/`
  - e.g. `./dev.sh make build PROFILE=extended-devel`
- `extended-qemu` - Add the `qemu` mod overlays from `overlays/mods/qemu/` (eth0 hotplug and virtio-touch hwdb mapping for the QEMU dev environment)
  - e.g. `./dev.sh make build PROFILE=extended-qemu`
- `extended-afc` - **Experimental.** Add the `afc` mod overlays from `overlays/mods/afc/`, integrating the full [AFC-Klipper-Add-On](https://github.com/AFCProject/AFC-Klipper-Add-On) for physical AFC hardware (hubs, buffers, lane control) over CAN bus. See [Experimental AFC Mod](#experimental-afc-mod) below.
  - e.g. `./dev.sh make build PROFILE=extended-afc`
- `extended-multiace` - **Experimental; rolling release only.** Add the maintained `multiace` mod from `overlays/mods/multiace/` for PAXX-managed Anycubic ACE support. This is a separate profile from `extended-afc` and is not included in stable firmware releases.
  - e.g. `./dev.sh make build PROFILE=extended-multiace`

### Devel Mod Features

When running firmware built with the `devel` mod, additional development tools are available:

**Entware Package Manager**

> The Entware is considered highly untrusted component,
> and might be removed at any point in the future without notice.

The devel mod includes Entware support for installing additional packages. After booting the devel firmware, initialize Entware:

```bash
entware-ctrl init
```

This sets up the Entware environment in `/userdata/extended/entware` and installs the bootstrap packages.

Other entware-ctrl commands:

- `entware-ctrl start` - Activate Entware (mount /opt)
- `entware-ctrl stop` - Deactivate Entware (unmount /opt)
- `entware-ctrl nuke` - Remove Entware installation completely

Once initialized, use `opkg` to install packages from the Entware repository.

### Experimental AFC Mod

> **Experimental**: The `afc` mod is not maintained by this project (see
> [Mods](mods.md#rules)) and may break or be removed at any point without
> notice. It does not ship in public releases — it is only available as a
> `develop`-channel CI build artifact or via a local build from source.

Unlike the [AFC-Lite Stub](afc-lite.md), which is a status-reporting-only
compatibility shim included in the regular `extended` build, the `afc` mod
adds the **real** [AFC-Klipper-Add-On](https://github.com/AFCProject/AFC-Klipper-Add-On)
for people with actual AFC hardware (hubs, buffers, lane control) connected
over CAN bus. It:

- Clones `AFC-Klipper-Add-On` from upstream at build time into
  `/home/lava/AFC-Klipper-Add-On`.
- Adds udev rules bringing up the onboard CAN bus chip at 1 Mbps so external
  AFC MCUs can be reached — see
  [`overlays/mods/afc/docs/canbus.md`](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/blob/develop/overlays/mods/afc/docs/canbus.md)
  for wiring and MCU flashing instructions.
- Patches Moonraker's gcode metadata parser and Klipper's extruder handling
  for compatibility with AFC's virtual lane extruders.
- Exposes an **Enable AFC-Klipper-Add-On Plugin** toggle under
  **Integrations** in Fluidd/Mainsail firmware config, which runs
  AFC-Klipper-Add-On's own installer to wire it into Klipper. It is disabled
  by default even on `extended-afc` builds.

### Directory Structure

```text
├── common/                          Core overlays applied to all builds
├── firmware-${firmware}/            Firmware-specific overlays
└── mods/${mod}/                     Optional overlays enabled by `-${mod}` in PROFILE
```

### Overlay Structure

Each overlay directory can contain:

- `patches/` - Patch files applied to extracted firmware
- `root/` - Files copied to firmware root filesystem
- `scripts/` - Build-time scripts executed during firmware build
- `pre-scripts/` - Scripts executed before main build process

### Application Order

Overlays are applied in the following order:

1. All overlays from `common/` (in numeric order)
1. Firmware-specific overlays from `firmware-${firmware}/` (in numeric order)
1. Mod-specific overlays from `mods/${mod}/` (in numeric order), for each `-${mod}` in `PROFILE`, in the order given

### Firmware Config Functions

Overlays add entries to the firmware-config page with YAML files in
`/usr/local/share/firmware-config/functions/`. Every page load evaluates each
entry's `get_cmd` and `if`, and firmware-config runs within a 64 MB memory
limit, so prefer forms that do not start a process:

- A `get_cmd` of exactly `[/usr/local/bin/extended-config.py, get, <file>, <section>, <key>, <default>]`
  is read in-process (same parser and defaults as the script).
- An `if` that uses `config` compares an `extended2.cfg` value without running
  a command.

Status sections, settings, actions, quick actions and links show only when
their optional `if` passes. A condition is one of:

```yaml
# A shell command, true when it exits 0
if: test -e /var/run/printer-v1

# A config value. `default` applies when the key is not set (empty if left out),
# `file` reads another config file than extended2.cfg
if: {config: [components, upgrade], default: none, is: stable}

# `is` matches any value of a list, `not` matches none of them
if: {config: [components, upgrade], default: none, not: [none, beta]}

# AND: every condition in a list passes. `all:` does the same as a plain list
if:
  - test -e /etc/FIRMWARE_UPGRADE_URL
  - {config: [components, upgrade], default: none, is: [stable, beta]}

# OR: at least one passes. `any` and `all` nest
if:
  any:
    - all:
        - test -e /var/run/printer-v1
        - {config: [camera, usb], default: none, is: paxx12}
    - {config: [camera, internal], default: paxx12, is: paxx12}
```

`any` and `all` stop at the first condition that decides the result, so put
config checks before commands. A plain list is only allowed at the top level;
inside `any` or `all`, use `all:`.

Values are compared as text. YAML booleans become `true` and `false`, so quote
`yes`, `no`, `on` and `off` when the config file contains those words.

An entry is hidden, and the reason logged, when its condition is invalid or
cannot be evaluated, for example on an unknown key, an empty list, a command
that takes over 5 seconds or a config file that does not parse. A status
section with an `if` is also hidden while none of its items has a value.

### Integrating Upstream Klipper Patches

The `20-klipper-patches` overlay in `firmware-extended/` backports upstream Klipper commits. To add new patches:

1. **Download the commit as a patch from GitHub:**
   ```bash
   wget https://github.com/Klipper3d/klipper/commit/16fc46fe5.patch -O 01_16fc46fe5.patch
   ```
   GitHub serves any commit as a patch by appending `.patch` to the commit URL.

2. **Name with order prefix and commit hash:**
   ```text
   01_16fc46fe5.patch
   02_6d1256ddc.patch
   03_16b4b6b30.patch
   ```

3. **Place in the target path within the overlay:**
   ```text
   overlays/firmware-extended/20-klipper-patches/patches/home/lava/klipper/
   ```
   The `patches/` directory maps to the firmware root, so `patches/home/lava/klipper/` applies patches to `/home/lava/klipper/` where Klipper is installed.

4. **Edit the patch to remove irrelevant hunks:**
   Upstream commits often include `docs/` and config changes that don't apply. Remove those hunks, keeping only the Python code changes in `klippy/`.

5. **Document in the overlay README:**
   Update `20-klipper-patches/README.md` with links to the upstream commits.

## Project Structure

```text
.
├── .github/                     Automated release builds
├── overlays/                    Overlay directories
│   ├── common/                  Core overlays for all builds
│   ├── firmware-${firmware}/    Firmware-specific overlays
│   └── mods/${mod}/             Optional overlays enabled by `-${mod}` in PROFILE
├── firmware/                    Downloaded and generated firmware files
├── scripts/                     Build and modification scripts
├── tmp/                         Temporary build artifacts
├── tools/                       Firmware manipulation tools
│   ├── rk2918_tools/            Rockchip image tools
│   └── upfile/                  Firmware unpacking tool
├── Makefile                     Build configuration
└── vars.mk                      Firmware version and kernel configuration
```

## Configuration

Edit `vars.mk` to configure base firmware and kernel.

## Extract Firmware

To extract and examine the base firmware:

```bash
./dev.sh make extract
```

Output: `tmp/extracted-<version>/` (the `FIRMWARE_VERSION` from `vars.mk`)

## Upgrade Firmware

To build and deploy firmware directly to a connected printer:

```bash
./dev.sh ./scripts/dev/upgrade-firmware.sh root@<printer-ip> <profile>
```

Example:

```bash
./dev.sh ./scripts/dev/upgrade-firmware.sh root@192.168.1.100 extended
```

By default, the script uses `snapmaker` as the SSH password. To use a different password:

```bash
PASSWORD=mypassword ./dev.sh ./scripts/dev/upgrade-firmware.sh root@192.168.1.100 extended
```

## Release Process

The project uses GitHub Actions for automated releases:

1. Changes pushed to `main` trigger a pre-release build
2. Extended firmware is built
3. Version is auto-incremented using `scripts/next_version.sh`
4. Release artifacts are published to GitHub Releases

## Tools

### rk2918_tools

- `afptool` - Android firmware package tool
- `img_maker` - Create Rockchip images
- `img_unpack` - Unpack Rockchip images
- `mkkrnlimg` - Create kernel images

### upfile

Firmware unpacking utility for Snapmaker update files.
