#!/usr/bin/env python3
"""Inspire hand control and FANUC teach/playback panel."""
import json
import math
import os
import sys
import threading
import time

import actionlib
import rospy
from actionlib_msgs.msg import GoalStatus
from control_msgs.msg import FollowJointTrajectoryAction, FollowJointTrajectoryGoal
from PyQt5 import QtCore, QtWidgets
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray, String
from trajectory_msgs.msg import JointTrajectory, JointTrajectoryPoint


AXES = ("Minimo", "Anelar", "Medio", "Indicador",
        "Polegar flexao", "Polegar rotacao")
JOINTS = tuple("joint_{}".format(i) for i in range(1, 7))
INITIAL_DEG = (0.0, 0.0, -45.0, 0.0, 45.0, 0.0)
MIN_SEGMENT_DURATION_AT_FULL_SPEED = 0.35
DEFAULT_ROBOT_SPEED_PERCENT = 50
CONTROLLER_SETTLE_TIME = 1.0
JOINT_MAX_VELOCITIES = (7.85, 6.63, 9.08, 9.60, 9.51, 17.45)


class UiSignals(QtCore.QObject):
    status = QtCore.pyqtSignal(str)
    busy = QtCore.pyqtSignal(bool)


class KeyboardMonitor(QtWidgets.QDialog):
    key_pressed = QtCore.pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Monitor de teclado - trajetorias")
        self.resize(460, 340)
        layout = QtWidgets.QVBoxLayout(self)
        self.instructions = QtWidgets.QLabel(
            "Esta janela precisa estar com foco. Pressione a tecla associada "
            "a uma trajetoria para executa-la inteira. Esc fecha o monitor.")
        self.instructions.setWordWrap(True)
        layout.addWidget(self.instructions)
        self.mapping = QtWidgets.QPlainTextEdit()
        self.mapping.setReadOnly(True)
        layout.addWidget(self.mapping, 1)
        self.last_key = QtWidgets.QLabel("Ultima tecla: -")
        layout.addWidget(self.last_key)

    def set_mappings(self, trajectories):
        lines = ["{} -> {}".format(t["hotkey"], t["name"])
                 for t in trajectories if t.get("hotkey")]
        self.mapping.setPlainText("\n".join(lines) if lines else
                                  "Nenhuma tecla associada.")

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()
            return
        if event.isAutoRepeat():
            return
        key = event.text().strip().upper()
        if len(key) == 1 and key.isprintable():
            self.last_key.setText("Ultima tecla: {}".format(key))
            self.key_pressed.emit(key)
            event.accept()
            return
        super().keyPressEvent(event)


class TeachPanel(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FANUC + Inspire 485 - Ensinar trajetoria")
        self.resize(850, 780)
        self.hand_pub = rospy.Publisher(
            "/pick_place/hand/joint_command", Float64MultiArray, queue_size=1)
        self.calibration_pub = rospy.Publisher(
            "/pick_place/hand/calibrate", String, queue_size=1)
        self.clear_errors_pub = rospy.Publisher(
            "/pick_place/hand/clear_errors", String, queue_size=1)
        self.arm_client = actionlib.SimpleActionClient(
            "/joint_trajectory_action", FollowJointTrajectoryAction)
        self.last_joints = None
        self.last_joint_stamp = 0.0
        self.points = []
        self.current_file = None
        self.trajectory_hotkeys = {}
        self._refreshing_table = False
        self.stop_requested = False
        self.signals = UiSignals()
        self.signals.status.connect(self.set_status)
        self.signals.busy.connect(self.set_busy)
        rospy.Subscriber("/joint_states", JointState, self.on_joint_state, queue_size=1)
        rospy.Subscriber("/pick_place/hand/state", String, self.on_hand_state, queue_size=10)
        self.pending_hand_command = False
        self.keyboard_monitor = KeyboardMonitor(self)
        self.keyboard_monitor.key_pressed.connect(self.execute_hotkey)
        self.build_ui()

    def build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.addWidget(QtWidgets.QLabel(
            "A pose gravada vem do robo real (/joint_states). "
            "Arrastar a mao nao move: use Aplicar mao."))

        hand_box = QtWidgets.QGroupBox("Mao Inspire 485")
        hand_layout = QtWidgets.QVBoxLayout(hand_box)
        self.sliders = []
        for name in AXES:
            row = QtWidgets.QHBoxLayout()
            label = QtWidgets.QLabel(name); label.setMinimumWidth(125)
            slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
            slider.setRange(0, 1000); slider.setValue(1000)
            value = QtWidgets.QSpinBox(); value.setRange(0, 1000); value.setValue(1000)
            slider.valueChanged.connect(value.setValue)
            value.valueChanged.connect(slider.setValue)
            row.addWidget(label); row.addWidget(slider, 1); row.addWidget(value)
            hand_layout.addLayout(row); self.sliders.append(slider)
        options = QtWidgets.QHBoxLayout()
        options.addWidget(QtWidgets.QLabel("Velocidade da mao"))
        self.hand_speed_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.hand_speed_slider.setRange(1, 1000); self.hand_speed_slider.setValue(100)
        self.hand_speed_slider.setMinimumWidth(180)
        self.speed = QtWidgets.QSpinBox(); self.speed.setRange(1, 1000); self.speed.setValue(100)
        self.hand_speed_slider.valueChanged.connect(self.speed.setValue)
        self.speed.valueChanged.connect(self.hand_speed_slider.setValue)
        options.addWidget(self.hand_speed_slider, 1); options.addWidget(self.speed)
        self.apply_hand_button = QtWidgets.QPushButton("Aplicar mao")
        self.apply_hand_button.clicked.connect(self.apply_hand)
        options.addWidget(self.apply_hand_button)
        self.calibrate_button = QtWidgets.QPushButton("Calibrar forca")
        self.calibrate_button.clicked.connect(self.calibrate_hand)
        options.addWidget(self.calibrate_button)
        self.clear_errors_button = QtWidgets.QPushButton("Limpar erros / reconectar")
        self.clear_errors_button.clicked.connect(self.clear_hand_errors)
        options.addWidget(self.clear_errors_button); options.addStretch(1)
        hand_layout.addLayout(options); root.addWidget(hand_box)

        trajectory_box = QtWidgets.QGroupBox("Trajetoria atual")
        trajectory_layout = QtWidgets.QHBoxLayout(trajectory_box)
        trajectory_layout.addWidget(QtWidgets.QLabel("Nome"))
        self.trajectory_name = QtWidgets.QLineEdit("Trajetoria")
        trajectory_layout.addWidget(self.trajectory_name, 1)
        trajectory_layout.addWidget(QtWidgets.QLabel("Tecla para executar inteira"))
        self.trajectory_key = QtWidgets.QLineEdit()
        self.trajectory_key.setMaxLength(1); self.trajectory_key.setFixedWidth(36)
        self.trajectory_key.setPlaceholderText("A")
        trajectory_layout.addWidget(self.trajectory_key)
        root.addWidget(trajectory_box)

        teach_box = QtWidgets.QGroupBox("Pontos ensinados")
        teach_layout = QtWidgets.QVBoxLayout(teach_box)
        add_row = QtWidgets.QHBoxLayout()
        add_row.addWidget(QtWidgets.QLabel("Nome"))
        self.point_name = QtWidgets.QLineEdit(); self.point_name.setPlaceholderText("Ex.: aproximacao")
        add_row.addWidget(self.point_name, 1)
        add_row.addWidget(QtWidgets.QLabel("Pausa (s)"))
        self.dwell = QtWidgets.QDoubleSpinBox(); self.dwell.setRange(0, 30); self.dwell.setValue(0.5)
        add_row.addWidget(self.dwell)
        self.capture_button = QtWidgets.QPushButton("Gravar ponto atual")
        self.capture_button.clicked.connect(self.capture_point)
        add_row.addWidget(self.capture_button); teach_layout.addLayout(add_row)

        self.table = QtWidgets.QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            ["#", "Nome", "J1", "J2", "J3", "J4", "J5", "J6", "Pausa"])
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.DoubleClicked |
                                   QtWidgets.QAbstractItemView.EditKeyPressed)
        self.table.itemChanged.connect(self.on_table_item_changed)
        teach_layout.addWidget(self.table)
        edit_row = QtWidgets.QHBoxLayout()
        for text, slot in (("Subir", self.move_up), ("Descer", self.move_down),
                           ("Remover", self.remove_point), ("Limpar", self.clear_points)):
            button = QtWidgets.QPushButton(text); button.clicked.connect(slot); edit_row.addWidget(button)
        edit_row.addStretch(1); teach_layout.addLayout(edit_row); root.addWidget(teach_box, 1)

        files = QtWidgets.QHBoxLayout()
        save = QtWidgets.QPushButton("Salvar trajetoria..."); save.clicked.connect(self.save_file)
        load = QtWidgets.QPushButton("Carregar trajetoria..."); load.clicked.connect(self.load_file)
        files.addWidget(save); files.addWidget(load); files.addStretch(1); root.addLayout(files)

        motion = QtWidgets.QHBoxLayout()
        self.enable = QtWidgets.QCheckBox("Habilitar movimento fisico")
        motion.addWidget(self.enable)
        motion.addWidget(QtWidgets.QLabel("Velocidade FANUC"))
        self.robot_speed_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.robot_speed_slider.setRange(1, 100)
        self.robot_speed_slider.setValue(DEFAULT_ROBOT_SPEED_PERCENT)
        self.robot_speed_slider.setMinimumWidth(150)
        self.robot_speed = QtWidgets.QSpinBox(); self.robot_speed.setRange(1, 100)
        self.robot_speed.setValue(DEFAULT_ROBOT_SPEED_PERCENT); self.robot_speed.setSuffix(" %")
        self.robot_speed_slider.valueChanged.connect(self.robot_speed.setValue)
        self.robot_speed.valueChanged.connect(self.robot_speed_slider.setValue)
        motion.addWidget(self.robot_speed_slider, 1); motion.addWidget(self.robot_speed)
        self.loop_checkbox = QtWidgets.QCheckBox("Loop")
        motion.addWidget(self.loop_checkbox)
        self.initial_button = QtWidgets.QPushButton("Ir para pose inicial")
        self.initial_button.clicked.connect(self.go_initial); motion.addWidget(self.initial_button)
        self.play_button = QtWidgets.QPushButton("Reproduzir trajetoria")
        self.play_button.clicked.connect(self.play); motion.addWidget(self.play_button)
        self.stop_button = QtWidgets.QPushButton("Parar apos o ponto atual")
        self.stop_button.clicked.connect(self.request_stop); self.stop_button.setEnabled(False)
        motion.addWidget(self.stop_button); root.addLayout(motion)
        keyboard_row = QtWidgets.QHBoxLayout()
        self.keyboard_button = QtWidgets.QPushButton("Abrir monitor de teclado")
        self.keyboard_button.clicked.connect(self.open_keyboard_monitor)
        keyboard_row.addWidget(self.keyboard_button)
        keyboard_row.addWidget(QtWidgets.QLabel(
            "O monitor executa a trajetoria inteira e so funciona com movimento fisico habilitado."))
        keyboard_row.addStretch(1); root.addLayout(keyboard_row)
        self.status = QtWidgets.QLabel("Aguardando /joint_states...")
        self.status.setWordWrap(True); root.addWidget(self.status)

    def on_joint_state(self, message):
        values = dict(zip(message.name, message.position))
        if all(name in values for name in JOINTS):
            self.last_joints = [float(values[name]) for name in JOINTS]
            self.last_joint_stamp = time.time()

    def current_hand(self):
        return [slider.value() for slider in self.sliders]

    def apply_hand(self):
        if not self.enable.isChecked():
            self.set_status("Bloqueado: marque Habilitar movimento fisico")
            return
        self.publish_hand(self.current_hand(), self.speed.value())
        self.pending_hand_command = True
        self.set_status("Comando da mao enviado; aguardando confirmacao...")

    def on_hand_state(self, message):
        state = message.data.strip()
        if state == "JOINT_COMMAND_SENT":
            self.pending_hand_command = False
            self.signals.status.emit("Mao confirmou o comando")
        elif state.startswith("FAULT:") or state.startswith("REJECTED_"):
            self.pending_hand_command = False
            self.signals.status.emit("Falha da mao: {}".format(state))
        elif state == "CALIBRATION_STARTED":
            self.signals.status.emit("Calibrando: mantenha todos os dedos sem carga...")
        elif state == "CALIBRATION_DONE":
            self.signals.status.emit("Calibracao da mao concluida")
        elif state == "CLEAR_ERRORS_STARTED":
            self.signals.status.emit("Limpando falhas e reconectando a mao...")
        elif state.startswith("CLEAR_ERRORS_DONE:"):
            self.signals.status.emit(
                "Falhas limpas; mao reconectada em {}".format(
                    state.split(":", 1)[1]))
        elif state == "DRY_RUN_CLEAR_ERRORS":
            self.signals.status.emit("Limpeza simulada: driver da mao esta em dry-run")

    def calibrate_hand(self):
        if not self.enable.isChecked():
            self.set_status("Bloqueado: marque Habilitar movimento fisico")
            return
        answer = QtWidgets.QMessageBox.warning(
            self, "Calibrar sensores de forca",
            "A mao movera todos os dedos por cerca de 6 segundos.\n\n"
            "Confirme que a mao esta totalmente sem carga e sem tocar objetos.",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No)
        if answer == QtWidgets.QMessageBox.Yes:
            self.calibration_pub.publish(String(data="CALIBRATE_FORCE_NO_LOAD"))
            self.set_status("Solicitando calibracao...")

    def clear_hand_errors(self):
        if not self.enable.isChecked():
            self.set_status("Bloqueado: marque Habilitar movimento fisico")
            return
        self.clear_errors_pub.publish(String(data="CLEAR_ERRORS_AND_RECONNECT"))
        self.set_status("Solicitando limpeza de falhas e reconexao...")

    def publish_hand(self, hand, speed):
        self.hand_pub.publish(Float64MultiArray(data=list(hand) + [int(speed)]))

    def capture_point(self):
        if self.last_joints is None or time.time() - self.last_joint_stamp > 2.0:
            self.set_status("Nao gravei: /joint_states ausente ou desatualizado")
            return
        name = self.point_name.text().strip() or "Ponto {}".format(len(self.points) + 1)
        self.points.append({"name": name, "robot_rad": list(self.last_joints),
                            "hand": self.current_hand(), "hand_speed": self.speed.value(),
                            "dwell": self.dwell.value()})
        self.point_name.clear(); self.refresh_table()
        self.set_status("Ponto gravado: {}".format(name))

    def refresh_table(self):
        self._refreshing_table = True
        self.table.setRowCount(len(self.points))
        for row, point in enumerate(self.points):
            values = [row + 1, point["name"]] + ["{:.2f}".format(math.degrees(v))
                     for v in point["robot_rad"]] + ["{:.1f}".format(point["dwell"])]
            for col, value in enumerate(values):
                item = QtWidgets.QTableWidgetItem(str(value))
                if col != 8:
                    item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self._refreshing_table = False

    def on_table_item_changed(self, item):
        if self._refreshing_table or item.row() >= len(self.points):
            return
        row = item.row()
        if item.column() == 8:
            try:
                dwell = float(item.text().replace(",", "."))
                if dwell < 0 or dwell > 30:
                    raise ValueError
            except ValueError:
                self.set_status("Pausa invalida: use 0 a 30 segundos")
                self.refresh_table(); return
            self.points[row]["dwell"] = dwell
            self._refreshing_table = True
            item.setText("{:.1f}".format(dwell))
            self._refreshing_table = False
            self.set_status("Pausa do ponto {} atualizada".format(row + 1))

    def selected_row(self):
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def move_up(self): self.move_selected(-1)
    def move_down(self): self.move_selected(1)

    def move_selected(self, delta):
        row = self.selected_row(); other = row + delta
        if row < 0 or other < 0 or other >= len(self.points): return
        self.points[row], self.points[other] = self.points[other], self.points[row]
        self.refresh_table(); self.table.selectRow(other)

    def remove_point(self):
        row = self.selected_row()
        if row >= 0: self.points.pop(row); self.refresh_table()

    def clear_points(self):
        if self.points and QtWidgets.QMessageBox.question(
                self, "Limpar", "Remover todos os pontos?") == QtWidgets.QMessageBox.Yes:
            self.points = []; self.refresh_table()

    def open_keyboard_monitor(self):
        self.refresh_trajectory_hotkeys()
        self.keyboard_monitor.set_mappings(list(self.trajectory_hotkeys.values()))
        self.keyboard_monitor.show()
        self.keyboard_monitor.raise_()
        self.keyboard_monitor.activateWindow()

    def execute_hotkey(self, key):
        if not self.enable.isChecked():
            self.set_status("Tecla {} bloqueada: habilite movimento fisico".format(key))
            return
        if self.stop_button.isEnabled():
            self.set_status("Tecla {} ignorada: movimento em andamento".format(key))
            return
        trajectory = self.trajectory_hotkeys.get(key)
        if trajectory is None:
            self.set_status("Nenhuma trajetoria associada a tecla {}".format(key))
            return
        targets = [(p["name"], p["robot_rad"], p) for p in trajectory["points"]]
        self.set_status("Tecla {}: executando {}".format(key, trajectory["name"]))
        self.start_worker(self.run_targets, targets, self.loop_checkbox.isChecked(),
                          self.robot_speed.value())

    @staticmethod
    def trajectories_dir():
        return os.path.expanduser("~/fanuc_pick_trajectories")

    def refresh_trajectory_hotkeys(self):
        mappings = {}
        directory = self.trajectories_dir()
        os.makedirs(directory, exist_ok=True)
        for filename in sorted(os.listdir(directory)):
            if not filename.lower().endswith(".json"):
                continue
            path = os.path.join(directory, filename)
            try:
                with open(path, "r", encoding="utf-8") as stream:
                    document = json.load(stream)
                if (document.get("format") != "fanuc_pick_trajectory" or
                        document.get("joint_names") != list(JOINTS)):
                    continue
                key = str(document.get("hotkey", "")).strip().upper()
                if len(key) != 1 or key in mappings:
                    continue
                points = document.get("points", [])
                for point in points:
                    self.validate_point(point)
                if points:
                    mappings[key] = {
                        "hotkey": key,
                        "name": document.get("name") or os.path.splitext(filename)[0],
                        "path": path,
                        "points": points,
                    }
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                continue
        current_key = self.trajectory_key.text().strip().upper()
        if len(current_key) == 1 and self.points:
            mappings[current_key] = {
                "hotkey": current_key,
                "name": self.trajectory_name.text().strip() or "Trajetoria atual",
                "path": self.current_file,
                "points": list(self.points),
            }
        self.trajectory_hotkeys = mappings
        self.keyboard_monitor.set_mappings(list(mappings.values()))

    def trajectory_document(self):
        return {"format": "fanuc_pick_trajectory", "version": 2,
                "name": self.trajectory_name.text().strip() or "Trajetoria",
                "hotkey": self.trajectory_key.text().strip().upper(),
                "joint_names": list(JOINTS), "points": self.points}

    def save_file(self):
        default_dir = self.trajectories_dir()
        os.makedirs(default_dir, exist_ok=True)
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Salvar trajetoria", os.path.join(default_dir, "trajetoria.json"), "JSON (*.json)")
        if not path: return
        if not path.lower().endswith(".json"): path += ".json"
        hotkey = self.trajectory_key.text().strip().upper()
        if len(hotkey) > 1 or (hotkey and not hotkey.isprintable()):
            self.set_status("Tecla invalida: use um unico caractere")
            return
        conflict = self.find_hotkey_conflict(hotkey, path)
        if conflict:
            QtWidgets.QMessageBox.critical(
                self, "Tecla em uso",
                "A tecla {} ja pertence a {}".format(hotkey, conflict))
            return
        with open(path, "w", encoding="utf-8") as stream:
            json.dump(self.trajectory_document(), stream, indent=2, ensure_ascii=False)
        self.current_file = path
        self.refresh_trajectory_hotkeys()
        self.set_status("Salvo em {}".format(path))

    def find_hotkey_conflict(self, hotkey, target_path):
        if not hotkey:
            return None
        directory = self.trajectories_dir()
        if not os.path.isdir(directory):
            return None
        target_path = os.path.abspath(target_path)
        for filename in os.listdir(directory):
            path = os.path.abspath(os.path.join(directory, filename))
            if path == target_path or not filename.lower().endswith(".json"):
                continue
            try:
                with open(path, "r", encoding="utf-8") as stream:
                    document = json.load(stream)
                if str(document.get("hotkey", "")).strip().upper() == hotkey:
                    return document.get("name") or filename
            except (OSError, TypeError, json.JSONDecodeError):
                continue
        return None

    def load_file(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Carregar trajetoria", os.path.expanduser("~/fanuc_pick_trajectories"), "JSON (*.json)")
        if not path: return
        try:
            with open(path, "r", encoding="utf-8") as stream: document = json.load(stream)
            if document.get("format") != "fanuc_pick_trajectory" or document.get("joint_names") != list(JOINTS):
                raise ValueError("formato ou juntas incompativeis")
            points = document["points"]
            for point in points: self.validate_point(point)
            hotkey = str(document.get("hotkey", "")).strip().upper()
            if len(hotkey) > 1: raise ValueError("tecla da trajetoria invalida")
            self.points = points
            self.current_file = path
            self.trajectory_name.setText(
                str(document.get("name") or os.path.splitext(os.path.basename(path))[0]))
            self.trajectory_key.setText(hotkey)
            self.refresh_table(); self.refresh_trajectory_hotkeys()
            self.set_status("Carregado: {}".format(path))
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            QtWidgets.QMessageBox.critical(self, "Erro ao carregar", str(exc))

    @staticmethod
    def validate_point(point):
        if len(point["robot_rad"]) != 6 or len(point["hand"]) != 6: raise ValueError("ponto incompleto")
        if any(not math.isfinite(float(v)) for v in point["robot_rad"]): raise ValueError("junta invalida")
        if any(int(v) < 0 or int(v) > 1000 for v in point["hand"]): raise ValueError("mao invalida")

    def confirm_motion(self, description):
        if not self.enable.isChecked():
            self.set_status("Bloqueado: marque Habilitar movimento fisico"); return False
        return QtWidgets.QMessageBox.warning(
            self, "Confirmar movimento fisico",
            description + "\n\nMantenha a celula livre e a parada de emergencia acessivel.",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes

    def go_initial(self):
        if self.confirm_motion("Mover o FANUC para a pose inicial [0, 0, -45, 0, 45, 0] graus?"):
            self.start_worker(
                self.run_targets,
                [("Pose inicial", [math.radians(v) for v in INITIAL_DEG], None)],
                False, self.robot_speed.value())

    def play(self):
        if not self.points: self.set_status("Nenhum ponto gravado"); return
        if self.confirm_motion("Reproduzir {} pontos na ordem da tabela?".format(len(self.points))):
            targets = [(p["name"], p["robot_rad"], p) for p in self.points]
            self.start_worker(self.run_targets, targets, self.loop_checkbox.isChecked(),
                              self.robot_speed.value())

    def start_worker(self, function, *arguments):
        self.stop_requested = False; self.set_busy(True)
        threading.Thread(target=function, args=arguments, daemon=True).start()

    def request_stop(self):
        self.stop_requested = True
        self.arm_client.cancel_goal()
        self.set_status("Parada solicitada ao controlador")

    @staticmethod
    def segment_duration(start, target, speed_percent):
        speed_percent = max(1, min(100, int(speed_percent)))
        scale = speed_percent / 100.0
        # The cosine profile peaks at pi/2 times its average velocity.
        velocity_limited = max(
            (math.pi / 2.0) * abs(goal - current) / (limit * scale)
            for current, goal, limit in zip(start, target, JOINT_MAX_VELOCITIES))
        operator_floor = MIN_SEGMENT_DURATION_AT_FULL_SPEED / scale
        return max(operator_floor, velocity_limited)

    def build_trajectory(self, start, target, duration, steps=None):
        if steps is None:
            # Match the approximately 40 Hz FANUC feedback/streaming rate.
            steps = min(2000, max(10, int(math.ceil(duration * 40.0))))
        trajectory = JointTrajectory(); trajectory.joint_names = list(JOINTS)
        trajectory.header.stamp = rospy.Time.now() + rospy.Duration(0.5)
        for index in range(steps + 1):
            ratio = index / float(steps); smooth = 0.5 * (1.0 - math.cos(math.pi * ratio))
            point = JointTrajectoryPoint()
            point.positions = [a + (b - a) * smooth for a, b in zip(start, target)]
            point.time_from_start = rospy.Duration(duration * ratio); trajectory.points.append(point)
        return trajectory

    def read_joints(self, timeout=3.0):
        message = rospy.wait_for_message("/joint_states", JointState, timeout=timeout)
        values = dict(zip(message.name, message.position))
        return [values[name] for name in JOINTS]

    def run_targets(self, targets, loop=False, speed_percent=DEFAULT_ROBOT_SPEED_PERCENT):
        try:
            cycle = 0
            while not self.stop_requested:
                cycle += 1
                for index, (name, target, point) in enumerate(targets):
                    if self.stop_requested: break
                    start = self.read_joints()
                    duration = self.segment_duration(start, target, speed_percent)
                    self.signals.status.emit(
                        "Movendo {}/{}: {} | velocidade {}% | {:.2f}s{}".format(
                            index + 1, len(targets), name, speed_percent, duration,
                            " | loop {}".format(cycle) if loop else ""))
                    already_on_target = max(abs(a - b) for a, b in zip(
                        start, target)) <= math.radians(1.0)
                    if not already_on_target:
                        if not self.arm_client.wait_for_server(rospy.Duration(3.0)):
                            raise RuntimeError("controlador de trajetoria indisponivel")
                        goal = FollowJointTrajectoryGoal()
                        goal.trajectory = self.build_trajectory(
                            start, target, duration=duration)
                        self.arm_client.send_goal(goal)
                        started = time.time()
                        stable_samples = 0
                        timeout = max(60.0, duration + 30.0)
                        while time.time() - started < timeout and not rospy.is_shutdown():
                            state = self.arm_client.get_state()
                            if state == GoalStatus.SUCCEEDED:
                                break
                            if state not in (GoalStatus.PENDING, GoalStatus.ACTIVE):
                                raise RuntimeError(
                                    "controlador interrompeu {} (estado {})".format(name, state))
                            current = self.read_joints()
                            on_target = max(abs(a - b) for a, b in zip(
                                current, target)) <= math.radians(1.0)
                            if (time.time() - started >= duration +
                                    CONTROLLER_SETTLE_TIME and on_target):
                                stable_samples += 1
                            else:
                                stable_samples = 0
                            if stable_samples >= 5:
                                self.arm_client.cancel_goal()
                                self.arm_client.wait_for_result(rospy.Duration(2.0))
                                time.sleep(1.0)
                                break
                            time.sleep(0.1)
                        else:
                            self.arm_client.cancel_goal()
                            raise RuntimeError("timeout esperando o FANUC em {}".format(name))
                    if point is not None:
                        self.publish_hand(point["hand"], point["hand_speed"])
                        time.sleep(float(point["dwell"]))
                if not loop:
                    break
            self.signals.status.emit("Reproducao interrompida" if self.stop_requested else "Trajetoria concluida")
        except Exception as exc:
            self.signals.status.emit("FALHA: {}".format(exc))
        finally:
            self.signals.busy.emit(False)

    @QtCore.pyqtSlot(bool)
    def set_busy(self, busy):
        self.play_button.setEnabled(not busy); self.initial_button.setEnabled(not busy)
        self.capture_button.setEnabled(not busy); self.stop_button.setEnabled(busy)

    @QtCore.pyqtSlot(str)
    def set_status(self, text): self.status.setText(text)


if __name__ == "__main__":
    rospy.init_node("fanuc_inspire_teach_gui", anonymous=True, disable_signals=True)
    app = QtWidgets.QApplication(sys.argv)
    window = TeachPanel(); window.show()
    timer = QtCore.QTimer(); timer.timeout.connect(lambda: app.quit() if rospy.is_shutdown() else None)
    timer.start(200)
    raise SystemExit(app.exec_())
