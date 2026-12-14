#!/usr/bin/env bash
set +e
printf '=== GUI ENV ===\n'
env | grep -E 'DISPLAY|WAYLAND|PULSE|LIBGL'
printf '=== PROCESSES ===\n'
pgrep -a rviz
printf '=== ROS NODES ===\n'
source /opt/ros/noetic/setup.bash
source /home/labsim/summit_ai/devel/setup.bash
rosnode list | grep -E 'rviz|robot_state_publisher|joint_state|move_group'
printf '=== JOINT STATES ===\n'
timeout 4 rostopic hz /joint_states
printf '=== RVIZ LOG ===\n'
log=$(find /home/labsim/.ros/log -name 'rviz*.log' -type f -printf '%T@ %p\n' 2>/dev/null | sort -n | tail -1 | cut -d' ' -f2-)
if [ -n "$log" ]; then
  printf '%s\n' "$log"
  tail -80 "$log"
fi
