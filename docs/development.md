# Development Guide

| Change | Verification | Expected result |
| --- | --- | --- |
| Standalone Inspire utility | From `fanuc_pick_project/`, run `python3 -m unittest discover -s tests -v` and `python3 scripts/thumbs_up.py`. | The tests pass and the dry-run reports the intended commands without opening the serial port. |
| Pick coordinator | Launch with the default settings, publish simulated joint feedback, and send `PLAN`. [Dry-run procedure](ubuntu-24.04.md#pick-and-place-dry-run) | `DRY_RUN_PLANNED` is published and the trajectory appears on `/pick_place/planned_trajectory`. |
| Waypoint panel | Teach waypoints in simulation, adjust a dwell time, save the sequence, and reopen it. | The order, arm and hand positions, dwell times, and shortcut are retained. |
| Camera and models | In the vision environment, run `python jokenpo/vision/capture_test.py` and load the MediaPipe model and PyTorch checkpoint. | The RealSense saves a frame and both model assets load. |
| Full game | Follow the simulator setup and observe a round. [Game simulation](ubuntu-24.04.md#game-simulation) | The countdown issues the play cue, the simulated arm reports its state, and the interface receives a gesture. |

## ROS interfaces

| Topic | Message type | Purpose |
| --- | --- | --- |
| `/joint_states` | `sensor_msgs/JointState` | Arm joint position feedback by joint name |
| `/joint_path_command` | `trajectory_msgs/JointTrajectory` | Trajectory input for the ROS-Industrial arm controller |
| `/pick_place/planned_trajectory` | `trajectory_msgs/JointTrajectory` | Inspection output from the pick coordinator |
| `/pick_place/hand/request` | `std_msgs/String` | Named hand gesture request, such as `THUMBS_UP` |
| `/pick_place/hand/joint_command` | `std_msgs/Float64MultiArray` | Six finger positions followed by the speed |
| `/pick_place/hand/state` | `std_msgs/String` | Hand state and command status |
| `/jokenpo/play_now` | `std_msgs/Empty` | Shared play cue for vision and arm control |
| `/jokenpo/robot_state` | `std_msgs/String` | Round phase reported by the arm coordinator |
| `/Acao_Mao` | `std_msgs/String` | Recognition result sent to the game interface |

The ROS hand driver is in [`fanuc_pick_place/src/fanuc_pick_place/inspire485.py`](../fanuc_pick_place/src/fanuc_pick_place/inspire485.py). The standalone utility and its unit tests use [`fanuc_pick_project/inspire485/hand.py`](../fanuc_pick_project/inspire485/hand.py). Verify both implementations after a protocol change.

## Further development

- Record simulator waypoint examples, including approach, grasp, and retreat points.
- Evaluate gesture accuracy on rounds held out from training and measure the delay from the play cue to the hand response.
- Capture a ROS topic trace of a complete simulated round for comparison after driver or controller changes.
