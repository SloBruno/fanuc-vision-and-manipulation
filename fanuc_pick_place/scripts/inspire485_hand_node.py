#!/usr/bin/env python3
"""ROS adapter for the USB Inspire 485 hand. Safe/dry-run by default."""
import rospy
from std_msgs.msg import Float64MultiArray, String, UInt16

from fanuc_pick_place.inspire485 import (HandConfig, Inspire485Hand,
                                        discover_inspire_port)


class HandNode:
    def __init__(self):
        dry_run = bool(rospy.get_param("~dry_run", True))
        enabled = bool(rospy.get_param("~enable_hand", False))
        token = str(rospy.get_param("~confirmation_token", "NOT_CONFIRMED"))
        required = str(rospy.get_param("~required_token", "MOVE_INSPIRE_485"))
        self.angles = [int(v) for v in rospy.get_param("~thumbs_up_angles")]
        self.speeds = [int(v) for v in rospy.get_param("~thumbs_up_speeds")]
        requested_port = str(rospy.get_param("~port", "auto"))
        baudrate = int(rospy.get_param("~baudrate", 115200))
        device_id = int(rospy.get_param("~device_id", 1))
        port = discover_inspire_port(requested_port, device_id, baudrate)
        rospy.loginfo("Inspire 485 discovered on %s (ID %d)", port, device_id)
        config = HandConfig(port, baudrate, device_id,
                            float(rospy.get_param("~timeout", 1.0)))
        execute = not dry_run and enabled and token == required
        self.hand = Inspire485Hand(config, execute=execute)
        self.state = rospy.Publisher("/pick_place/hand/state", String, queue_size=10, latch=True)
        if execute:
            self.hand.connect()
            # Probe the configured port at startup, then release it. The
            # driver opens it for each atomic command to avoid stale usbip
            # transfers between trajectory points.
            self.hand.close()
            rospy.on_shutdown(self.hand.close)
            self.publish("READY_LIVE")
        else:
            self.publish("READY_DRY_RUN")
        rospy.Subscriber("/pick_place/hand/request", String, self.on_request, queue_size=1)
        rospy.Subscriber("/pick_place/hand/joint_command", Float64MultiArray,
                         self.on_joint_command, queue_size=1)
        rospy.Subscriber("/pick_place/hand/calibrate", String,
                         self.on_calibrate, queue_size=1)
        rospy.Subscriber("/pick_place/hand/clear_errors", String,
                         self.on_clear_errors, queue_size=1)
        rospy.Subscriber("/jokenpo/hand/rock", UInt16, self.on_rock, queue_size=1)

    def publish(self, value):
        rospy.loginfo("inspire485: %s", value)
        self.state.publish(String(data=value))

    def on_request(self, message):
        if message.data.strip().upper() != "THUMBS_UP":
            self.publish("REJECTED_UNKNOWN_COMMAND")
            return
        try:
            result = self.hand.thumbs_up(self.angles, self.speeds)
            self.publish("THUMBS_UP_SENT" if result["execute"] else "DRY_RUN_THUMBS_UP")
        except Exception as exc:
            rospy.logerr("Inspire 485 command failed: %s", exc)
            self.publish("FAULT:" + str(exc))

    def on_joint_command(self, message):
        if len(message.data) != 7:
            self.publish("REJECTED_JOINT_COMMAND_LENGTH")
            return
        try:
            angles = [int(round(value)) for value in message.data[:6]]
            speed = int(round(message.data[6]))
            result = self.hand.thumbs_up(angles, [speed] * 6)
            self.publish("JOINT_COMMAND_SENT" if result["execute"] else
                         "DRY_RUN_JOINT_COMMAND")
        except Exception as exc:
            rospy.logerr("Inspire 485 joint command failed: %s", exc)
            self.publish("FAULT:" + str(exc))

    def on_rock(self, message):
        try:
            self.publish("ROCK_STARTED")
            executed = self.hand.rock_pose(message.data)
            self.publish("ROCK_REACHED" if executed else "DRY_RUN_ROCK")
        except (IOError, ValueError) as exc:
            rospy.logerr("Inspire 485 rock gesture failed: %s", exc)
            self.publish("FAULT:" + str(exc))

    def on_calibrate(self, message):
        command = message.data.strip().upper()
        verify = command == "CALIBRATE_AND_VERIFY_NO_LOAD"
        if command != "CALIBRATE_FORCE_NO_LOAD" and not verify:
            self.publish("REJECTED_CALIBRATION_COMMAND")
            return
        try:
            self.publish("CALIBRATION_STARTED")
            result = self.hand.calibrate_force_sensors(verify=verify)
            if result["execute"]:
                self.publish("CALIBRATION_VERIFIED" if verify else "CALIBRATION_DONE")
            else:
                self.publish("DRY_RUN_CALIBRATION")
        except Exception as exc:
            rospy.logerr("Inspire 485 calibration failed: %s", exc)
            self.publish("FAULT:" + str(exc))

    def on_clear_errors(self, message):
        if message.data.strip().upper() != "CLEAR_ERRORS_AND_RECONNECT":
            self.publish("REJECTED_CLEAR_ERROR_COMMAND")
            return
        try:
            self.publish("CLEAR_ERRORS_STARTED")
            result = self.hand.clear_errors()
            if result["execute"]:
                self.publish("CLEAR_ERRORS_DONE:{}".format(result["port"]))
            else:
                self.publish("DRY_RUN_CLEAR_ERRORS")
        except Exception as exc:
            rospy.logerr("Inspire 485 clear/reconnect failed: %s", exc)
            self.publish("FAULT:" + str(exc))


if __name__ == "__main__":
    rospy.init_node("inspire485_hand")
    HandNode()
    rospy.spin()
