"""Playable Studio arena and Unity-compatible replay recording."""
from concurrent.futures import ThreadPoolExecutor
import json
import queue
import random
import threading
import time
import tkinter as tk
from tkinter import ttk
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from arena_image import encode_png
from game_config import OBSTACLE_SIZE, configured_level, generated_level, validate_design
from game_engine import Run
from maze import map_walls
from pixel_art import SIZE, cues, generated_tiles, prepare_art
from protocol import validate_map_review
from solstice_art import model_home
from studio_widgets import file_error, fit_window, text_panel
from time_forecast import next_arrangement, timed_arrangement

KEYS = {"w": 1, "a": 2, "s": 4, "d": 8}
COACH_URL = "http://127.0.0.1:8765/review"


def coach_request(payload):
    return Request(COACH_URL, data=json.dumps(payload).encode("utf-8"),
                   headers={"Content-Type": "application/json"})


class PlayArena:
    def __init__(self, parent, save, config, ensure_coach, recent_runs, recent_replays):
        self.config = config
        self.ensure_coach = ensure_coach
        self.recent_runs = recent_runs
        self.recent_replays = recent_replays
        self.window = tk.Toplevel(parent)
        self.window.title("Cube Coach · Map playtest")
        fit_window(self.window, 760, 570, 400, 340)
        self.save = save
        self.run = None
        self.saved = False
        self.mask = 0
        self.enter_down = False
        self.tick_timer = self.start_timer = self.continue_timer = None
        self.prepared = None
        self.generator = ThreadPoolExecutor(max_workers=1)
        self.art_replies = queue.Queue()
        self.latest_art = None
        self.ready_map = None
        self.map_seed = 0
        self.art_pending = self.art_started_coach = False
        self.art_check_at = 0
        self.visual_history = 0
        self.last_run = None
        self.view = None
        self.images = []
        self.finished_hits = 0
        self.continuous = tk.BooleanVar(self.window, value=True)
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
        self.start_button = ttk.Button(controls, text="Start playtest", command=self.start_practice)
        self.finish_button = ttk.Button(controls, text="Finish run", command=self.finish, state="disabled")
        self.review_button = ttk.Button(controls, text="Judge map", command=self.ask, state="disabled")
        self.next_button = ttk.Button(controls, text="Play next run",
                                      command=self.start_generated, state="disabled")
        ttk.Checkbutton(controls, text="Continue automatically", variable=self.continuous).grid(
            row=2, columnspan=2, sticky="w", padx=3)
        for index, button in enumerate((self.start_button, self.finish_button,
                                        self.review_button, self.next_button)):
            controls.columnconfigure(index % 2, weight=1)
            button.grid(row=index // 2, column=index % 2, sticky="ew", padx=3, pady=2)
        feedback_panel, self.feedback = text_panel(self.window, width=1, height=3)
        feedback_panel.pack(side="bottom", fill="x", padx=12)
        self.feedback.replace("WASD to move · Enter to finish early")
        self.canvas.pack(fill="both", expand=True, padx=12)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.tick_timer = self.window.after(16, self.tick)

    def plan(self, config, last, history):
        if config["layout"] in ("fixed", "maze", "inkling"):
            level = configured_level(config, last["level"].get("design") if last else None)
        elif last is None or last["level"].get("mazeSeed"):
            level, _ = timed_arrangement(config["playerSpeed"], config["goalCount"],
                                         config.get("obstacleCount", 0), history)
        else:
            level, _ = next_arrangement(last, history)
        seed, artwork = prepare_art(palette=level["design"]["palette"] if level.get("design") else None)
        return dict(level, visualSeed=seed), artwork

    def start_generated(self):
        if self.start_timer is not None:
            self.window.after_cancel(self.start_timer)
            self.start_timer = None
        if self.prepared is None:
            return
        if not self.prepared.done():
            self.start_timer = self.window.after(16, self.start_generated)
            return
        prepared, self.prepared = self.prepared, None
        try:
            level, artwork, history = prepared.result()
            if history is not None:
                self.visual_history = history
        except (OSError, ValueError) as error:
            self.feedback.replace(f"Could not prepare next arena. {error}")
            self.start_button.configure(state="normal")
            return
        if self.config["layout"] == "inkling" and self.ready_map:
            design = self.ready_map["design"]
            level = generated_level(self.config, design, self.ready_map["seed"])
            level["visualSeed"], artwork = prepare_art(palette=design["palette"])
            self.ready_map = None
        self.start(level, artwork)

    def change_config(self, config):
        self.config = config
        self.ready_map, self.map_seed = None, 0
        if self.prepared is not None:
            self.prepared.cancel()
            self.prepared = self.generator.submit(self.prepare_next, config, None, self.run is None)

    def start_practice(self):
        self.start_button.configure(state="disabled")
        self.prepared = self.generator.submit(self.prepare_next, self.config, None, self.run is None)
        self.start_generated()

    def prepare_next(self, config, last, restore=False):
        history = None
        if restore:
            history = 0
            for run in reversed(self.recent_replays()):
                if run.get("endReason") != "enter" or run["duration"] >= 3:
                    history = ((history << 2) | cues(run)) & 15
        level, art = self.plan(config, last, self.recent_runs(last))
        return level, art, history

    def start(self, level, artwork):
        style = (self.visual_history | (self.visual_history >> 2)) & 3
        self.artwork = artwork[style]
        level["visualStyle"] = style
        self.generated_art = generated_tiles(self.latest_art) if level.get("mazeSeed") else None
        if self.generated_art:
            level["art"] = self.latest_art
        self.run = Run(level, level.get("playerSpeed", self.config["playerSpeed"]))
        self.mask = 0
        self.saved = False
        self.feedback.replace(level["description"] + "  WASD to move · Enter to finish early")
        self.start_button.configure(state="disabled")
        self.finish_button.configure(state="normal", text="Finish run")
        self.review_button.configure(state="normal" if not self.reviewing else "disabled")
        self.next_button.configure(state="disabled")
        self.canvas.focus_set()
        self.draw()
        self.previous = time.monotonic()
        previous = self.run.replay() if self.config.get("designs") else self.last_run
        self.prepared = self.generator.submit(self.prepare_next, self.config, previous)

    def release_keys(self):
        self.mask = 0
        self.enter_down = False

    def press(self, event):
        if event.keysym in ("Return", "KP_Enter"):
            if not self.enter_down:
                self.enter_down = True
                self.finish()
        else:
            self.mask |= KEYS.get(event.keysym.lower(), 0)

    def release(self, event):
        if event.keysym in ("Return", "KP_Enter"):
            self.enter_down = False
        self.mask &= ~KEYS.get(event.keysym.lower(), 0)

    def finish(self):
        if self.run and not self.saved:
            self.run.step(self.mask, 0, finish=True)
            self.save_run()

    def save_run(self):
        run = self.run.replay()
        try:
            self.save(run)
        except OSError as error:
            self.feedback.replace(f"Could not save run. {file_error(error)}")
            self.finish_button.configure(text="Retry save")
            return
        self.saved = True
        self.last_run = run
        if run["endReason"] != "enter" or run["duration"] >= 3:
            self.visual_history = ((self.visual_history << 2) | cues(run)) & 15
        if run["completed"]:
            outcome = f"Cleared in {run['duration']:.1f}s."
        elif run["endReason"] == "timeout":
            outcome = "Time’s up."
        else:
            outcome = "Run ended early."
        self.feedback.replace(outcome)
        self.start_button.configure(state="normal", text="Restart playtest")
        self.finish_button.configure(state="disabled")
        self.next_button.configure(state="normal")
        if self.continuous.get():
            completed = self.run
            self.continue_timer = self.window.after(150, lambda: self.continue_from(completed))

    def continue_from(self, completed):
        self.continue_timer = None
        if self.run is completed and self.saved and self.continuous.get():
            self.start_generated()

    def tick(self):
        if self.run and not self.run.reason:
            now = time.monotonic()
            position = (self.run.x, self.run.y)
            enemy_hits = self.run.enemy_hits
            self.run.step(self.mask, now - self.previous)
            self.previous = now
            if self.run.enemy_hits > enemy_hits:
                self.feedback.replace("Patrol hit. Back at spawn. Collected beacons are kept.")
            if self.run.reason:
                self.save_run()
            if self.run.maze_seed or position != (self.run.x, self.run.y):
                self.draw_motion()
            remaining = max(0, self.run.level["seconds"] - self.run.elapsed)
            summary = (f"{self.run.level['title']}   ·   "
                       f"{len(self.run.hits)}/{len(self.run.level['goals'])} goals   ·   "
                       f"{remaining:.1f}s   ·   {self.run.enemy_hits} hits")
            if summary != self.summary.get():
                self.summary.set(summary)
            if self.run.maze_seed and not self.run.reason:
                self.check_art(now)
        if self.reviewing:
            try:
                request, result, error = self.replies.get_nowait()
            except queue.Empty:
                pass
            else:
                if request is not None:
                    self.start_coach_and_retry(request)
                    self.tick_timer = self.window.after(16, self.tick)
                    return
                self.reviewing = False
                if self.run and not self.run.reason:
                    self.review_button.configure(state="normal")
                if self.run is self.review_run and not self.run.reason:
                    if error:
                        self.feedback.replace(error)
                    else:
                        self.feedback.replace(f"{result['rating']}/10 · {result['feedback']}")
        self.tick_timer = self.window.after(16, self.tick)

    def check_art(self, now):
        if self.art_pending:
            try:
                reply, refused = self.art_replies.get_nowait()
            except queue.Empty:
                return
            self.art_pending = False
            art = reply.get("art")
            if generated_tiles(art):
                self.latest_art = art
            candidate = reply.get("map")
            if candidate and candidate.get("seed") == self.map_seed:
                self.map_seed = 0
                try:
                    validate_design(candidate.get("design"))
                except ValueError:
                    pass
                else:
                    self.ready_map = candidate
            if refused and not self.art_started_coach and (self.config["layout"] == "inkling" or model_home() is not None):
                self.art_started_coach = True
                try:
                    self.ensure_coach()
                except (OSError, RuntimeError):
                    self.art_started_coach = False
        if now >= self.art_check_at:
            self.art_check_at = now + 5
            self.art_pending = True
            level = self.run.level
            payload = {"art": {"seed": level["visualSeed"], "mazeSeed": self.run.maze_seed,
                               "style": level["visualStyle"], "after": self.latest_art["seed"] if self.latest_art else 0}}
            if self.config["layout"] == "inkling" and self.ready_map is None:
                self.map_seed = self.map_seed or random.randrange(1, 2**31)
                payload["generateMap"] = {"seed": self.map_seed}
            request = coach_request(payload)
            threading.Thread(target=self.request_art, args=(request,), daemon=True).start()

    def request_art(self, request):
        try:
            with build_opener(ProxyHandler({})).open(request, timeout=3) as response:
                self.art_replies.put((json.load(response), False))
        except URLError as error:
            if isinstance(error, HTTPError):
                error.close()
            self.art_replies.put(({}, isinstance(error.reason, ConnectionRefusedError)))
        except (OSError, ValueError, AttributeError):
            self.art_replies.put(({}, False))

    def draw(self):
        self.canvas.delete("all")
        if not self.run:
            return
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        scale = max(1, min((width - 24) / 18, (height - 24) / 10))
        cx, cy = width / 2, height / 2
        def sprite(sheet, width, height, repeat=False, channels=3):
            data = bytearray()
            for y in range(height):
                sy = y * SIZE // (width if repeat else height) % SIZE
                for x in range(width):
                    start = (sy * SIZE + x * SIZE // width) * channels
                    data.extend(sheet[start:start + channels])
            if channels == 4:
                return tk.PhotoImage(master=self.canvas, data=encode_png(width, height, data, channels), format="png")
            header = f"P6 {width} {height} 255\n".encode()
            return tk.PhotoImage(master=self.canvas, data=header + data, format="PPM")

        sizes = (1, OBSTACLE_SIZE, 0.68, 0.64, 0.74, 0.42)
        self.images = []
        for sheet, size in zip(self.artwork, sizes):
            target = max(1, round(size * scale))
            self.images.append(sprite(sheet, target, target))
        if self.generated_art:
            for index, sheet in enumerate(self.generated_art, 4):
                target = max(1, round(sizes[index] * scale))
                self.images[index] = sprite(sheet, target, target, channels=4)
        goal_image = self.images[2]
        dimmed = sprite(bytes(channel // 2 for channel in self.artwork[2]), goal_image.width(), goal_image.height())
        self.images.append(dimmed)
        floor = self.images[0]
        for x in range(-9, 9):
            for y in range(-5, 5):
                self.canvas.create_image(cx + (x + 0.5) * floor.width(), cy - (y + 0.5) * floor.height(),
                                         image=floor)
        self.view = cx, cy, floor.width()
        scale = floor.width()
        level = self.run.level
        if self.run.maze_seed:
            rng = random.Random(level["visualSeed"])
            for _ in range(24):
                x, y = rng.randrange(-16, 17) / 2, rng.randrange(-8, 9) / 2
                self.canvas.create_image(cx + x * scale, cy - y * scale, image=self.images[5])
            for x, y, w, h in map_walls(level):
                wall = sprite(self.artwork[1], max(1, round(w * scale)), max(1, round(h * scale)), repeat=True)
                self.images.append(wall)
                self.canvas.create_image(cx + (x + w / 2) * scale, cy - (y + h / 2) * scale, image=wall)
        for block in level["obstacles"]:
            self.canvas.create_image(cx + block["x"] * scale, cy - block["y"] * scale, image=self.images[1])
        for index, goal in enumerate(level["goals"]):
            if index not in self.run.collected:
                self.canvas.create_image(cx + goal["x"] * scale, cy - goal["y"] * scale,
                                         image=dimmed if self.run.maze_seed and index != len(self.run.hits)
                                         else goal_image, tags=(f"goal{index}",))
        for i, (x, y) in enumerate(self.run.enemies()):
            self.canvas.create_image(cx + x * scale, cy - y * scale, image=self.images[4], tags=(f"enemy{i}",))
        self.canvas.create_image(cx, cy, image=self.images[3], tags=("player",))
        self.finished_hits = len(self.run.hits)
        self.draw_motion()

    def draw_motion(self):
        cx, cy, scale = self.view
        self.canvas.coords("player", cx + self.run.x * scale, cy - self.run.y * scale)
        for hit in self.run.hits[self.finished_hits:]:
            self.canvas.delete(f"goal{hit['goal']}")
        if self.run.maze_seed:
            for i, (x, y) in enumerate(self.run.enemies()):
                self.canvas.coords(f"enemy{i}", cx + x * scale, cy - y * scale)
            if len(self.run.hits) > self.finished_hits and len(self.run.hits) < len(self.run.level["goals"]):
                self.canvas.itemconfigure(f"goal{len(self.run.hits)}", image=self.images[2])
        self.finished_hits = len(self.run.hits)

    def ask(self):
        if not self.run or self.run.reason:
            return
        self.review_run = self.run
        self.reviewing = True
        self.review_button.configure(state="disabled")
        self.feedback.replace("Inkling is judging the map’s visual quality.")
        request = coach_request({"mapReview": self.run.level})
        threading.Thread(target=self.request_review, args=(request,), daemon=True).start()

    def start_coach_and_retry(self, request):
        try:
            child = self.ensure_coach()
            if child is None:
                raise RuntimeError("Studio could not launch Inkling. See the Activity log.")
        except RuntimeError as error:
            self.replies.put((None, None, str(error)))
            return
        self.feedback.replace("Loading Inkling to judge the map.")
        threading.Thread(target=self.request_review, args=(request, child), daemon=True).start()

    def request_review(self, request, child=None):
        opener = build_opener(ProxyHandler({}))
        deadline = time.monotonic() + 155
        while True:
            try:
                with opener.open(request, timeout=180) as response:
                    result = validate_map_review(json.load(response))
                self.replies.put((None, result, None))
            except HTTPError as error:
                try:
                    with error:
                        detail = json.load(error).get("error") or error.reason
                except (ValueError, OSError, AttributeError):
                    detail = error.reason
                self.replies.put((None, None, f"Coach could not review this run ({error.code}). {detail}"))
            except URLError as error:
                if isinstance(error.reason, ConnectionRefusedError):
                    if child is None:
                        self.replies.put((request, None, None))
                        return
                    if child.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.5)
                        continue
                    message = "Inkling did not start. Check Studio’s Activity log for details."
                else:
                    message = f"Could not connect to the local coach. {error.reason}"
                self.replies.put((None, None, message))
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.replies.put((None, None, f"Coach review unavailable. {error}"))
            return

    def close(self):
        if self.run and not self.saved:
            self.finish()
            if not self.saved:
                return
        for timer in (self.tick_timer, self.start_timer, self.continue_timer):
            if timer is not None:
                self.window.after_cancel(timer)
        self.generator.shutdown(wait=False, cancel_futures=True)
        self.window.destroy()
