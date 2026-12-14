#!/usr/bin/env bash
set -eo pipefail
target=/home/labsim/summit_ai/src/fanuc_pick_demo
source_dir=/mnt/c/Users/labsin/Documents/ChatGPT/fanuc/fanuc_pick_demo
if [ -e "$target" ]; then
  echo "TARGET_ALREADY_EXISTS: $target" >&2
  exit 3
fi
cp -a "$source_dir" "$target"
chmod +x "$target/scripts/initial_pose_coordinator.py" "$target/scripts/inspire485_hand_node.py"
source /opt/ros/noetic/setup.bash
cd /home/labsim/summit_ai
catkin build fanuc_pick_demo
