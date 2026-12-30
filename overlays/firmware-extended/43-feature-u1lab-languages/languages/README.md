# Ready translations

Polish (`pl-PL`), Italian (`it-IT`) and Portuguese (`pt-PT`): screen strings and error messages as JSON, one folder per
language, with a ready language file (`U1LAB-<code>.bin`, data only: the same JSON in a Local Update container).
None of these files is copied into the firmware. Copy the `.bin` to a USB stick and pick it in
**Settings > About > Firmware Version > Local Update**, or upload it on the firmware-config page. The files match
`gui` 2.1.2.159. They can be rebuilt with the [language file generator](https://u1lab.github.io/u1lab-usb-upgrade-language/).

The printer accepts at most 2 added languages and checks every file before installing it.
