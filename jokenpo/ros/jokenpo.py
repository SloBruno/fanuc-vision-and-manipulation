#!/usr/bin/env python3
import math
import threading

import rospy
from sensor_msgs.msg import JointState
from std_msgs.msg import Empty, String
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint

rospy.init_node("jokenpo")
trajectory_pub = rospy.Publisher("/joint_path_command", JointTrajectory, queue_size=10)
state_pub = rospy.Publisher("/jokenpo/robot_state", String, queue_size=10, latch=True)
rospy.sleep(0.5)

joint_names = [f"joint_{i}" for i in range(1, 7)]

target_pose = {
    "joint_1": math.radians(0),
    "joint_2": math.radians(45),
    "joint_3": math.radians(-45),
    "joint_4": math.radians(0),
    "joint_5": math.radians(90),
    "joint_6": math.radians(0),
}

zero_pose = {name: 0.0 for name in joint_names}

space_event = threading.Event()
play_event = threading.Event()


def publish_state(state):
    state_pub.publish(String(data=state))


def get_current_joints():
    js = rospy.wait_for_message("/joint_states", JointState)
    return dict(zip(js.name, js.position))


def send_pose_trajectory(current, target, duration=2.5, steps=40, speed_scale=1.0):
    traj = JointTrajectory()
    traj.joint_names = joint_names
    traj.header.stamp = rospy.Time.now() + rospy.Duration(0.2)

    for i in range(steps + 1):
        ratio = i / float(steps)
        smooth = 0.5 * (1.0 - math.cos(math.pi * ratio))

        pt = JointTrajectoryPoint()
        pt.positions = [
            current[name] + (target[name] - current[name]) * smooth
            for name in joint_names
        ]
        pt.time_from_start = rospy.Duration(duration * ratio)
        pt.effort = [0.0] * len(traj.joint_names)
        traj.points.append(pt)

    for idx, pt in enumerate(traj.points):
        if idx == 0:
            pt.velocities = [0.0] * len(traj.joint_names)
            pt.accelerations = [0.0] * len(traj.joint_names)
        else:
            prev = traj.points[idx - 1]
            dt = (pt.time_from_start - prev.time_from_start).to_sec()
            if dt <= 0.0:
                dt = 1e-6
            pt.velocities = [
                speed_scale * (pt.positions[j] - prev.positions[j]) / dt
                for j in range(len(traj.joint_names))
            ]
            pt.accelerations = [0.0] * len(traj.joint_names)

    rospy.loginfo(
        "Publishing smooth trajectory from %s to %s in %.2f sec (%d points, speed_scale=%.2f)",
        current,
        target,
        duration,
        len(traj.points),
        speed_scale,
    )
    trajectory_pub.publish(traj)


def move_robot(current, target, duration, steps=40, speed_scale=1.0):
    send_pose_trajectory(current, target, duration=duration, steps=steps, speed_scale=speed_scale)
    return wait_until_pose_reached(target, timeout=max(duration * 10.0, 15.0))


def is_pose_close(current, target, tolerance=1e-3):
    return all(abs(current[name] - target[name]) <= tolerance for name in joint_names)


def wait_until_pose_reached(target, tolerance=math.radians(1.0), timeout=10.0):
    start_time = rospy.Time.now()

    while not rospy.is_shutdown():
        current = get_current_joints()

        if is_pose_close(current, target, tolerance=tolerance):
            rospy.loginfo("Chegou na pose esperada")
            return True

        if (rospy.Time.now() - start_time).to_sec() > timeout:
            errors = [abs(current[name] - target[name]) for name in joint_names]
            max_err = max(errors)
            rospy.logerr(
                "Timeout esperando o feedback dos encoders chegar na pose alvo: max error %.4f rad (%.2f deg)",
                max_err,
                math.degrees(max_err),
            )
            rospy.logerr("Current: %s", current)
            rospy.logerr("Target: %s", target)
            return False

        rospy.sleep(0.1)


def on_space_pressed(_msg):
    space_event.set()


def on_play_now(_msg):
    play_event.set()


rospy.Subscriber("/jokenpo/space_pressed", Empty, on_space_pressed)
rospy.Subscriber("/jokenpo/play_now", Empty, on_play_now)


def wait_for_event(event):
    while not rospy.is_shutdown():
        if event.wait(0.1):
            return True
    return False


def wait_for_space():
    rospy.loginfo("Aguardando ESPACO para jogar")
    return wait_for_event(space_event)


def wait_for_play_now():
    rospy.loginfo("Aguardando o PÔ da UI")
    return wait_for_event(play_event)


while not rospy.is_shutdown():
    space_event.clear()
    publish_state("READY_JOKENPO")

    if not wait_for_space():
        break

    publish_state("IA_PREPARE")
    current = get_current_joints()

    if not is_pose_close(current, target_pose):
        publish_state("MOVING_TO_JOKENPO_SLOW")
        if not move_robot(current, target_pose, duration=6.0, steps=60, speed_scale=0.6):
            break

    current = get_current_joints()
    if not is_pose_close(current, zero_pose):
        publish_state("MOVING_TO_ZERO_HALF_SPEED")
        if not move_robot(current, zero_pose, duration=8.0, steps=25, speed_scale=0.5):
            break

    play_event.clear()
    publish_state("AT_ZERO")

    if not wait_for_play_now():
        break

    publish_state("MOVING_TO_JOKENPO_FULL_SPEED")
    if not move_robot(zero_pose, target_pose, duration=3.0, steps=1, speed_scale=1.0):
        break

    publish_state("AT_JOKENPO")

    rospy.sleep(3.0)
