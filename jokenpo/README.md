# Rock–Paper–Scissors

The game uses one play cue to synchronize the arm and the recognition pipeline. After the player presses Space, the arm moves to the starting pose and reports arrival over ROS. The interface counts down, then publishes `/jokenpo/play_now`. The arm moves to the play pose while the vision process starts listening for a stable gesture.

The vision process publishes the recognized gesture on `/Acao_Mao` and chooses the winning response. In USB mode, it forwards the response through rosbridge to the Inspire ROS node for execution.

| Component | Code | Responsibility |
| --- | --- | --- |
| Round interface | [`jokenpo_ui.py`](ros/jokenpo_ui.py) | Countdown, play cue, and round status |
| Arm coordinator | [`jokenpo.py`](ros/jokenpo.py) | Joint feedback, trajectory publication, and pose confirmation |
| Recognition | [`run.py`](vision/run.py), [`features.py`](vision/features.py) | Capture, landmark normalization, sequence inference, and prediction stabilization |
| Model | [`model_def.py`](vision/model_def.py) | PyTorch Transformer with 63 input features per frame and three output classes |
| Robotic response | [`hand_control.py`](vision/hand_control.py), [Inspire ROS node](../fanuc_pick_demo/scripts/inspire485_hand_node.py) | Winning-gesture selection and hand control |
| Camera viewer | [`live_camera_view.py`](../live_camera_view.py) | Displays the latest processed frame and round status using the same camera feed |

## Training and runtime assets

The game loads `transformer_model.pt` and `models/hand_landmarker.task` from `vision/`. [`collect_sequence.py`](vision/collect_sequence.py) and [`collect_transitions.py`](vision/collect_transitions.py) collect the temporal data. [`train_transformer.py`](vision/train_transformer.py) reads `sequence_dataset.json` and writes `transformer_model.pt`. Preserve the current checkpoint before training to compare runs.

The earlier frame-by-frame classifier remains in [`collect_dataset.py`](vision/collect_dataset.py), [`train.py`](vision/train.py), and [`classify.py`](vision/classify.py).

| Environment variable | Purpose |
| --- | --- |
| `ROSBRIDGE_HOST`, `ROSBRIDGE_PORT` | rosbridge address, defaulting to `127.0.0.1:9090` |
| `JOKENPO_HAND_MODE=usb` | Sends gestures to the Inspire hand node over ROS |
| `JOKENPO_CAMERA_FRAME` | Optional input image written by a separate capture process |
| `JOKENPO_VIEW_FRAME` | Processed frame displayed by the viewer. Use `jokenpo/vision/frames/frame.png` with this layout. |

See the [simulator setup](../docs/ubuntu-24.04.md#game-simulation) and the [development guide](../docs/development.md).
