from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

_BOOT_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
_TCL_DIR = _BOOT_ROOT / "_tcl_data"
_TK_DIR = _BOOT_ROOT / "_tk_data"
if not _TCL_DIR.exists():
    _TCL_DIR = _BOOT_ROOT / "tcl8.6"
if not _TK_DIR.exists():
    _TK_DIR = _BOOT_ROOT / "tk8.6"
if _TCL_DIR.exists():
    os.environ.setdefault("TCL_LIBRARY", str(_TCL_DIR))
if _TK_DIR.exists():
    os.environ.setdefault("TK_LIBRARY", str(_TK_DIR))

import tkinter as tk
from tkinter import messagebox, ttk


SOURCE_ROOT = Path(__file__).resolve().parent
RUNTIME_ROOT = Path(getattr(sys, "_MEIPASS", SOURCE_ROOT))
CPP_SOURCE = SOURCE_ROOT / "main.cpp"
ENGINE_EXE = RUNTIME_ROOT / "dart_engine.exe"
BOARD_IMAGE = RUNTIME_ROOT / "Dart_board.png"
ICON_IMAGE = RUNTIME_ROOT / "bunting.png"
GUINNESS_IMAGE = RUNTIME_ROOT / "guinness.png"
BOARD_SIZE = 320
CANVAS_WIDTH = 420
CANVAS_HEIGHT = 430
BOARD_OFFSET_X = 100
LAUNCH_Y = 366
MIN_LAUNCH_X = 28
MAX_LAUNCH_X = BOARD_SIZE - 28
MIN_ANGLE = -70
MAX_ANGLE = 70
POSITION_STEP = 8
ANGLE_STEP = 3
CHARGE_TICK_MS = 16
CHARGE_SPEED = 2.4
PALETTE = [
    "#d62828",
    "#1d4ed8",
    "#15803d",
    "#c2410c",
    "#7c3aed",
    "#0f766e",
]


class DartsApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Bunting Darts - Let's go, baby!")
        self.root.resizable(False, False)

        self.icon_image = tk.PhotoImage(file=str(ICON_IMAGE)) if ICON_IMAGE.exists() else None
        if self.icon_image is not None:
            self.root.iconphoto(True, self.icon_image)

        self.engine: subprocess.Popen[str] | None = None
        self.state: dict | None = None
        self.player_colors: dict[str, str] = {}
        self.marker_groups: list[tuple[int, int, int]] = []
        self.charge_job: str | None = None
        self.charging = False
        self.charge_value = 0.0
        self.charge_direction = 1.0
        self.launch_x = 160.0
        self.angle_deg = 0.0

        self.board_image = tk.PhotoImage(file=str(BOARD_IMAGE))
        self.guinness_image = tk.PhotoImage(file=str(GUINNESS_IMAGE)).subsample(4, 4) if GUINNESS_IMAGE.exists() else None

        self.names_var = tk.StringVar(value="Alice, Bob")
        self.status_var = tk.StringVar(value="Press New Game, then use arrow keys and hold Space.")
        self.current_var = tk.StringVar(value="Current player: -")
        self.finished_var = tk.StringVar(value="Finished order: -")
        self.last_hit_var = tk.StringVar(value="Last throw: -")
        self.control_var = tk.StringVar(value="")

        self._build_ui()
        self._bind_keys()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.start_new_game()

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=12)
        container.grid(row=0, column=0, sticky="nsew")

        left = ttk.Frame(container)
        left.grid(row=0, column=0, padx=(0, 16), sticky="n")

        right = ttk.Frame(container)
        right.grid(row=0, column=1, sticky="n")

        ttk.Label(left, text="Arrow keys aim, hold Space to charge, release to throw").grid(
            row=0, column=0, sticky="w", pady=(0, 8)
        )

        self.canvas = tk.Canvas(
            left,
            width=CANVAS_WIDTH,
            height=CANVAS_HEIGHT,
            highlightthickness=1,
            highlightbackground="#2f2f2f",
            bg="#f3f0e8",
        )
        self.canvas.grid(row=1, column=0)
        self.canvas.create_rectangle(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT, fill="#d8ccb5", outline="")
        self.canvas.create_image(BOARD_OFFSET_X, 0, anchor="nw", image=self.board_image)
        if self.guinness_image is not None:
            self.canvas.create_rectangle(8, 14, 94, 56, fill="#f1e1bb", outline="#5c3414", width=2)
            self.canvas.create_text(
                51,
                35,
                text="The\nBunting \nArms",
                fill="#40220f",
                justify="center",
                font=("Georgia", 10, "bold"),
            )
            self.canvas.create_image(8, 64, anchor="nw", image=self.guinness_image)
        self.canvas.create_rectangle(0, BOARD_SIZE, CANVAS_WIDTH, CANVAS_HEIGHT, fill="#151515", outline="")
        self.canvas.create_text(
            BOARD_OFFSET_X + 160,
            343,
            text="Throw line",
            fill="#d6d6d6",
            font=("Segoe UI", 10, "bold"),
        )
        self.canvas.create_line(BOARD_OFFSET_X + 18, 352, BOARD_OFFSET_X + 302, 352, fill="#f59e0b", width=3)

        ttk.Label(right, text="Players (comma separated)").grid(row=0, column=0, sticky="w")
        ttk.Entry(right, textvariable=self.names_var, width=30).grid(row=1, column=0, sticky="ew", pady=(4, 10))
        ttk.Button(right, text="New Game", command=self.start_new_game).grid(row=2, column=0, sticky="ew", pady=(0, 12))

        ttk.Label(right, textvariable=self.current_var, font=("Segoe UI", 11, "bold")).grid(
            row=3, column=0, sticky="w", pady=(0, 6)
        )
        ttk.Label(right, textvariable=self.control_var, wraplength=260, justify="left").grid(
            row=4, column=0, sticky="w", pady=(0, 8)
        )
        ttk.Label(right, textvariable=self.last_hit_var, wraplength=260, justify="left").grid(
            row=5, column=0, sticky="w", pady=(0, 8)
        )

        ttk.Label(right, text="Charge bar").grid(row=6, column=0, sticky="w")
        self.charge_canvas = tk.Canvas(right, width=260, height=34, highlightthickness=1, highlightbackground="#444444")
        self.charge_canvas.grid(row=7, column=0, sticky="ew", pady=(6, 12))
        self.charge_canvas.create_rectangle(0, 0, 88, 34, fill="#16a34a", outline="")
        self.charge_canvas.create_rectangle(88, 0, 188, 34, fill="#f59e0b", outline="")
        self.charge_canvas.create_rectangle(188, 0, 260, 34, fill="#dc2626", outline="")
        self.charge_canvas.create_text(43, 17, text="Green", fill="white", font=("Segoe UI", 9, "bold"))
        self.charge_canvas.create_text(138, 17, text="Orange", fill="white", font=("Segoe UI", 9, "bold"))
        self.charge_canvas.create_text(224, 17, text="Red", fill="white", font=("Segoe UI", 9, "bold"))
        self.charge_indicator = self.charge_canvas.create_line(0, 0, 0, 34, fill="white", width=4)

        self.score_table = ttk.Treeview(right, columns=("name", "remaining", "state"), show="headings", height=8)
        self.score_table.heading("name", text="Player")
        self.score_table.heading("remaining", text="Remaining")
        self.score_table.heading("state", text="State")
        self.score_table.column("name", width=100, anchor="w")
        self.score_table.column("remaining", width=80, anchor="center")
        self.score_table.column("state", width=80, anchor="w")
        self.score_table.grid(row=8, column=0, sticky="ew")

        ttk.Label(right, textvariable=self.finished_var, wraplength=260, justify="left").grid(
            row=9, column=0, sticky="w", pady=(10, 8)
        )
        ttk.Label(right, textvariable=self.status_var, wraplength=260, justify="left").grid(
            row=10, column=0, sticky="w"
        )

        self.launcher_shadow = self.canvas.create_oval(0, 0, 0, 0, fill="#0d0d0d", outline="")
        self.guide_line = self.canvas.create_line(0, 0, 0, 0, fill="#60a5fa", width=3)
        self.launcher_dot = self.canvas.create_oval(0, 0, 0, 0, fill="#f59e0b", outline="#fff7d6", width=2)
        self.update_charge_display()
        self.redraw_aimer()

    def _bind_keys(self) -> None:
        self.root.bind("<Left>", self.on_left)
        self.root.bind("<Right>", self.on_right)
        self.root.bind("<Up>", self.on_up)
        self.root.bind("<Down>", self.on_down)
        self.root.bind("<KeyPress-space>", self.on_space_press)
        self.root.bind("<KeyRelease-space>", self.on_space_release)

    def ensure_engine_built(self) -> None:
        if getattr(sys, "frozen", False):
            if not ENGINE_EXE.exists():
                raise RuntimeError("Bundled C++ engine is missing.")
            return

        if ENGINE_EXE.exists() and ENGINE_EXE.stat().st_mtime >= CPP_SOURCE.stat().st_mtime:
            return

        result = subprocess.run(
            ["g++", "-std=c++17", "-O2", str(CPP_SOURCE), "-o", str(ENGINE_EXE)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "g++ failed to build the engine.")

    def start_engine(self) -> None:
        self.stop_engine()
        self.ensure_engine_built()
        self.engine = subprocess.Popen(
            [str(ENGINE_EXE), "--protocol"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

    def stop_engine(self) -> None:
        if self.engine is None:
            return

        process = self.engine
        self.engine = None

        try:
            if process.stdin:
                process.stdin.write("QUIT\n")
                process.stdin.flush()
        except OSError:
            pass

        with suppress(ProcessLookupError, OSError):
            process.terminate()

        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            with suppress(ProcessLookupError, OSError):
                process.kill()
            with suppress(subprocess.TimeoutExpired, OSError):
                process.wait(timeout=1)

        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                with suppress(OSError, ValueError):
                    stream.close()

    def send_command(self, command: str) -> dict:
        if self.engine is None or self.engine.stdin is None or self.engine.stdout is None:
            raise RuntimeError("Engine is not running.")

        self.engine.stdin.write(command + "\n")
        self.engine.stdin.flush()

        response_line = self.engine.stdout.readline()
        if not response_line:
            stderr_text = ""
            if self.engine.stderr:
                stderr_text = self.engine.stderr.read().strip()
            raise RuntimeError(stderr_text or "Engine did not return a response.")

        response = json.loads(response_line)
        if not response.get("ok", False):
            raise RuntimeError(response.get("message", "Unknown engine error."))
        return response

    def start_new_game(self) -> None:
        names = [name.strip() for name in self.names_var.get().split(",") if name.strip()]
        if not names:
            messagebox.showerror("Players needed", "Enter at least one player name.")
            return

        self.stop_charge()
        self.player_colors = {name: PALETTE[index % len(PALETTE)] for index, name in enumerate(names)}
        self.launch_x = 160.0
        self.angle_deg = 0.0
        self.charge_value = 0.0
        self.clear_markers()
        self.redraw_aimer()
        self.update_charge_display()

        try:
            self.start_engine()
            response = self.send_command("INIT " + "|".join(names))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Could not start game", str(exc))
            return

        self.last_hit_var.set("Last throw: -")
        self.update_state(response)
        self.root.focus_force()

    def clear_markers(self) -> None:
        for marker_group in self.marker_groups:
            for item_id in marker_group:
                self.canvas.delete(item_id)
        self.marker_groups.clear()

    def redraw_aimer(self) -> None:
        radians = math.radians(self.angle_deg)
        projected_x = BOARD_OFFSET_X + self.launch_x + math.sin(radians) * 86
        projected_y = LAUNCH_Y - math.cos(radians) * 86
        current_name = self.state["game"]["current_player"] if self.state else ""
        launcher_color = self.player_colors.get(current_name, "#f59e0b")

        self.canvas.coords(
            self.launcher_shadow,
            BOARD_OFFSET_X + self.launch_x - 18,
            LAUNCH_Y + 10,
            BOARD_OFFSET_X + self.launch_x + 18,
            LAUNCH_Y + 20,
        )
        self.canvas.coords(self.guide_line, BOARD_OFFSET_X + self.launch_x, LAUNCH_Y, projected_x, projected_y)
        self.canvas.itemconfigure(self.guide_line, fill=launcher_color)
        self.canvas.coords(
            self.launcher_dot,
            BOARD_OFFSET_X + self.launch_x - 10,
            LAUNCH_Y - 10,
            BOARD_OFFSET_X + self.launch_x + 10,
            LAUNCH_Y + 10,
        )
        self.canvas.itemconfigure(self.launcher_dot, fill=launcher_color)
        self.control_var.set(
            f"Position: {self.launch_x:.0f} px | Angle: {self.angle_deg:+.0f}° | "
            f"Power: {self.charge_value:.0f}% ({self.power_band(self.charge_value)})"
        )

    def update_charge_display(self) -> None:
        x = 2 + (self.charge_value / 100.0) * 256
        self.charge_canvas.coords(self.charge_indicator, x, 0, x, 34)
        self.redraw_aimer()

    def start_charge(self) -> None:
        if self.charging:
            return
        self.charging = True
        self.charge_direction = 1.0
        self.tick_charge()

    def stop_charge(self) -> None:
        self.charging = False
        if self.charge_job is not None:
            self.root.after_cancel(self.charge_job)
            self.charge_job = None

    def tick_charge(self) -> None:
        if not self.charging:
            return

        self.charge_value += self.charge_direction * CHARGE_SPEED
        if self.charge_value >= 100:
            self.charge_value = 100
            self.charge_direction = -1.0
        elif self.charge_value <= 0:
            self.charge_value = 0
            self.charge_direction = 1.0

        self.update_charge_display()
        self.charge_job = self.root.after(CHARGE_TICK_MS, self.tick_charge)

    def can_accept_input(self) -> bool:
        return bool(self.state) and not self.state["game"]["over"]

    def on_left(self, _event: tk.Event) -> None:
        if not self.can_accept_input() or self.charging:
            return
        self.launch_x = max(MIN_LAUNCH_X, self.launch_x - POSITION_STEP)
        self.redraw_aimer()

    def on_right(self, _event: tk.Event) -> None:
        if not self.can_accept_input() or self.charging:
            return
        self.launch_x = min(MAX_LAUNCH_X, self.launch_x + POSITION_STEP)
        self.redraw_aimer()

    def on_up(self, _event: tk.Event) -> None:
        if not self.can_accept_input() or self.charging:
            return
        self.angle_deg = max(MIN_ANGLE, self.angle_deg - ANGLE_STEP)
        self.redraw_aimer()

    def on_down(self, _event: tk.Event) -> None:
        if not self.can_accept_input() or self.charging:
            return
        self.angle_deg = min(MAX_ANGLE, self.angle_deg + ANGLE_STEP)
        self.redraw_aimer()

    def on_space_press(self, _event: tk.Event) -> None:
        if not self.can_accept_input() or self.charging:
            return
        self.start_charge()

    def on_space_release(self, _event: tk.Event) -> None:
        if not self.can_accept_input() or not self.charging:
            return

        self.stop_charge()
        try:
            response = self.send_command(f"THROW {self.launch_x:.2f} {self.angle_deg:.2f} {self.charge_value:.2f}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Throw failed", str(exc))
            return

        self.draw_throw(response)
        self.update_state(response)
        self.charge_value = 0.0
        self.update_charge_display()

    def draw_throw(self, response: dict) -> None:
        player_name = response["player"]
        color = self.player_colors.get(player_name, "#b91c1c")
        launch = response["launch"]
        land = response["land"]
        score_label = response["score"]["label"]

        line_id = self.canvas.create_line(
            BOARD_OFFSET_X + launch["x"],
            launch["y"],
            BOARD_OFFSET_X + land["x"],
            land["y"],
            fill=color,
            width=2,
            dash=(4, 2),
        )
        marker_id = self.canvas.create_oval(
            BOARD_OFFSET_X + land["x"] - 5,
            land["y"] - 5,
            BOARD_OFFSET_X + land["x"] + 5,
            land["y"] + 5,
            fill=color,
            outline="white",
            width=2,
        )
        label_id = self.canvas.create_text(
            BOARD_OFFSET_X + land["x"] + 14,
            land["y"] - 12,
            text=score_label,
            fill=color,
            font=("Segoe UI", 9, "bold"),
        )

        self.marker_groups.append((line_id, marker_id, label_id))
        if len(self.marker_groups) > 3:
            oldest = self.marker_groups.pop(0)
            for item_id in oldest:
                self.canvas.delete(item_id)

    def update_state(self, response: dict) -> None:
        self.state = response

        current_player = response["game"]["current_player"] or "-"
        if response["game"]["over"]:
            self.current_var.set("Current player: everyone finished")
        else:
            self.current_var.set(f"Current player: {current_player}")

        finished = response["finished_order"]
        self.finished_var.set("Finished order: " + (", ".join(finished) if finished else "-"))
        self.status_var.set(response["message"] + self.beer_warning(response))

        if response["type"] == "throw":
            throw = response["turn"]
            score = response["score"]
            power = response["power"]
            throw_input = response["throw_input"]
            text = (
                f"Last throw: {response['player']} landed {score['label']} for {score['total']} | "
                f"{power['band']} {power['percent']:.0f}% | "
                f"angle error {throw_input['angle_error']:+.1f}° | "
                f"remaining {throw['remaining_after']}"
            )
            if not throw["valid"]:
                text += " | bust"
            self.last_hit_var.set(text)

        for item in self.score_table.get_children():
            self.score_table.delete(item)

        for player in response["players"]:
            state = "Throwing" if player["name"] == response["game"]["current_player"] else ""
            self.score_table.insert("", "end", values=(player["name"], player["remaining"], state))

        self.redraw_aimer()

    @staticmethod
    def power_band(power: float) -> str:
        if power < 34:
            return "green"
        if power < 72:
            return "orange"
        return "red"

    @staticmethod
    def beer_warning(response: dict) -> str:
        if response.get("type") != "throw":
            return ""

        score = response.get("score", {})
        throw_input = response.get("throw_input", {})
        land = response.get("land", {})
        if score.get("label") == "MISS" and throw_input.get("angle_degrees", 0) <= -18 and land.get("x", 999) <= 12:
            return " Oy mate, where you aiming at, lad? Don't hurt the pint!"
        return ""

    def on_close(self) -> None:
        try:
            self.stop_charge()
            self.stop_engine()
        finally:
            self.root.destroy()


def main() -> int:
    if not BOARD_IMAGE.exists():
        print("Missing Dart_board.png", file=sys.stderr)
        return 1

    root = tk.Tk()
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    DartsApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
