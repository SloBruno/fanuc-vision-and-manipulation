#!/usr/bin/env bash
set -e
source /opt/ros/noetic/setup.bash
source /home/labsim/summit_ai/devel/setup.bash
roslaunch fanuc_pick_place initial_thumb_test.launch >/tmp/pick_place_dry.log 2>&1 &
launch_pid=$!
cleanup() { kill "$launch_pid" 2>/dev/null || true; wait "$launch_pid" 2>/dev/null || true; }
trap cleanup EXIT
sleep 4
rostopic pub -1 /pick_place/hand/request std_msgs/String "data: 'THUMBS_UP'"
timeout 5 rostopic echo -n 1 /pick_place/hand/state
tail -30 /tmp/pick_place_dry.log
