# Pick and Place

The ROS 1 package provides a waypoint editor for teaching manipulation sequences and a separate coordinator for inspecting the move to the initial pose.

| Component | Responsibility |
| --- | --- |
| [`inspire485_slider_gui.py`](scripts/inspire485_slider_gui.py) | Records measured arm positions, Inspire finger positions, speed, and dwell time. Edits, saves, loads, and replays waypoint sequences. |
| [`initial_pose_coordinator.py`](scripts/initial_pose_coordinator.py) | Reads `/joint_states`, checks the configured joint limits, and interpolates a path to the initial pose. |
| [`inspire485_hand_node.py`](scripts/inspire485_hand_node.py) | Handles ROS gesture requests and forwards commands to the Inspire 485 driver. |
| [`initial_pose.yaml`](config/initial_pose.yaml) | Defines the target pose, interpolation duration, number of steps, and software limits. |

## Teach and replay

Run `rosrun fanuc_pick_place inspire485_slider_gui.py`. Jog the arm in RViz and set the fingers in the panel, then select **Gravar ponto atual** to record a waypoint. Reorder points, edit the dwell time, and save the sequence as JSON. The keyboard monitor reads saved trajectories from `~/fanuc_pick_trajectories`. A sequence can run once or in a loop.

The **Ir para pose inicial** button targets `[0, 0, -45, 0, 45, 0]` degrees. The panel requires the **Habilitar movimento fisico** checkbox and a confirmation dialog before playback.

## Initial-pose dry-run

```bash
roslaunch fanuc_pick_place initial_thumb_test.launch
# In a second terminal, with simulated joint states available:
rostopic pub -1 /pick_place/command std_msgs/String "data: 'PLAN'"
rostopic echo -n 1 /pick_place/planned_trajectory
```

The default launch publishes the plan for inspection and leaves the arm command topic and serial port idle. See the [Ubuntu setup guide](../docs/ubuntu-24.04.md#pick-and-place-dry-run) for supplying simulated feedback.

## Hardware operation

The arm and hand use independent interlocks. Arm motion requires `dry_run:=false`, `enable_motion:=true`, and a `START:<token>` command matching the configured confirmation token. The hand requires `hand_dry_run:=false`, `enable_hand:=true`, and `hand_confirmation_token:=MOVE_INSPIRE_485`. For the hand node, `_port:=auto` discovers the FTDI serial channel by reading the Modbus device.

Validate the cell, TCP, payload, joint coupling, serial port, and Modbus ID with the cell team before enabling motion. The proposed thumbs-up pose is `[0, 0, 0, 0, 1000, 1000]` and requires gradual physical validation.
