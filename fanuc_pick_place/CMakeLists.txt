cmake_minimum_required(VERSION 3.0.2)
project(fanuc_pick_place)

find_package(catkin REQUIRED COMPONENTS rospy sensor_msgs std_msgs trajectory_msgs)
catkin_python_setup()
catkin_package()

catkin_install_python(PROGRAMS
  scripts/initial_pose_coordinator.py
  scripts/inspire485_hand_node.py
  scripts/inspire485_slider_gui.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)

install(DIRECTORY config launch
  DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION}
)
