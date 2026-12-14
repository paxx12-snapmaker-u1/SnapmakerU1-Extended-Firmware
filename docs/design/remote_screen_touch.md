# Remote screen touch device (`fb-http`)

The touchscreen's `/dev/input/eventN` number depends on enumeration
order at boot. With a USB HID device attached, it enumerates first and
takes `event0`/`event1`, pushing the touchscreen (`tlsc6x_touch`) to
`event2` (#857). Passing `--touch /dev/input/event0` then sends clicks
to the keyboard node: writes succeed, `/touch` returns ok, and every
click vanishes.

Fix: `S99fb-http` resolves the touchscreen by kernel name
(`/sys/class/input/event*/device/name` == `tlsc6x_touch`) at start and
passes the proper device via `--touch`. If not found, it falls back to
`/dev/input/event0` (previous behaviour). `fb-http.py` is unchanged.

Test: `61-app-remote-screen/test/test_touch_device_857.py` (stdlib,
fake sysfs trees, 6/6). Not verified on live hardware.
