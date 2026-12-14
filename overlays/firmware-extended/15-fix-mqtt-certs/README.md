# 15-fix-mqtt-certs

Fixes [#864](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/issues/864):
`S49mqtt-broker` could not generate MQTT TLS certificates on extended firmware,
so mosquitto never started and Klipper halted on every boot.

The script takes the certificate start date from the text after the first `_` in
`/etc/FULLVERSION`. Extended firmware writes its own version there
(`2.0.0-paxx12-24`), so the date became `2.0.0-pa` and `ca_tool.py generate` failed.

The patch reads `/etc/BASE_VERSION` instead, where `01-store-version` keeps the
stock `<version>_<date>` string, and falls back to `/etc/FULLVERSION`.
