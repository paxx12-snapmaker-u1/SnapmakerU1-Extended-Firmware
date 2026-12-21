# 14-patch-print-task-config tests

`print_task_config_nozzle_test.py` is a stdlib-only behavioural harness
for the nozzle-diameter check in `cmd_SET_PRINT_TASK_PARAMETERS`
(issue #773). It loads the real `print_task_config.py` with stubbed
Klipper objects — no printer needed — and drives
`SET_PRINT_TASK_PARAMETERS` through mixed-nozzle, uniform-nozzle, and
genuine-mismatch cases.

Run it against a copy of the module:

```bash
# Patched module (after applying the series to the stock base):
python3 print_task_config_nozzle_test.py /path/to/patched/print_task_config.py
# -> 8 passed, 0 failed

# Stock module, for the before/after comparison:
python3 print_task_config_nozzle_test.py /path/to/stock/print_task_config.py --mode stock
# -> 8 passed, 0 failed (the mixed-nozzle cases fail on stock, as expected)
```

Exit code 0 means every case behaved as expected for that mode.
