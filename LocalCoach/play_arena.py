"""Playable Studio arena and Unity-compatible replay recording."""
import base64
import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from arena_image import render_arena
from game_config import OBSTACLE_SIZE, add_blocks, configured_level
from game_engine import Run
from protocol import validate_review
from studio_widgets import fit_window, text_panel

KEYS = {"w": 1, "a": 2, "s": 4, "d": 8}


class PlayArena:
    def __init__(self, parent, save, config):
        self.config = config
        self.window = tk.Toplevel(parent)
        self.window.title("Cube Coach · Play & collect")
        fit_window(self.window, 760, 570, 400, 340)
        self.save = save
        self.run = None
        self.saved = False
        self.mask = 0
        self.next_level = None
        self.reviewing = False
        self.replies = queue.Queue()
        self.summary = tk.StringVar(value="Start practice to collect a run.")
        ttk.Entry(self.window, textvariable=self.summary, state="readonly").pack(fill="x", padx=12, pady=8)
        self.canvas = tk.Canvas(self.window, bg="#101c2b", highlightthickness=0, takefocus=True)
        self.canvas.bind("<Configure>", lambda _: self.draw())
        self.canvas.bind("<Button-1>", lambda _: self.canvas.focus_set())
        self.canvas.bind("<FocusOut>", lambda _: self.release_keys())
        self.canvas.bind("<KeyPress>", self.press)
        self.canvas.bind("<KeyRelease>", self.release)
        controls = ttk.Frame(self.window, padding=10)
        controls.pack(side="bottom", fill="x")
        self.start_button = ttk.Button(controls, text="Start practice", command=lambda: self.start(configured_level(self.config)))
        self.finish_button = ttk.Button(controls, text="Finish run", command=self.finish, state="disabled")
        self.review_button = ttk.Button(controls, text="Ask coach", command=self.ask, state="disabled")
        self.next_button = ttk.Button(controls, text="Play generated level",
                                      command=self.start_generated, state="disabled")
        for index, button in enumerate((self.start_button, self.finish_button,
                                        self.review_button, self.next_button)):
            controls.columnconfigure(index % 2, weight=1)
            button.grid(row=index // 2, column=index % 2, sticky="ew", padx=3, pady=2)
        feedback_panel, self.feedback = text_panel(self.window, width=1, height=3)
        feedback_panel.pack(side="bottom", fill="x", padx=12)
        self.feedback.replace("WASD to move · Enter to finish early")
        self.canvas.pack(fill="both", expand=True, padx=12)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.after(16, self.tick)

    def start_generated(self):
        level = self.next_level
        if level.get("obstacles") is None:
            level = add_blocks(level, self.config.get("obstacleCount", 0))
        self.start(level)

    def start(self, level):
        self.run = Run(level, self.config['playerSpeed'])
        self.mask = 0
        self.next_level = None
        self.saved = False
        self.previous = time.monotonic()
        self.feedback.replace(level["description"] + "  WASD to move · Enter to finish early")
        self.start_button.configure(state="disabled")
        self.finish_button.configure(state="normal", text="Finish run")
        self.review_button.configure(state="disabled")
        self.next_button.configure(state="disabled")
        self.canvas.focus_set()

    def release_keys(self):
        self.mask = 0

    def press(self, event):
        if event.keysym == "Return":
            self.finish()
        else:
            self.mask |= KEYS.get(event.keysym.lower(), 0)

    def release(self, event):
        self.mask &= ~KEYS.get(event.keysym.lower(), 0)

    def finish(self):
        if self.run and not self.saved:
            self.run.step(self.mask, 0, finish=True)
            self.save_run()

    def save_run(self):
        try:
            self.save(self.run.replay())
        except OSError as error:
            self.feedback.replace(f"Could not save run: {error}")
            self.finish_button.configure(text="Retry save")
            return
        self.saved = True
        self.feedback.replace("Replay saved. Select it in Studio to label it, or ask the local coach.")
        self.start_button.configure(state="normal", text="Replay practice")
        self.finish_button.configure(state="disabled")
        self.review_button.configure(state="normal")

    def tick(self):
        if self.run and not self.run.reason:
            now = time.monotonic()
            self.run.step(self.mask, now - self.previous)
            self.previous = now
            if self.run.reason:
                self.save_run()
        if self.run:
            remaining = max(0, self.run.level["seconds"] - self.run.elapsed)
            self.summary.set(f"{self.run.level['title']}   ·   "
                             f"{len(self.run.hits)}/{len(self.run.level['goals'])} goals   ·   {remaining:.1f}s")
        if self.reviewing:
            try:
                result, error = self.replies.get_nowait()
            except queue.Empty:
                pass
            else:
                self.reviewing = False
                self.start_button.configure(state="normal")
                self.review_button.configure(state="normal")
                if error:
                    self.feedback.replace(error)
                else:
                    self.next_level = result.get("nextLevel")
                    summary = f"{result['rating']}/10"
                    if result.get("source") == "gameplay rubric":
                        summary += " · Rubric score"
                    if result.get("feedback"):
                        summary += f" · {result['feedback']}"
                    if result.get("notice"):
                        summary += f"\n{result['notice']}"
                    if self.next_level:
                        summary += f"\n{self.next_level['title']} · {self.next_level['description']}"
                        self.next_button.configure(state="normal")
                    self.feedback.replace(summary)
        self.draw()
        self.window.after(16, self.tick)

    def draw(self):
        self.canvas.delete("all")
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        scale = max(1, min((width - 24) / 18, (height - 24) / 10))
        cx, cy = width / 2, height / 2
        for x in range(-9, 10):
            sx = cx + x * scale
            self.canvas.create_line(sx, cy - 5 * scale, sx, cy + 5 * scale, fill="#293c50")
        for y in range(-5, 6):
            sy = cy - y * scale
            self.canvas.create_line(cx - 9 * scale, sy, cx + 9 * scale, sy, fill="#293c50")
        self.canvas.create_rectangle(cx - 9 * scale, cy - 5 * scale,
                                     cx + 9 * scale, cy + 5 * scale, outline="#7094a8")
        if not self.run:
            return
        level = self.run.level
        for obstacle in level["obstacles"]:
            self.square(cx + obstacle["x"] * scale, cy - obstacle["y"] * scale,
                        OBSTACLE_SIZE * scale / 2, "#667b91")
        for index, goal in enumerate(level["goals"]):
            if index not in self.run.collected:
                self.square(cx + goal["x"] * scale, cy - goal["y"] * scale, scale * 0.34, "#ffcc42")
        x, y = (self.run.x, self.run.y) if self.run else (0, 0)
        self.square(cx + x * scale, cy - y * scale, scale * 0.32, "#51ddd0")

    def square(self, x, y, half_size, color):
        self.canvas.create_rectangle(x-half_size, y-half_size, x+half_size, y+half_size,
                                     fill=color, outline="")

    def ask(self):
        self.reviewing = True
        self.review_button.configure(state="disabled")
        self.start_button.configure(state="disabled")
        self.next_button.configure(state="disabled")
        self.feedback.replace("Waiting for the local coach…")
        run = self.run.replay()
        image = base64.b64encode(render_arena(run)).decode("ascii")
        payload = json.dumps({"run": run, "imagePng": image, "generateLevel": True}).encode("utf-8")

        def request_review():
            try:
                request = Request("http://127.0.0.1:8765/review", data=payload,
                                  headers={"Content-Type": "application/json"})
                with urlopen(request, timeout=180) as response:
                    result = validate_review(json.load(response))
                self.replies.put((result, None))
            except HTTPError as error:
                try:
                    with error:
                        detail = json.load(error).get("error") or error.reason
                except (ValueError, OSError, AttributeError):
                    detail = error.reason
                self.replies.put((None, f"Coach could not review this run ({error.code}). {detail}"))
            except URLError as error:
                self.replies.put((None, f"Could not connect to the local coach. Start it in Studio. {error.reason}"))
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.replies.put((None, f"Coach review unavailable. {error}"))

        threading.Thread(target=request_review, daemon=True).start()

    def close(self):
        if self.run and not self.saved:
            self.finish()
            if not self.saved:
                return
        self.window.destroy()
