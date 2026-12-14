# Ubuntu 24.04 Setup

Run the vision pipeline on Ubuntu 24.04 and the ROS Noetic control stack in an Ubuntu 20.04 VM.

## Runtime assets

Copy the following files from the transfer archive into the checkout:

- `jokenpo/vision/transformer_model.pt` and `jokenpo/vision/models/hand_landmarker.task` for game recognition.
- `jokenpo/vision/dataset.json`, `jokenpo/vision/sequence_dataset.json`, and `jokenpo/vision/gesture_model.pkl` for training or the earlier classifier.
- The saved sequences under `trajectories/` into `~/fanuc_pick_trajectories` on the system running the waypoint panel. Review each sequence in simulation before reusing it in a different cell.

## Vision on Ubuntu 24.04

Run these commands from the checkout root. The pinned dependencies are for the original Python 3.12 environment on x86-64.

```bash
sudo apt install python3-venv libgl1 libglib2.0-0t64 fonts-dejavu-core
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r jokenpo/vision/requirements.txt
python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.12.0+cpu'
```

Connect the RealSense D435i and run `python jokenpo/vision/capture_test.py`. If the camera appears in Linux but the SDK cannot open it, follow the [librealsense udev instructions](https://github.com/IntelRealSense/librealsense/blob/master/doc/installation.md).

## ROS Noetic VM

Use a desktop Ubuntu 20.04 VM for RViz, the waypoint panel, and the game UI. Install ROS Noetic Desktop Full before running these commands from the checkout root in the VM.

```bash
sudo apt install python3-catkin-tools python3-rosdep python3-tk python3-pyqt5 python3-serial \
  ros-noetic-industrial-core ros-noetic-moveit ros-noetic-rosbridge-server
mkdir -p ~/fanuc_ws/src
repo="$(pwd -P)"
ln -s "$repo/fanuc_pick_place" ~/fanuc_ws/src/fanuc_pick_place
git clone https://github.com/ros-industrial/fanuc.git ~/fanuc_ws/src/fanuc
git -C ~/fanuc_ws/src/fanuc checkout d8f42bd73584b255df87098395512538882caea1
source /opt/ros/noetic/setup.bash
cd ~/fanuc_ws
# Run sudo rosdep init once if rosdep is unconfigured.
rosdep update --include-eol-distros
rosdep install --from-paths src --ignore-src --rosdistro noetic -y
catkin build fanuc_pick_place fanuc_lrmate200id7l_moveit_config
source devel/setup.bash
```

The pinned driver revision matches the original workspace. [The recorded local patch](../patches/fanuc-driver-j23.patch) changes J2/J3 coupling for velocity and acceleration. Review and validate the patch against the physical cell before applying it.

Open each ROS terminal with `source ~/fanuc_ws/devel/setup.bash`.

For an existing installation, rebuild the workspace with `fanuc_pick_place` and restart the arm, hand, and game processes together. Update external ROS clients to use the `/pick_place/` topics. Saved waypoint JSON files still use the same format.

### Pick and place dry-run

Start `roslaunch fanuc_pick_place initial_thumb_test.launch`. For feedback, run the simulator or publish these example joint states in a separate terminal on an isolated ROS master with the physical controller disconnected:

```bash
rostopic pub -r 5 /joint_states sensor_msgs/JointState \
  "{name: [joint_1, joint_2, joint_3, joint_4, joint_5, joint_6], position: [0, 0, 0, 0, 0, 0]}"
```

Request and inspect the plan in another terminal:

```bash
rostopic pub -1 /pick_place/command std_msgs/String "data: 'PLAN'"
rostopic echo -n 1 /pick_place/planned_trajectory
```

Open the waypoint panel with `rosrun fanuc_pick_place inspire485_slider_gui.py`. [Pick-and-place operation](../fanuc_pick_place/README.md)

### Game simulation

Run each command in its own VM terminal. Replace `/path/to/checkout` with the VM checkout path. Keep the physical controller and hand disconnected for simulation. Install `sox` and configure VM audio to hear the countdown.

```bash
roslaunch fanuc_lrmate200id7l_moveit_config moveit_planning_execution.launch sim:=true
roslaunch rosbridge_server rosbridge_websocket.launch address:=127.0.0.1
roslaunch fanuc_pick_place initial_thumb_test.launch
python3 /path/to/checkout/jokenpo/ros/jokenpo.py
python3 /path/to/checkout/jokenpo/ros/jokenpo_ui.py
```

On Ubuntu 24.04, forward rosbridge over SSH using the VM login and address:

```bash
ssh -N -L 127.0.0.1:9090:127.0.0.1:9090 user@vm-address
```

Activate the Python virtual environment in two terminals at the checkout root. Start vision in one and the viewer in the other:

```bash
JOKENPO_HAND_MODE=usb python -u jokenpo/vision/run.py
JOKENPO_VIEW_FRAME="$PWD/jokenpo/vision/frames/frame.png" python -u live_camera_view.py
```

Press Space in the camera window to start the round. The camera is connected to the host and the Inspire node in the VM stays in dry-run.

## Physical cell validation

Confirm controller network access, the Inspire Modbus ID, and serial port permissions. Use a stable path under `/dev/serial/by-id` when available. If the VM runs the hand node, pass the USB device through to the VM. Validate TCP, payload, joint coupling, limits, emergency stop, and taught trajectories with the cell team before enabling motion.
