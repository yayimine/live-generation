"""Queue one Inkling map at a time without blocking either play client."""
from collections import OrderedDict
import json
import sys
import threading

from coach_paths import DATA
from inkling_judge import complete
from map_recipe import CellCollision, DEFAULT_BRIEF, SCHEMA, compact, decode, map_prompt, repair_collisions, seeded_recipe


def generate_map(brief, seed, port):
    prompt = map_prompt(brief, seed)
    rejected = None
    repaired = None
    remark = ""
    for _ in range(2):
        try:
            answer = complete(prompt + remark, port, 180, 32, response_schema=SCHEMA, raw=True,
                              temperature=.65, seed=seed,
                              reasoning_budget=(24, "Return the map object now."))
        except (RuntimeError, KeyError, TypeError) as error:
            print(f"Inkling map unavailable: {error}", file=sys.stderr, flush=True)
            break
        try:
            recipe = json.loads(answer)
            design = decode(recipe)
        except (ValueError, TypeError) as error:
            if rejected is None and isinstance(answer, str) and answer.strip():
                rejected = answer[:1000]
            if isinstance(error, CellCollision):
                repaired = decode(repair_collisions(recipe), source="Inkling (repaired)")
            remark = f" Correct the previous map: {error}"
            continue
        if rejected:
            record_preference(prompt, design["recipe"], rejected)
        return dict(seed=seed, design=design)

    design = repaired or decode(seeded_recipe(seed, brief), source="Procedural")
    if rejected:
        record_preference(prompt, design["recipe"], rejected)
    return dict(seed=seed, design=design)


def record_preference(prompt, chosen, rejected):
    try:
        folder = DATA / "map-dpo"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "observed.jsonl").open("a", encoding="utf-8") as file:
            file.write(compact(dict(prompt=prompt, chosen=chosen, rejected=rejected)) + "\n")
    except OSError as error:
        print(f"Could not record map preference: {error}", file=sys.stderr, flush=True)


class MapQueue:
    def __init__(self, port):
        self.port = port
        self.lock = threading.Lock()
        self.pending = False
        self.ready = OrderedDict()

    def poll(self, request):
        seed, brief = request.get("seed"), request.get("brief") or DEFAULT_BRIEF
        if type(seed) is not int or not 1 <= seed < 2**31 or not isinstance(brief, str) or len(brief) > 240:
            raise ValueError("A map request needs a 31-bit seed and a brief of at most 240 characters.")
        with self.lock:
            if seed in self.ready:
                return self.ready[seed]
            if not self.pending:
                self.pending = True
                threading.Thread(target=self.build, args=(brief, seed), daemon=True).start()
        return None

    def build(self, brief, seed):
        try:
            result = generate_map(brief, seed, self.port)
            with self.lock:
                self.ready[seed] = result
                if len(self.ready) > 16:
                    self.ready.popitem(last=False)
            print(f"{result['design']['source']} map ready: {result['design']['title']}", file=sys.stderr, flush=True)
        finally:
            with self.lock:
                self.pending = False
