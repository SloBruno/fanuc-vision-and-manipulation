# Rock–Paper–Scissors

The game uses one play cue to synchronize the arm and the recognition pipeline. After the player presses Space, the arm moves to the starting pose and reports arrival over ROS. The interface counts down, then publishes `/jokenpo/play_now`. The arm moves to the play pose while the vision process starts listening for a stable gesture.

The vision process publishes the recognized gesture on `/Acao_Mao` and chooses the winning response. In USB mode, it forwards the response through rosbridge to the Inspire ROS node for execution.

| Component | Code | Responsibility |
| --- | --- | --- |
| Round interface | [`jokenpo_ui.py`](ros/jokenpo_ui.py) | Countdown, play cue, and round status |
| Arm coordinator | [`jokenpo.py`](ros/jokenpo.py) | Joint feedback, trajectory publication, and pose confirmation |
| Recognition | [`run.py`](vision/run.py), [`features.py`](vision/features.py) | Capture, landmark normalization, sequence inference, and prediction stabilization |
| Model | [`model_def.py`](vision/model_def.py) | PyTorch Transformer with 63 input features per frame and three output classes |
| Robotic response | [`hand_control.py`](vision/hand_control.py), [Inspire ROS node](../fanuc_pick_place/scripts/inspire485_hand_node.py) | Winning-gesture selection and hand control |
| Camera viewer | [`live_camera_view.py`](../live_camera_view.py) | Displays the latest processed frame and round status using the same camera feed |

## From camera pixels to a gesture

1. The RealSense D435i captures RGB images. MediaPipe's pretrained Hand Landmarker estimates 21 points on one hand and returns their `x`, `y`, and `z` coordinates.
2. [`features.py`](vision/features.py) makes each point relative to the wrist and scales it by the wrist-to-middle-finger-base distance. It flattens the points into a 63-value vector that both collection and live inference use.
3. [`model_def.py`](vision/model_def.py) projects each frame into a 64-dimensional representation, adds positional encoding, and processes the sequence with three Transformer encoder layers using four attention heads. Temporal averaging and a final linear layer produce one score for each gesture.
4. [`run.py`](vision/run.py) applies softmax to predictions from the latest two to five frames with detected landmarks. It smooths those probabilities and uses a 0.70 confidence threshold and a stability counter when adopting a gesture. Once the round is listening and a gesture is stable, the game selects paper against rock, scissors against paper, or rock against scissors.

## Training and evaluation

**Data collection.** [`collect_sequence.py`](vision/collect_sequence.py) and [`collect_transitions.py`](vision/collect_transitions.py) save 30-frame examples in `sequence_dataset.json`. The operator selects the intended final gesture and performs it. A transition example can start with scissors and end with rock, giving the classifier examples of the motion into the final hand shape.

| Gesture | Label in the dataset | Sequences in the local snapshot |
| --- | --- | ---: |
| Rock | `pedra` | 541 |
| Paper | `papel` | 307 |
| Scissors | `tesoura` | 292 |
| **Total** | | **1,140** |

**Supervised training.** [`train_transformer.py`](vision/train_transformer.py) randomly splits the sequences 80/20 by sample. It crops windows of 2–30 frames from the end of each sequence and adds small random coordinate noise to some training windows. Batches use padding and an attention mask. Training uses AdamW and class-weighted cross-entropy, with higher loss weights for less common labels.

**Checkpoint selection.** The trainer saves the weights with the best accuracy on the 20% validation split to `transformer_model.pt`. It also reports accuracy for windows of 2, 3, 5, 10, 15, 20, and 30 frames on that same split. These runs measure performance on the internal split. Evaluating unfamiliar players would require holding out separate players or recording sessions.

**Reproduce the training run.** Set up the [vision environment](../docs/ubuntu-24.04.md#vision-on-ubuntu-2404), place `sequence_dataset.json` in `vision/`, and preserve any checkpoint you want to keep. From the repository root, run:

```bash
python jokenpo/vision/train_transformer.py
```

The game loads that checkpoint and the separate MediaPipe `models/hand_landmarker.task` asset from `vision/`. The source repository documents the dataset and model formats. The recorded samples and checkpoints are stored with the local project assets.

The earlier frame-by-frame classifier remains in [`collect_dataset.py`](vision/collect_dataset.py), [`train.py`](vision/train.py), and [`classify.py`](vision/classify.py).

| Environment variable | Purpose |
| --- | --- |
| `ROSBRIDGE_HOST`, `ROSBRIDGE_PORT` | rosbridge address, defaulting to `127.0.0.1:9090` |
| `JOKENPO_HAND_MODE=usb` | Sends gestures to the Inspire hand node over ROS |
| `JOKENPO_CAMERA_FRAME` | Optional input image written by a separate capture process |
| `JOKENPO_VIEW_FRAME` | Processed frame displayed by the viewer. Use `jokenpo/vision/frames/frame.png` with this layout. |

See the [simulator setup](../docs/ubuntu-24.04.md#game-simulation) and the [development guide](../docs/development.md).
