# Remote screen touch-device test (#857)

`python3 test_touch_device_857.py` — stdlib only, no printer. Verifies
`S99fb-http` resolves the touchscreen (`tlsc6x_touch`) by kernel name
from fake sysfs trees and passes the proper device via `--touch`,
falling back to `/dev/input/event0` when absent. `test/run.sh` is the
older hardware test.
