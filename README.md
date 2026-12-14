# FANUC Vision & Manipulation

**Two robotics demos on a FANUC LR Mate 200iD/7L with an Inspire 485 robotic hand.** Teach and replay pick-and-place sequences, or play rock–paper–scissors against a robot that recognizes your hand gesture through a RealSense camera.

This project integrates ROS-Industrial motion control, Modbus RTU hand control, and a PyTorch gesture classifier. The two demos share the arm and hand interfaces.

## System architecture

![System architecture showing the teach-and-replay panel and the game coordinator connected to ROS Noetic, with a RealSense vision pipeline through rosbridge and separate control paths to the FANUC arm and Inspire hand.](docs/images/system-architecture.png)

## Pick and place

1. **Teach a sequence.** Jog the arm in RViz, set the fingers in the PyQt panel, and capture a waypoint. Each waypoint stores the measured joint positions, the hand settings, and a dwell time.
2. **Edit and save.** Reorder waypoints, adjust pauses, and save the sequence as JSON. Saved sequences can be reopened, assigned a keyboard shortcut, and run once or in a loop.
3. **Replay.** The panel sends arm segments through the ROS trajectory action. It waits for controller success or stable joint feedback at the target before issuing the hand command for that waypoint.
4. **Inspect a plan.** A separate launch starts in dry-run. Send `PLAN` with joint-state feedback available to inspect the interpolated path to the initial pose on `/pick_demo/planned_trajectory`.

[Explore the pick-and-place package](fanuc_pick_demo/README.md)

## Rock–paper–scissors

1. **Start the round.** The game coordinator moves the arm to the starting pose and uses joint feedback to check arrival. The interface then runs the countdown.
2. **Recognize the player's gesture.** The play cue resets the classifier's recent history. The game waits for a stable prediction of rock, paper, or scissors before commanding the robotic hand.
3. **Respond on the robot.** The vision process reports the player's gesture and selects the winning countergesture. In USB mode the response goes through rosbridge to the Inspire ROS node, which sends the corresponding hand command over Modbus RTU. The arm coordinator and vision process receive the same play cue.

### Hand recognition and neural network training

**From camera to landmarks.** The RealSense D435i captures RGB frames. A pretrained MediaPipe Hand Landmarker locates 21 points on the player's hand. The code subtracts the wrist position and divides by a hand-size reference, producing 63 coordinates per frame. This makes the features less sensitive to hand position and apparent size in the image.

**From landmarks to rock, paper, or scissors.** The project's PyTorch Transformer is trained on labeled sequences of those coordinates, including transitions between gestures. The local dataset snapshot contains **1,140 labeled sequences of 30 frames each**. The training script samples shorter windows from the end of each sequence and uses class-weighted cross-entropy to account for the uneven number of examples per gesture.

**Live prediction.** During play, the model uses the latest two to five frames with a detected hand. The game smooths the class probabilities over successive predictions and applies a confidence threshold and stability check before selecting a countergesture. MediaPipe supplies the landmarks, the trained Transformer classifies the gesture, and the game rules choose the robot's response.

[Explore the dataset, model, and training procedure](jokenpo/README.md#training-and-evaluation)

## Try it

The hand utility can be tested without ROS, a camera, or a serial device:

```bash
cd fanuc_pick_project
python3 -m unittest discover -s tests -v
python3 scripts/thumbs_up.py
```

The [development guide](docs/development.md) covers the ROS interfaces and verification steps. The [Ubuntu setup guide](docs/ubuntu-24.04.md) covers the arm simulator, the Python vision environment, and the required local assets. The public repository contains source and documentation. Running recognition requires the trained checkpoint and MediaPipe model.

## Source map

| Directory | Contents |
| --- | --- |
| [`fanuc_pick_demo/`](fanuc_pick_demo/) | ROS package for trajectory teaching, dry-run planning, and the Inspire hand node |
| [`jokenpo/`](jokenpo/) | Game coordinator, interface, camera and recognition pipeline, data collection, and model training |
| [`fanuc_pick_project/`](fanuc_pick_project/) | Standalone Inspire 485 utility and hardware-free tests |
| [`docs/`](docs/) | Architecture, development, and setup |
| [`tools/`](tools/) and [`patches/`](patches/) | Diagnostics, legacy WSL tools, and the local FANUC driver patch |
