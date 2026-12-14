#!/usr/bin/env bash
set +e
source /opt/ros/noetic/setup.bash
source /home/labsim/summit_ai/devel/setup.bash
node=$(rosnode list | grep '^/rviz' | head -1)
if [ -n "$node" ]; then
  rosnode kill "$node"
fi
export LIBGL_ALWAYS_SOFTWARE=1
exec rviz -d /home/labsim/summit_ai/src/fanuc/moveit_cfgs/fanuc_lrmate200id7l_moveit_config/launch/moveit.rviz
