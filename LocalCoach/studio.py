"""Native desktop workshop for Cube Coach map design and playtesting."""
import json
from pathlib import Path
import queue
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener

from arena_image import HEIGHT, WIDTH, render_arena
from coach_paths import DATA, FROZEN, LEGACY_UNITY_RUNS, ROOT, worker_command
from game_config import configured_level, load_config, validate_design, validate_level
from map_studio import MapWorkshop, draw_map
from map_recipe import DEFAULT_BRIEF, decode, seeded_recipe
from play_arena import PlayArena, coach_request
from protocol import validate_map_review
from workspace import archive_replay, import_replays, read, replay_files
from studio_widgets import file_error, fit_window, text_panel
from time_forecast import default_runs, read_runs, recent_history
from maze import map_walls, patrol_positions

GAME_CONFIG = (Path(sys._MEIPASS) / "game-config.json" if FROZEN
               else ROOT.parent / "Assets/StreamingAssets/game-config.json")
ADAPTERS = DATA.parent / "adapters"


class Studio:
    def __init__(self, window):
        self.window = window
        self.window.title("Cube Coach Studio")
        fit_window(window, 960, 660, 755, 530)
        self.process = None
        self.arena = None
        self.config_path = GAME_CONFIG
        try:
            saved_weights = (DATA / "inkling-weights.txt").read_text(encoding="utf-8").strip()
            self.weights = Path(saved_weights) if saved_weights and Path(saved_weights).is_file() else None
        except OSError:
            self.weights = None
        self.events = queue.Queue()
        self.paths = {}
        self.selected = None
        self.run = None
        self.workshop = None
        self.judging = False
        self.preview = configured_level(load_config(GAME_CONFIG))
        for folder in ("runs", "labels"):
            (DATA / folder).mkdir(parents=True, exist_ok=True)
        self.build()
        self.refresh()
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.after(100, self.poll)

    def build(self):
        bar = ttk.Frame(self.window, padding=12)
        bar.pack(fill="x")
        ttk.Button(bar, text="Map workshop…", command=self.open_workshop).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Playtest…", command=self.play).pack(side="left", padx=(0, 6))
        library = ttk.Menubutton(bar, text="Run library")
        menu = tk.Menu(library, tearoff=False)
        menu.add_command(label="Add replay files…", command=self.add_runs)
        menu.add_command(label="Import folder…", command=self.import_runs)
        menu.add_command(label="Open Runs folder", command=lambda: self.open_path(DATA / "runs"))
        menu.add_command(label="Restore removed runs…", command=lambda: self.add_runs(restore=True))
        library.configure(menu=menu)
        library.pack(side="left", padx=(0, 6))
        self.remove_button = ttk.Button(bar, text="Remove run…", command=self.remove_run, state="disabled")
        self.remove_button.pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Refresh", command=self.refresh).pack(side="left")
        options = ttk.Menubutton(bar, text="Options")
        menu = tk.Menu(options, tearoff=False)
        for text, action in (("Open map config…", self.choose_game_config),
                             ("Start Inkling", self.coach), ("Stop Inkling", self.stop),
                             ("Choose Inkling weights…", self.choose_weights),
                             ("Use installed Inkling weights", self.clear_weights),
                             ("Open Unity project", self.open_unity)):
            menu.add_command(label=text, command=action)
        options.configure(menu=menu)
        options.pack(side="right")

        self.status = tk.StringVar()
        ttk.Label(self.window, textvariable=self.status, padding=(12, 3)).pack(anchor="w")
        main = ttk.Panedwindow(self.window, orient="horizontal")
        main.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        left = ttk.Frame(main)
        main.add(left, weight=1)
        self.tree = ttk.Treeview(left, columns=("score",), selectmode="browse")
        self.tree.heading("#0", text="Map playtests")
        self.tree.column("#0", width=156)
        self.tree.heading("score", text="Visual")
        self.tree.column("score", width=61, stretch=False)
        scroll = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.select)
        self.tree.bind("<Command-c>", self.copy_replay_id)

        tabs = ttk.Notebook(main)
        main.add(tabs, weight=3)
        review, raw, activity = (ttk.Frame(tabs) for _ in range(3))
        tabs.add(review, text="Map review")
        tabs.add(raw, text="Replay JSON")
        tabs.add(activity, text="Activity")
        header = ttk.Frame(review, padding=(12, 10))
        header.pack(fill="x")
        self.map_title = tk.StringVar()
        ttk.Label(header, textvariable=self.map_title, font=("Helvetica", 20, "bold")).pack(side="left")
        self.judge_button = ttk.Button(header, text="Judge map", command=self.judge_selected)
        self.judge_button.pack(side="right")
        self.canvas = tk.Canvas(review, width=WIDTH, height=HEIGHT, bg="#101c2b", highlightthickness=0)
        self.canvas.pack(pady=(0, 7))
        controls = ttk.Frame(review, padding=(12, 4))
        controls.pack(fill="x")
        self.map_facts = tk.StringVar()
        ttk.Label(controls, textvariable=self.map_facts).pack(side="left")
        self.guides = tk.BooleanVar(value=True)
        ttk.Checkbutton(controls, text="Placement guides", variable=self.guides, command=self.draw).pack(side="right")
        ttk.Label(review, text="Visual judgment", font=("Helvetica", 13, "bold")).pack(anchor="w", padx=12, pady=(8, 2))
        ttk.Label(review, text="Composition · patrol placement · beacon hierarchy · art cohesion",
                  wraplength=465).pack(anchor="w", padx=12)
        self.critique = tk.StringVar(value="Judge the map to get a score and a visual critique.")
        ttk.Label(review, textvariable=self.critique, wraplength=465, justify="left").pack(anchor="w", padx=12, pady=6)
        raw_panel, self.raw = text_panel(raw, width=1, height=1, font=("Menlo", 11))
        raw_panel.pack(fill="both", expand=True)
        log_panel, self.log = text_panel(activity, width=21, height=3, font=("Menlo", 10))
        log_panel.pack(fill="both", expand=True)

    def copy_replay_id(self, _event=None):
        if self.selected:
            self.raw.copy(self.selected.stem)
        return "break"

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        self.paths.clear()
        self.selected = None
        self.run = None
        self.raw.replace("")
        self.remove_button.configure(state="disabled")
        paths = sorted(replay_files(DATA / "runs"), reverse=True, key=lambda path: path.stat().st_mtime_ns)
        for path in paths:
            try:
                run = read(path)
                row = self.tree.insert("", "end", text=run["level"]["title"], values=(self.score(path),))
                self.paths[row] = path
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.append(f"Skipped {path.name}: {file_error(error)}\n")
        self.status.set(f"{len(self.paths)} playtests in the run library")
        self.draw()

    @staticmethod
    def score(path):
        try:
            return f"{validate_map_review(read(path.with_suffix('.visual.review.json')))['rating']}/10"
        except (OSError, ValueError):
            return "—"

    def select(self, _event):
        selected = self.tree.selection()
        if not selected or selected[0] not in self.paths:
            return
        path = self.paths[selected[0]]
        try:
            run = read(path)
            validate_level(run["level"])
        except (OSError, ValueError, KeyError, TypeError) as error:
            messagebox.showerror("Map could not load", file_error(error), parent=self.window)
            return
        self.run, self.selected = run, path
        self.remove_button.configure(state="normal")
        self.raw.replace(json.dumps(run, indent=2))
        self.draw()

    def draw(self):
        level = self.run["level"] if self.run else self.preview
        self.map_title.set(level["title"])
        patrols = len(list(patrol_positions(level, 0)))
        walls = len(map_walls(level)) + len(level.get("obstacles") or [])
        self.map_facts.set(f"{walls} walls · {patrols} patrols · {len(level['goals'])} ordered beacons")
        draw_map(self.canvas, level, self.guides.get())
        try:
            result = validate_map_review(read(self.selected.with_suffix(".visual.review.json"))) if self.selected else None
        except (OSError, ValueError):
            result = None
        self.critique.set(self.review_text(result) if result else "Judge the map to get a score and a visual critique.")

    @staticmethod
    def review_text(result):
        return f"{result['rating']}/10 · {result['feedback']}"

    def open_workshop(self):
        if self.workshop and self.workshop.window.winfo_exists():
            self.workshop.window.lift()
        else:
            config = load_config(GAME_CONFIG)
            design = (self.run["level"].get("design") if self.run else None) or self.preview.get("design")
            design = design or configured_level(config)["design"]
            self.workshop = MapWorkshop(self.window, config, design, self.play, self.judge_level, self.generate_level)

    def generate_level(self, brief, feedback, accept):
        if self.judging:
            feedback.set("Inkling is already working on a map request.")
            return
        brief = brief.strip() or DEFAULT_BRIEF
        if len(brief) > 240:
            feedback.set("Keep the map brief within 240 characters.")
            return
        seed = random.randrange(1, 2**31)
        self.judging = True
        feedback.set("Inkling is generating the map…")
        request = coach_request({"generateMap": {"seed": seed, "brief": brief}})
        threading.Thread(target=self.request_map, args=(request, feedback, None, None, (seed, brief, accept)),
                         daemon=True).start()

    def judge_selected(self):
        self.judge_level(self.run["level"] if self.run else self.preview, self.critique, self.selected)

    def judge_level(self, level, feedback, path=None):
        if self.judging:
            feedback.set("Inkling is already working on a map request.")
            return
        self.judging = True
        feedback.set("Inkling is reviewing the map’s visual quality…")
        request = coach_request({"mapReview": level})
        threading.Thread(target=self.request_map, args=(request, feedback, path), daemon=True).start()

    def request_map(self, request, feedback, path, child=None, generation=None):
        opener = build_opener(ProxyHandler({}))
        deadline = time.monotonic() + 155
        while True:
            try:
                with opener.open(request, timeout=6 if generation else 115) as response:
                    result = json.load(response)
                if generation:
                    if "map" not in result:
                        raise ValueError("The running coach predates Inkling map generation.")
                    candidate = result.get("map")
                    if not candidate and time.monotonic() < deadline:
                        time.sleep(1)
                        continue
                    if not candidate or candidate.get("seed") != generation[0]:
                        raise ValueError("Inkling map generation timed out.")
                    result = validate_design(candidate.get("design"))
                else:
                    result = validate_map_review(result)
                self.events.put(("map_result", (feedback, path, result, None, generation)))
                return
            except HTTPError as error:
                with error:
                    try:
                        detail = json.load(error).get("error", str(error))
                    except (OSError, ValueError):
                        detail = str(error)
            except URLError as error:
                if isinstance(error.reason, ConnectionRefusedError):
                    if child is None:
                        self.events.put(("map_start", (request, feedback, path, generation)))
                        return
                    if child.poll() is None and time.monotonic() < deadline:
                        time.sleep(.5)
                        continue
                detail = str(error)
            except (OSError, ValueError) as error:
                detail = str(error)
            self.events.put(("map_result", (feedback, path, None, detail, generation)))
            return

    def add_runs(self, restore=False):
        folder = DATA / "recently-deleted" if restore else DATA / "runs"
        if restore and not folder.is_dir():
            messagebox.showinfo("Recently Deleted", "There are no removed runs to restore.", parent=self.window)
            return
        paths = filedialog.askopenfilenames(title="Restore runs" if restore else "Add Cube Coach replays",
                                           initialdir=folder, filetypes=[("Replay JSON", "*.json")],
                                           parent=self.window)
        if paths:
            self.add_to_library(map(Path, paths))

    def import_runs(self):
        source = filedialog.askdirectory(title="Choose a folder of Cube Coach replays",
            initialdir=str(LEGACY_UNITY_RUNS if LEGACY_UNITY_RUNS.exists() else Path.home()))
        if source:
            self.add_to_library(replay_files(Path(source)))

    def add_to_library(self, paths):
        count, errors = import_replays(paths, DATA)
        self.refresh()
        status = f"Added {count} new {'run' if count == 1 else 'runs'} · {len(self.paths)} in library"
        if errors:
            self.append("\n".join(errors) + "\n")
            status += f" · {len(errors)} could not be added (see Activity log)"
        self.status.set(status)

    def remove_run(self):
        path = self.selected
        if path is None:
            return
        if not messagebox.askyesno("Remove run", f"Move {path.stem} and its associated files to Recently Deleted?",
                                   parent=self.window):
            return
        try:
            archive_replay(path, DATA)
        except (OSError, ValueError) as error:
            messagebox.showerror("Run could not be removed", file_error(error), parent=self.window)
            return
        self.refresh()
        self.status.set(f"Moved {path.stem} to Recently Deleted")

    def weights_args(self):
        return ["--weights", str(self.weights)] if self.weights else []

    def choose_weights(self):
        path = filedialog.askopenfilename(title="Choose fine-tuned Inkling weights",
            initialdir=str(self.weights.parent if self.weights else ADAPTERS if ADAPTERS.is_dir() else DATA.parent),
            filetypes=[("Inkling GGUF", "*.gguf")])
        if path:
            self.weights = Path(path)
            (DATA / "inkling-weights.txt").write_text(path + "\n", encoding="utf-8")
            self.status.set(f"Selected {self.weights.name} for the next coach or evaluation.")

    def clear_weights(self):
        self.weights = None
        (DATA / "inkling-weights.txt").unlink(missing_ok=True)
        self.status.set("Selected installed Inkling weights.")

    def coach(self):
        try:
            self.ensure_coach()
        except RuntimeError as error:
            messagebox.showinfo("Job running", str(error))

    def ensure_coach(self):
        if self.process is not None and self.process.poll() is None:
            if self.job_name == "Inkling judge":
                return self.process
            raise RuntimeError(f"Stop the current {self.job_name.lower()} job before reviewing a run.")
        return self.start_job(worker_command("run_inkling", *self.weights_args()), "Inkling judge")

    def busy(self):
        if self.process is not None and self.process.poll() is None:
            messagebox.showinfo("Job running", "Stop the current job before starting another.")
            return True
        return False

    def start_job(self, command, name):
        if self.busy():
            return
        try:
            child = subprocess.Popen(command, cwd=DATA if FROZEN else ROOT,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, bufsize=1)
        except OSError as error:
            messagebox.showerror("Job could not start", str(error))
            return
        self.process = child
        self.job_name = name
        self.status.set(name + " running…")
        def read_output():
            for line in child.stdout:
                self.events.put(("log", line))
            code = child.wait()
            self.events.put(("done", (child, name, code)))
        threading.Thread(target=read_output, daemon=True).start()
        return child

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "log":
                    self.append(value)
                    if value.startswith("Coach ready:"):
                        self.status.set("Inkling judge ready.")
                elif kind == "map_start":
                    request, feedback, path, generation = value
                    try:
                        child = self.ensure_coach()
                        if child is None:
                            raise RuntimeError("Inkling could not start.")
                    except (OSError, RuntimeError) as error:
                        self.events.put(("map_result", (feedback, path, None, str(error), generation)))
                    else:
                        threading.Thread(target=self.request_map, args=(request, feedback, path, child, generation), daemon=True).start()
                elif kind == "map_result":
                    self.judging = False
                    feedback, path, result, error, generation = value
                    if generation:
                        seed, brief, accept = generation
                        if result is None:
                            self.append(f"Inkling generation unavailable: {error}\n")
                            result = decode(seeded_recipe(seed, brief), source="Procedural")
                        accept(result)
                        continue
                    if result and path and path.is_file():
                        try:
                            path.with_suffix(".visual.review.json").write_text(json.dumps(result), encoding="utf-8")
                            for row, candidate in self.paths.items():
                                if candidate == path:
                                    self.tree.set(row, "score", self.score(path))
                        except OSError as save_error:
                            self.append(str(save_error) + "\n")
                    if feedback is not self.critique or self.selected == path:
                        feedback.set(self.review_text(result) if result else f"Map review unavailable. {error}")
                else:
                    child, name, code = value
                    if child is self.process:
                        self.process = None
                        self.status.set(f"{name} finished · exit code {code}")
        except queue.Empty:
            pass
        self.window.after(100, self.poll)

    def append(self, text):
        follow = self.log.yview()[1] >= 0.999 and not self.log.tag_ranges("sel")
        self.log.configure(state="normal")
        self.log.insert("end", text)
        # Bound terminal history during long training sessions.
        if int(self.log.index("end-1c").split(".")[0]) > 2000:
            self.log.delete("1.0", "1000.0")
        if follow:
            self.log.see("end")
        self.log.configure(state="disabled")

    def stop(self):
        if self.process and self.process.poll() is None:
            if messagebox.askyesno("Stop Inkling", "Stop the local Inkling coach?"):
                self.process.terminate()

    def close(self):
        if self.process and self.process.poll() is None:
            if not messagebox.askyesno("Job running", "Stop the running job and close Studio?"):
                return
            self.process.terminate()
        if self.arena and self.arena.window.winfo_exists():
            self.arena.close()
            if self.arena.window.winfo_exists():
                return
        self.window.destroy()

    def play(self, config=None):
        if self.arena and self.arena.window.winfo_exists():
            self.arena.window.lift()
            if config:
                self.arena.change_config(config)
        else:
            start_now = config is not None
            try:
                config = config or load_config(self.config_path)
            except (OSError, ValueError) as error:
                messagebox.showerror("Game config could not load", file_error(error))
                return
            folders = default_runs()
            self.arena = PlayArena(self.window, self.save_run, config, self.ensure_coach,
                                   lambda run: recent_history(run, folders),
                                   lambda: [run for run, _ in read_runs(folders, limit=2)])
            if start_now:
                self.arena.start_practice()

    def choose_game_config(self):
        path = filedialog.askopenfilename(title="Choose game config", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            config = load_config(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Game config could not load", file_error(error))
            return
        self.config_path = Path(path)
        self.preview = configured_level(config)
        self.refresh()
        if self.arena and self.arena.window.winfo_exists():
            self.arena.change_config(config)
        self.status.set(f"Next arena uses {self.config_path.name}")

    def save_run(self, run):
        path = DATA / "runs" / (run["id"] + ".json")
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(run, indent=2, allow_nan=False), encoding="utf-8")
        image = render_arena(run, pixel_style=True)
        path.with_suffix(".png").write_bytes(image)
        temporary.replace(path)
        row = self.tree.insert("", 0, text=run["level"]["title"], values=("—",))
        self.paths[row] = path
        self.tree.see(row)
        self.tree.selection_set(row)
        self.status.set(f"Saved {path.stem} · {len(self.paths)} replays")

    def open_unity(self):
        subprocess.Popen(["/usr/bin/open", "-a", "Unity Hub", str(ROOT.parent)])

    @staticmethod
    def open_path(path):
        subprocess.Popen(["/usr/bin/open", str(path)])


def run_worker():
    import os

    from auto_train_time import main as prepare
    from evaluate_time import main as evaluate
    from run_inkling import main as run_coach
    from server import main as serve
    from workspace import main as workspace

    workers = {"auto_train_time": prepare, "evaluate_time": evaluate, "run_inkling": run_coach,
               "server": serve, "workspace": workspace}
    name = sys.argv[2] if len(sys.argv) > 2 else ""
    for index, stream in enumerate(("stdin", "stdout", "stderr")):
        if getattr(sys, stream) is None:
            setattr(sys, stream, os.fdopen(os.dup(index), "r" if index == 0 else "w", encoding="utf-8"))
    if name not in workers:
        raise SystemExit(f"Unknown Studio worker: {name}")
    sys.argv = [name, *sys.argv[3:]]
    return workers[name]()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        raise SystemExit(run_worker())
    window = tk.Tk()
    try:
        Studio(window)
    except PermissionError as error:
        messagebox.showerror("Studio could not open its data folder", file_error(error), parent=window)
        window.destroy()
    else:
        window.mainloop()
