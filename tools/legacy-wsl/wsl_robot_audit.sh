#!/usr/bin/env bash
set +e
printf '=== SYSTEM ===\n'
uname -a
sed -n '1,6p' /etc/os-release
printf '=== USER/HOME ===\n'
id
printf '%s\n' "$HOME"
printf '=== TOP HOME ===\n'
find /home -maxdepth 3 -mindepth 1 -type d 2>/dev/null | head -200
printf '=== TARGET FILES/DIRS ===\n'
find /home /opt /usr/local/src -maxdepth 7 \( -iname '*fanuc*' -o -iname '*inspire*' -o -iname '*ros*' -o -iname '*moveit*' -o -iname '*gripper*' -o -iname '*hand*' \) 2>/dev/null | head -500
printf '=== ROS/ROBOT PACKAGES ===\n'
dpkg-query -W 2>/dev/null | grep -Ei 'ros-|fanuc|moveit|gazebo|ignition|modbus|serial' | head -400
printf '=== CONTAINERS ===\n'
command -v docker || true
docker ps -a 2>/dev/null || true
printf '=== SERVICES ===\n'
systemctl list-unit-files --type=service 2>/dev/null | grep -Ei 'fanuc|inspire|ros|docker|robot' || true
printf '=== SHELL STARTUP ===\n'
grep -RniE 'fanuc|inspire|ros|moveit|catkin|colcon' /home/*/.bashrc /home/*/.profile 2>/dev/null | head -200
