#!/bin/bash
# Build Klipper MCU firmware for a Raspberry Pi Pico 2 (RP2350) that talks to the Snapmaker U1 host.
#
# The U1 host runs Snapmaker's Klipper fork, whose MCU protocol differs from mainline
# (config_stepper has type/index, queue_step has line, config_endstop has is_pulse_gpio, stats has err_*).
# So the firmware must be built from the fork. The fork only knows the RP2040, so this script ports
# mainline Klipper's RP2350 support (up to 14c105b86 "rp2040: Fix build of rp2350", 2025-02-26) into it.
#
# Run on Linux / WSL (needs git, make, python3, gcc-arm-none-eabi, libnewlib-arm-none-eabi):
#   bash build_firmware.sh [workdir]
#   FORK_REV=ec74215 VARIANT=B bash build_firmware.sh [workdir]
# FORK_REV: the u1-klipper release to build from, 93cb12fa (2.0.0, default) or ec74215 (2.2.0): it has to match
# the printer's klippy. VARIANT: A (default) holds GP4 high from power-up (INITIAL_PINS=gpio4, the TMC2209 EN of
# the lift Pico), B has no initial pins.
# Output: <workdir>/fork/out/klipper.uf2 and klipper.dict.
set -euo pipefail

FORK_URL=https://github.com/Snapmaker/u1-klipper.git
FORK_REV=${FORK_REV:-93cb12fa}   # 93cb12fa "Release firmware version 2.0.0", ec74215 "... 2.2.0"
VARIANT=${VARIANT:-A}
case $VARIANT in A|B) ;; *) echo "VARIANT must be A or B"; exit 1;; esac
MAIN_URL=https://github.com/Klipper3d/klipper.git
MAIN_REV=14c105b86     # mainline with complete rp2350 support, before the 2025 Kconfig/stepper refactors

WORK=${1:-$HOME/u1-pico}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$WORK" && cd "$WORK"
[ -d klipper-mainline ] || git clone -q $MAIN_URL klipper-mainline
[ -d fork ] || git clone -q $FORK_URL fork
cd fork
git cat-file -e "$FORK_REV^{commit}" 2>/dev/null || git fetch -q origin
git checkout -q -f -B rp2350 $FORK_REV
git reset -q --hard && git clean -qfdx

# 1. Pico SDK 2.0 headers (rp2040 + rp2350), elf2uf2 and the Cortex-M33 CMSIS core
rm -rf lib/rp2040
(cd ../klipper-mainline && git archive $MAIN_REV lib/pico-sdk lib/elf2uf2 lib/README lib/cmsis-core) | tar -x

# 2. armcm_boot/irq/reset: support Cortex-M33
(cd ../klipper-mainline && git show 4ef21a1e9 -- src/generic/armcm_boot.c src/generic/armcm_reset.c) | git apply
# Its armcm_irq.c line by text: u1-klipper 2.2.0 added phase-stepping lines around it, so the patch context differs
sed -i 's/^    if (__CORTEX_M >= 7)$/    if (__CORTEX_M == 7)/' src/generic/armcm_irq.c
grep -q '^    if (__CORTEX_M == 7)$' src/generic/armcm_irq.c

# 3. src/rp2040 from mainline, keeping the fork's i2c API (void i2c_write/i2c_read) and can.c
cp src/rp2040/i2c.c /tmp/fork_i2c.c
cp src/rp2040/can.c /tmp/fork_can.c
rm -rf src/rp2040
(cd ../klipper-mainline && git archive $MAIN_REV src/rp2040) | tar -x
cp /tmp/fork_i2c.c src/rp2040/i2c.c
cp /tmp/fork_can.c src/rp2040/can.c
python3 - <<'PY'
p = 'src/rp2040/gpio.h'
s = open(p).read()
old = ("int i2c_write(struct i2c_config config, uint8_t write_len, uint8_t *write);\n"
       "int i2c_read(struct i2c_config config, uint8_t reg_len, uint8_t *reg\n"
       "             , uint8_t read_len, uint8_t *read);")
new = ("void i2c_write(struct i2c_config config, uint8_t write_len, uint8_t *write);\n"
       "void i2c_read(struct i2c_config config, uint8_t reg_len, uint8_t *reg\n"
       "              , uint8_t read_len, uint8_t *read);")
assert old in s, 'gpio.h i2c prototypes not found'
open(p, 'w').write(s.replace(old, new))
PY
# The fork's usb_cdc.c handles CLEAR_FEATURE and calls usb_clear_stall(); Snapmaker stubs it for rp2040
cat >> src/rp2040/usbserial.c <<'EOS'

// Satisfy vendor-specific call from src/generic/usb_cdc.c
// stubbed to allow rp2040 MCU FW for Snapmaker U1
void
usb_clear_stall(uint32_t ep, int is_in)
{
    (void)ep;
    (void)is_in;
}
EOS

# 4. Top-level Kconfig: MACH_RP2040 became MACH_RPXXXX (chip chosen inside src/rp2040/Kconfig)
sed -i 's/^    config MACH_RP2040$/    config MACH_RPXXXX/; s/bool "Raspberry Pi RP2040"$/bool "Raspberry Pi RP2040\/RP235x"/' src/Kconfig
grep -q 'config MACH_RPXXXX' src/Kconfig

# 5. Configure and build
cp "$HERE/rp2350.config" .config
[ $VARIANT = B ] && sed -i 's/^CONFIG_INITIAL_PINS=.*/CONFIG_INITIAL_PINS=""/' .config
make olddefconfig >/dev/null
make clean >/dev/null
make -j"$(nproc)"

# 6. lib/elf2uf2 always writes the RP2040 family id (mainline flashes rp2350 via picoboot, "make flash").
#    The RP2350 bootrom ignores RP2040-family blocks on drag-and-drop, so retag as rp2350-arm-s.
python3 - <<'PY'
import struct
p = 'out/klipper.uf2'
d = bytearray(open(p, 'rb').read())
for off in range(0, len(d), 512):
    m0, m1, flags = struct.unpack_from('<III', d, off)
    assert (m0, m1) == (0x0A324655, 0x9E5D5157) and flags & 0x2000, 'unexpected uf2 block'
    struct.pack_into('<I', d, off + 28, 0xe48bff59)
open(p, 'wb').write(d)
print('uf2: %d blocks retagged to family 0xe48bff59 (rp2350-arm-s)' % (len(d) // 512))
PY
ls -la out/klipper.uf2 out/klipper.dict
