#!/usr/bin/env python3
"""Stdlib harness: S99fb-http resolve_touch_device() passed via --touch (#857)."""
import pathlib, subprocess, tempfile, sys
ROOT = pathlib.Path(__file__).resolve().parents[4]
INIT = ROOT/"overlays/firmware-extended/61-app-remote-screen/root/etc/init.d/S99fb-http"
src = INIT.read_text()
assert '--touch "$(resolve_touch_device)"' in src, "proper device not passed via --touch"
# Extract vars+function (up to HTML_DIR) and run against fake sysfs trees.
snippet = src[src.index('TOUCH_DEVICE='):src.index('HTML_DIR=')]
cases = [
    ({'event0':'Waveshare Keyboard','event1':'Waveshare Mouse','event2':'tlsc6x_touch'}, '/dev/input/event2'),
    ({'event0':'tlsc6x_touch'}, '/dev/input/event0'),
    ({'event0':'Keyboard','event1':'tlsc6x_touch'}, '/dev/input/event1'),
    ({'event0':'Keyboard'}, '/dev/input/event0'),
    ({'event0':'tlsc6x_touch2'}, '/dev/input/event0'),
    ({}, '/dev/input/event0'),
]
passed=0
for devices, expected in cases:
    with tempfile.TemporaryDirectory() as td:
        for ev,name in devices.items():
            d=pathlib.Path(td)/ev/'device'; d.mkdir(parents=True); (d/'name').write_text(name+'\n')
        script = snippet.replace('/sys/class/input', td) + '\nresolve_touch_device\n'
        out = subprocess.check_output(['sh','-c',script], text=True).strip()
        assert out==expected, (devices,out,expected); passed+=1
print(f"{passed}/{len(cases)} checks passed")
