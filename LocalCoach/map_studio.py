"""Map overview and placement controls for Cube Coach Studio."""
from copy import deepcopy
import json
import math
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk

from arena_image import HEIGHT, SCALE, WIDTH, map_preview
from game_config import point, validate_design
from map_recipe import DEFAULT_BRIEF
from studio_widgets import fit_window


def screen(x, y):
    return WIDTH / 2 + x * SCALE, HEIGHT / 2 - y * SCALE


def world(x, y):
    return round((x - WIDTH / 2) / SCALE * 4) / 4, round((HEIGHT / 2 - y) / SCALE * 4) / 4


def draw_map(canvas, level, guides):
    canvas.delete("all")
    canvas.preview = tk.PhotoImage(master=canvas, data=map_preview(level), format="png")
    canvas.create_image(0, 0, anchor="nw", image=canvas.preview)
    if not guides:
        return
    for lane in (level.get("design") or {}).get("patrols", []):
        a, b = lane["a"], lane["b"]
        canvas.create_line(*screen(a["x"], a["y"]), *screen(b["x"], b["y"]),
                           dash=(4, 4), fill="#ff8b8b", width=2)
        x, y = screen(b["x"], b["y"])
        canvas.create_oval(x-3, y-3, x+3, y+3, fill="#ff8b8b", outline="")
    for index, goal in enumerate(level["goals"], 1):
        x, y = screen(goal["x"], goal["y"])
        canvas.create_text(x, y-15, text=str(index), fill="#fff0b0", font=("Menlo", 11, "bold"))


class MapWorkshop:
    def __init__(self, parent, config, initial, play, judge, generate):
        self.config = config
        self.play, self.judge = play, judge
        self.generate = generate
        self.window = window = tk.Toplevel(parent)
        window.title("Cube Coach · Map workshop")
        fit_window(window, 555, 510, 525, 465)
        header = ttk.Frame(window, padding=(12, 10))
        header.pack(fill="x")
        self.brief = tk.StringVar(value=DEFAULT_BRIEF)
        ttk.Entry(header, textvariable=self.brief, width=28).pack(side="left", fill="x", expand=True)
        ttk.Button(header, text="Generate map", command=self.request_generation).pack(side="left", padx=4)
        ttk.Button(header, text="Blank map", command=self.blank).pack(side="left", padx=6)
        self.palette = ttk.Combobox(header, values=("Slate", "Amethyst", "Juniper"), state="readonly", width=10)
        self.palette.pack(side="right")
        self.palette.bind("<<ComboboxSelected>>", lambda _: self.redraw())

        self.title = tk.StringVar()
        ttk.Entry(window, textvariable=self.title).pack(fill="x", padx=13)
        toolbar = ttk.Frame(window, padding=(12, 5))
        toolbar.pack(fill="x")
        self.tool = tk.StringVar(value="Beacon")
        for tool in ("Beacon", "Patrol", "Wall", "Erase"):
            ttk.Radiobutton(toolbar, text=tool, value=tool, variable=self.tool).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Undo", command=self.undo).pack(side="right")

        self.canvas = tk.Canvas(window, width=WIDTH, height=HEIGHT, bg="#101c2b", highlightthickness=0)
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", lambda e: setattr(self, "start", world(e.x, e.y)))
        self.canvas.bind("<ButtonRelease-1>", self.place)
        self.message = tk.StringVar(value="Click to place a beacon. Drag to draw a wall or patrol route.")
        ttk.Label(window, textvariable=self.message, wraplength=505).pack(anchor="w", padx=12, pady=4)
        actions = ttk.Frame(window, padding=(12, 4))
        actions.pack(fill="x")
        ttk.Button(actions, text="Playtest", command=lambda: self.use("play")).pack(side="left")
        ttk.Button(actions, text="Judge map", command=lambda: self.use("judge")).pack(side="left", padx=6)
        ttk.Button(actions, text="Save map…", command=lambda: self.use("save")).pack(side="right")
        self.start = None
        self.load(initial)

    def request_generation(self):
        def accept(design):
            if self.window.winfo_exists():
                self.load(design)
                self.message.set(f"{design.get('source', 'Inkling')} · {design['title']}")
        self.generate(self.brief.get(), self.message, accept)

    def load(self, design):
        self.design = deepcopy(design)
        self.title.set(design["title"])
        self.palette.current(design["palette"])
        self.history = []
        self.redraw()

    def blank(self):
        self.load(dict(title="Untitled map", palette=self.palette.current(), goals=[], walls=[], patrols=[]))

    def undo(self):
        if self.history:
            self.design = self.history.pop()
            self.redraw()

    def level(self):
        design = dict(self.design, title=self.title.get().strip(), palette=self.palette.current())
        return dict(self.config["level"], title=design["title"], design=design, mazeSeed=1,
                    goals=design["goals"], obstacles=[], visualSeed=120 + design["palette"])

    def redraw(self):
        draw_map(self.canvas, self.level(), guides=True)

    def place(self, event):
        if self.start is None:
            return
        ax, ay = self.start
        bx, by = world(event.x, event.y)
        self.start = None
        tool = self.tool.get()
        before = deepcopy(self.design)
        if tool == "Beacon":
            self.design["goals"].append(point(bx, by))
        elif tool == "Patrol" and math.dist((ax, ay), (bx, by)) >= .5:
            self.design["patrols"].append(dict(a=point(ax, ay), b=point(bx, by), speed=1.2))
        elif tool == "Wall" and abs(ax-bx) >= .5 and abs(ay-by) >= .5:
            self.design["walls"].append(dict(x=min(ax, bx), y=min(ay, by), w=abs(ax-bx), h=abs(ay-by)))
        elif tool == "Erase":
            self.erase(bx, by)
        if self.design != before:
            self.history.append(before)
            self.redraw()

    def erase(self, x, y):
        for key, items in self.design.items():
            if key not in ("goals", "patrols", "walls"):
                continue
            for index, item in enumerate(items):
                if key == "walls":
                    match = item["x"] <= x <= item["x"]+item["w"] and item["y"] <= y <= item["y"]+item["h"]
                else:
                    ends = (item,) if key == "goals" else (item["a"], item["b"])
                    match = any(math.dist((x, y), (end["x"], end["y"])) < .55 for end in ends)
                if match:
                    items.pop(index)
                    return

    def use(self, action):
        level = self.level()
        try:
            validate_design(level["design"])
            config = dict(self.config, layout="maze", designs=[level["design"]])
            if action == "play":
                self.play(config)
            elif action == "judge":
                self.judge(level, self.message)
            else:
                path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".json",
                                                    initialfile="cube-coach-map.json", filetypes=[("Map JSON", "*.json")])
                if path:
                    Path(path).write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
                    self.message.set(f"Saved {Path(path).name}")
        except (OSError, ValueError) as error:
            self.message.set(str(error))
