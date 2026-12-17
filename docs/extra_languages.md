# Extra Touchscreen Languages

Extra languages for the stock Snapmaker U1 touchscreen, installed from a USB stick or the firmware-config web page (up to 2 added
languages). The factory languages stay and
`/usr/bin/gui` is not modified on disk. The overlay is part of the extended firmware
(`overlays/firmware-extended/43-feature-u1lab-languages`, by U1LAB), with ready Polish, Italian and Portuguese
translations (JSON and ready language files) in its `languages/` folder. The same code is also kept in the repository below.

## Repository
- [Description: how it works, safety, tests](https://github.com/u1lab/u1lab-usb-upgrade-language#readme)

## Source files
- [u1lang.c](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/overlays/firmware-extended/43-feature-u1lab-languages/src/u1lang.c): menu library
- [menu.h](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/overlays/firmware-extended/43-feature-u1lab-languages/src/menu.h): the 6 changes made in memory
- [10-build-u1lang.sh](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/overlays/firmware-extended/43-feature-u1lab-languages/scripts/10-build-u1lang.sh): build step
- [01-u1lab-language-files.patch](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/overlays/firmware-extended/43-feature-u1lab-languages/patches/home/lava/bin/01-u1lab-language-files.patch): systemUpgrade.sh
- [u1-pakiet](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/overlays/firmware-extended/43-feature-u1lab-languages/root/usr/local/bin/u1-pakiet): language file installer
- [u1-jezyki](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/overlays/firmware-extended/43-feature-u1lab-languages/root/usr/local/bin/u1-jezyki): SSH helper
- [40-u1-jezyki.sh](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/overlays/firmware-extended/43-feature-u1lab-languages/root/etc/hooks/lmd.d/40-u1-jezyki.sh): boot hook and watchdog

## Language files
- [Make a language file](https://u1lab.github.io/u1lab-usb-upgrade-language/)
- [Polish example (JSON)](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/docs/examples/pl-PL/pl-PL.json)

## Demo
- [Video](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/media/u1lab-usb-languages-demo.mp4)
- [Language files in Local Update](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/media/4-local-update.png)
- [New entry in the language menu](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/media/1-language-menu.png)
- [Home screen in Polish](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/media/2-home-polish.png)
- [Several added languages](https://github.com/u1lab/u1lab-usb-upgrade-language/blob/0f0914065ab5329431862bf7b41d962ebd6bd753/media/3-menu-several.png)
