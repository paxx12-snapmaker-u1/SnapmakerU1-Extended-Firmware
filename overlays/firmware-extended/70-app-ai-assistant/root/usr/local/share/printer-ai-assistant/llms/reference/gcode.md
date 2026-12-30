# G-code with run_gcode

run_gcode takes any G-code or macro, up to 50 lines. Every call shows the exact
script to the user and waits for Confirm. It is not journaled and not reverted
when the print ends, so use the dedicated tools for what they cover
(set_speed_factor, set_flow_factor, set_pressure_advance, adjust_z_offset,
set_temperature, pause_print, load_filament, unload_filament).

The card adds a warning for risky commands: FIRMWARE_RESTART and RESTART,
SAVE_CONFIG, M112, SET_KINEMATIC_POSITION, FORCE_MOVE, and motion or homing
(G0, G1, G28, T0-T3, AUTO_FEEDING, CHANGE_TOOL ...) while a print runs or is
paused. A risky command is never sent without Confirm, from any tool.

Examples:
- `SET_HEATER_TEMPERATURE HEATER=extruder1 TARGET=215` (T1 to 215 °C)
- `AUTO_FEEDING EXTRUDER=0 UNLOAD=1` (what unload_filament sends)
- `M117 Checking first layer`
