#!/bin/sh
# Restarts the touchscreen UI: stop -> wait until lmd is gone -> start. `S90lmd restart` alone waits a fixed 10 s,
# but lmd can be slower to exit, so start failed with "already running" and the screen stayed stopped.
/etc/init.d/S90lmd stop
i=0
while pidof lmd >/dev/null 2>&1 && [ "$i" -lt 30 ]; do sleep 1; i=$((i+1)); done
if pidof lmd >/dev/null 2>&1; then
	echo ">> lmd did not exit within 30 s, forcing it to stop"
	killall -9 lmd; sleep 2
fi
/etc/init.d/S90lmd start
sleep 3
if pidof lmd >/dev/null 2>&1; then echo ">> Touchscreen UI restarted"; else echo ">> ERROR: lmd did not start"; exit 1; fi
