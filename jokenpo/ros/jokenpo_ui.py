#!/usr/bin/env python3
import threading
import tkinter as tk
import shutil
import subprocess

import rospy
from std_msgs.msg import Empty, String


rospy.init_node("jokenpo_ui", anonymous=False)


def _beep(freq, duration):
    play = shutil.which("play")
    powershell = shutil.which("powershell.exe")
    if play:
        command = [play, "-q", "-n", "synth", str(duration / 1000), "sine", str(freq)]
    elif powershell:
        command = [powershell, "-c", f"[console]::beep({freq},{duration})"]
    else:
        return
    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _play_sound(name):
    if name == "prepare":
        _beep(440, 200)
    elif name == "jo":
        _beep(330, 350)
    elif name == "ken":
        _beep(523, 350)
    elif name == "po":
        _beep(880, 500)
    elif name == "jokenpo":
        _beep(660, 200)
        import time
        time.sleep(0.25)
        _beep(880, 300)


class JokenpoUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Jokenpo")
        self.root.geometry("1100x650")
        self.root.minsize(900, 520)
        self.root.configure(bg="#111827")

        self.state = "READY_JOKENPO"
        self.countdown_token = 0

        self.space_pub = rospy.Publisher("/jokenpo/space_pressed", Empty, queue_size=1)
        self.play_pub = rospy.Publisher("/jokenpo/play_now", Empty, queue_size=1)
        rospy.Subscriber("/jokenpo/robot_state", String, self.on_robot_state)
        rospy.Subscriber("/Acao_Mao", String, self.on_acao_mao)

        self.acao_detectada = "---"

        self.title_label = tk.Label(
            self.root,
            text="JOKENP\u00d4 - Aperte espa\u00e7o para jogar",
            fg="#f8fafc",
            bg="#111827",
            font=("DejaVu Sans", 40, "bold"),
            wraplength=900,
            justify="center",
        )
        self.title_label.pack(expand=True, fill="both", padx=48, pady=(90, 24))

        self.subtitle_label = tk.Label(
            self.root,
            text="Aguardando comando do rob\u00f4",
            fg="#cbd5e1",
            bg="#111827",
            font=("DejaVu Sans", 20),
        )
        self.subtitle_label.pack(pady=(0, 24))

        self.acao_label = tk.Label(
            self.root,
            text="",
            fg="#facc15",
            bg="#111827",
            font=("DejaVu Sans", 16),
        )
        self.acao_label.pack(pady=(0, 24))

        self.root.bind_all("<space>", self.on_space_pressed)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self.focus_window)

    def focus_window(self):
        try:
            self.root.focus_force()
        except tk.TclError:
            pass

    def set_theme(self, background, foreground, title, subtitle):
        self.root.configure(bg=background)
        self.title_label.configure(text=title, fg=foreground, bg=background)
        self.subtitle_label.configure(text=subtitle, fg=foreground, bg=background)

    def on_acao_mao(self, msg):
        self.acao_detectada = msg.data.upper()
        if self.state in ("IA_PREPARE", "COUNTDOWN", "AT_JOKENPO"):
            self.acao_label.configure(text=f"Humano: {self.acao_detectada}")

    def set_ready(self):
        self.state = "READY_JOKENPO"
        self.countdown_token += 1
        self.set_theme(
            "#111827",
            "#f8fafc",
            "JOKENP\u00d4 IMBAT\u00cdVEL",
            "Aparte espa\u00e7o para jogar",
        )
        self.acao_label.configure(text="", bg="#111827")

    def set_booting(self):
        self.state = "BOOTING"
        self.countdown_token += 1
        self.set_theme(
            "#0f172a",
            "#cbd5e1",
            "Inicializando...",
            "Aguardando o rob\u00f4 ficar pronto",
        )

    def set_prepare(self):
        self.state = "IA_PREPARE"
        self.countdown_token += 1
        self.set_theme(
            "#7c2d12",
            "#ffedd5",
            "Prepare-se",
            "Jogue ao sinal do P\u00d4",
        )
        self.acao_label.configure(text="", bg="#7c2d12")
        _play_sound("prepare")

    def start_countdown(self):
        self.state = "COUNTDOWN"
        self.countdown_token += 1
        token = self.countdown_token
        self.set_theme(
            "#111827",
            "#f8fafc",
            "JO",
            "",
        )
        self.acao_label.configure(text="", bg="#111827")
        _play_sound("jo")
        self.root.after(1000, lambda: self.show_ken(token))

    def show_ken(self, token):
        if token != self.countdown_token:
            return
        self.set_theme(
            "#111827",
            "#f8fafc",
            "KEN",
            "",
        )
        _play_sound("ken")
        self.root.after(1000, lambda: self.show_po(token))

    def show_po(self, token):
        if token != self.countdown_token:
            return
        self.set_theme(
            "#16a34a",
            "#ffffff",
            "P\u00d4",
            "AGORA!",
        )
        self.acao_label.configure(
            text=f"Humano: {self.acao_detectada}",
            fg="#ffffff",
            bg="#16a34a",
        )
        _play_sound("po")
        try:
            self.play_pub.publish(Empty())
        except rospy.ROSException:
            pass

    def set_robot_at_jokenpo(self):
        self.state = "AT_JOKENPO"
        self.set_theme(
            "#16a34a",
            "#ffffff",
            "JOKENP\u00d4",
            "Rodada conclu\u00edda",
        )

    def on_robot_state(self, msg):
        state = msg.data
        self.root.after(0, lambda: self.handle_robot_state(state))

    def handle_robot_state(self, state):
        if state == "READY_JOKENPO":
            self.set_ready()
        elif state == "IA_PREPARE":
            self.set_prepare()
        elif state == "AT_ZERO":
            self.start_countdown()
        elif state == "AT_JOKENPO":
            self.set_robot_at_jokenpo()

    def on_space_pressed(self, _event):
        if self.state != "READY_JOKENPO":
            return "break"

        try:
            self.space_pub.publish(Empty())
        except rospy.ROSException:
            pass

        self.set_prepare()
        return "break"

    def on_close(self):
        self.root.destroy()

    def run(self):
        self.set_ready()
        self.root.mainloop()


def main():
    ui = JokenpoUI()
    ui.run()


if __name__ == "__main__":
    main()
