#!/usr/bin/env python3
"""Plan or execute the first FANUC + Inspire 485 integration test.

The default is dry-run. Live publication needs all of:
  dry_run=false, enable_motion=true, confirmation_token configured, and
  a START:<same token> message after the node is running.
"""
import math
import threading

import rospy
from sensor_msgs.msg import JointState
from std_msgs.msg import String
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


class InitialPoseCoordinator:
    def __init__(self):
        self.joint_names = rospy.get_param("~joint_names")
        target_deg = rospy.get_param("~initial_pose_deg")
        self.target = [math.radians(v) for v in target_deg]
        self.minimum = [math.radians(v) for v in rospy.get_param("~software_min_deg")]
        self.maximum = [math.radians(v) for v in rospy.get_param("~software_max_deg")]
        self.duration = float(rospy.get_param("~duration", 8.0))
        self.steps = int(rospy.get_param("~steps", 80))
        self.state_timeout = float(rospy.get_param("~joint_state_timeout", 5.0))
        self.arrival_timeout = float(rospy.get_param("~arrival_timeout", 30.0))
        self.tolerance = math.radians(float(rospy.get_param("~tolerance_deg", 1.0)))
        self.dry_run = bool(rospy.get_param("~dry_run", True))
        self.enable_motion = bool(rospy.get_param("~enable_motion", False))
        self.token = str(rospy.get_param("~confirmation_token", "NOT_CONFIRMED"))
        self.joint_state_topic = rospy.get_param("~joint_state_topic", "/joint_states")
        robot_topic = rospy.get_param("~robot_command_topic", "/joint_path_command")
        planned_topic = rospy.get_param("~planned_trajectory_topic", "/pick_place/planned_trajectory")
        command_topic = rospy.get_param("~command_topic", "/pick_place/command")
        hand_topic = rospy.get_param("~hand_request_topic", "/pick_place/hand/request")

        self._busy = threading.Lock()
        self.real_pub = rospy.Publisher(robot_topic, JointTrajectory, queue_size=1)
        self.plan_pub = rospy.Publisher(planned_topic, JointTrajectory, queue_size=1, latch=True)
        self.state_pub = rospy.Publisher("/pick_place/state", String, queue_size=10, latch=True)
        self.hand_pub = rospy.Publisher(hand_topic, String, queue_size=1, latch=True)
        rospy.Subscriber(command_topic, String, self.on_command, queue_size=1)
        self.publish_state("READY_DRY_RUN" if self.dry_run else "READY_LIVE_LOCKED")

    def publish_state(self, value):
        rospy.loginfo("pick_place state: %s", value)
        self.state_pub.publish(String(data=value))

    def on_command(self, message):
        if not self._busy.acquire(False):
            rospy.logwarn("Ignoring command while a sequence is active")
            return
        threading.Thread(target=self.run_sequence, args=(message.data.strip(),)).start()

    def current_positions(self):
        message = rospy.wait_for_message(
            self.joint_state_topic, JointState, timeout=self.state_timeout
        )
        by_name = dict(zip(message.name, message.position))
        missing = [name for name in self.joint_names if name not in by_name]
        if missing:
            raise ValueError("joint_states missing: {}".format(", ".join(missing)))
        return [by_name[name] for name in self.joint_names]

    def validate(self, positions, label):
        if len(positions) != len(self.joint_names):
            raise ValueError("{} length mismatch".format(label))
        if not all(math.isfinite(v) for v in positions):
            raise ValueError("{} contains non-finite values".format(label))
        for i, value in enumerate(positions):
            if not self.minimum[i] <= value <= self.maximum[i]:
                raise ValueError("{} outside software envelope at {}".format(label, self.joint_names[i]))

    def build_trajectory(self, current):
        trajectory = JointTrajectory()
        trajectory.header.stamp = rospy.Time.now() + rospy.Duration(0.5)
        trajectory.joint_names = list(self.joint_names)
        for index in range(self.steps + 1):
            ratio = index / float(self.steps)
            smooth = 0.5 * (1.0 - math.cos(math.pi * ratio))
            point = JointTrajectoryPoint()
            point.positions = [a + (b - a) * smooth for a, b in zip(current, self.target)]
            # Analytic derivative of cosine interpolation, zero at both endpoints.
            gain = 0.5 * math.pi * math.sin(math.pi * ratio) / self.duration
            point.velocities = [(b - a) * gain for a, b in zip(current, self.target)]
            point.accelerations = [0.0] * len(self.joint_names)
            point.effort = [0.0] * len(self.joint_names)
            point.time_from_start = rospy.Duration(self.duration * ratio)
            trajectory.points.append(point)
        return trajectory

    def wait_for_arrival(self):
        deadline = rospy.Time.now() + rospy.Duration(self.arrival_timeout)
        while not rospy.is_shutdown() and rospy.Time.now() < deadline:
            current = self.current_positions()
            if max(abs(a - b) for a, b in zip(current, self.target)) <= self.tolerance:
                return True
            rospy.sleep(0.1)
        return False

    def live_is_unlocked(self, command):
        configured = self.token not in ("", "NOT_CONFIRMED")
        return (not self.dry_run and self.enable_motion and configured
                and command == "START:" + self.token)

    def run_sequence(self, command):
        try:
            if not (command == "PLAN" or command.startswith("START:")):
                self.publish_state("REJECTED_BAD_COMMAND")
                return
            current = self.current_positions()
            self.validate(current, "current pose")
            self.validate(self.target, "target pose")
            trajectory = self.build_trajectory(current)
            self.plan_pub.publish(trajectory)

            if self.dry_run or command == "PLAN":
                self.publish_state("DRY_RUN_PLANNED")
                rospy.logwarn("Dry-run: trajectory published only to /pick_place/planned_trajectory")
                return
            if not self.live_is_unlocked(command):
                self.publish_state("REJECTED_SAFETY_LOCK")
                rospy.logerr("Live command rejected: enable_motion/token interlock not satisfied")
                return

            self.publish_state("ARM_MOVING_TO_INITIAL")
            self.real_pub.publish(trajectory)
            if not self.wait_for_arrival():
                self.publish_state("FAULT_ARM_ARRIVAL_TIMEOUT")
                return
            self.publish_state("ARM_AT_INITIAL")
            # The hand driver owns its own dry-run/live interlock.
            self.hand_pub.publish(String(data="THUMBS_UP"))
            self.publish_state("THUMBS_UP_REQUESTED")
        except (rospy.ROSException, ValueError) as exc:
            rospy.logerr("Sequence failed: %s", exc)
            self.publish_state("FAULT:" + str(exc))
        finally:
            self._busy.release()


if __name__ == "__main__":
    rospy.init_node("initial_pose_coordinator")
    InitialPoseCoordinator()
    rospy.spin()
