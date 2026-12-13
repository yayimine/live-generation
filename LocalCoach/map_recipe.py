"""Decode a small Inkling map recipe into playable arena geometry."""
import json
import random
import re

GRID = "abcdefghij.lmnopqrstu"
CELLS = GRID.replace(".", "")
DEFAULT_BRIEF = "A lantern maze with a strong silhouette and ordered beacons"
LIMITS = {"w": (2, 7), "g": (4, 6), "e": (2, 5)}
TITLE = r"^[A-Za-z0-9][A-Za-z0-9 '-]{1,27}$"


class CellCollision(ValueError):
    pass


SCHEMA = {
    "type": "object",
    "properties": {
        "n": {"type": "string", "pattern": TITLE},
        "p": {"type": "integer", "enum": [0, 1, 2]},
        **{key: {"type": "string", "pattern": f"^[{CELLS}{CELLS.upper() if key != 'g' else ''}]{{{low},{high}}}$"}
           for key, (low, high) in LIMITS.items()},
    },
    "required": ["n", "p", "w", "g", "e"],
    "additionalProperties": False,
}


def compact(recipe):
    return json.dumps(recipe, separators=(",", ":"))


def map_prompt(brief, seed):
    return (
        "Design a top-down game map. Respond with one compact JSON object with n,p,w,g,e only. "
        "Grid rows north to south: abcdefg / hij.lmn / opqrstu. Dot is the fixed player spawn. "
        "n is a 2-28 character title using letters, digits, spaces, hyphens or apostrophes. "
        "p is palette 0 slate, 1 amethyst or 2 juniper. "
        "w lists 2-7 wall cells, g lists 4-6 lowercase beacon cells in pickup order, "
        "e lists 2-5 patrol cells. For w and e lowercase means horizontal and uppercase means vertical. "
        "Each cell may appear only once total, ignoring case. "
        "Use the brief to choose a wall silhouette, spaced patrols and a route with a clear beginning and end. "
        f"Vary the composition using seed {seed}. Brief: {json.dumps(brief, ensure_ascii=False)}"
    )


def validate_recipe_fields(recipe):
    if not isinstance(recipe, dict) or set(recipe) != set(SCHEMA["required"]):
        raise ValueError("Use the five map recipe fields n, p, w, g and e.")
    if (not isinstance(recipe["n"], str) or not re.fullmatch(TITLE, recipe["n"]) or
            type(recipe["p"]) is not int or not 0 <= recipe["p"] <= 2):
        raise ValueError("Invalid map title or palette.")
    for key, (low, high) in LIMITS.items():
        value = recipe[key]
        if not isinstance(value, str) or not re.fullmatch(SCHEMA["properties"][key]["pattern"], value):
            raise ValueError(f"Invalid map cell string {key}. Use {low}–{high} valid cells.")


def repair_collisions(recipe):
    """Keep each first placement and relocate overlapping cells without changing the theme."""
    validate_recipe_fields(recipe)
    available = set(CELLS) - set((recipe["w"] + recipe["g"] + recipe["e"]).lower())
    taken = set()
    fixed = dict(recipe)
    for key in ("g", "e", "w"):
        cells = []
        for cell in recipe[key]:
            slot = cell.lower()
            if slot in taken:
                row, col = divmod(GRID.index(slot), 7)
                slot = min(available, key=lambda candidate: (
                    abs(row - GRID.index(candidate) // 7) + abs(col - GRID.index(candidate) % 7), candidate))
                available.remove(slot)
            taken.add(slot)
            cells.append(slot.upper() if cell.isupper() else slot)
        fixed[key] = "".join(cells)
    return fixed


def decode(recipe, *, source="Inkling"):
    from game_config import point, validate_design

    validate_recipe_fields(recipe)
    taken = (recipe["w"] + recipe["g"] + recipe["e"]).lower()
    if len(set(taken)) != len(taken):
        raise CellCollision("A grid cell is occupied more than once.")

    def center(cell):
        row, column = divmod(GRID.index(cell.lower()), 7)
        return (column - 3) * 2.45, (1 - row) * 3.1

    walls, patrols = [], []
    for cell in recipe["w"]:
        x, y = center(cell)
        w, h = (0.7, 1.6) if cell.isupper() else (1.6, 0.7)
        walls.append(dict(x=x - w / 2, y=y - h / 2, w=w, h=h))
    for cell in recipe["e"]:
        x, y = center(cell)
        dx, dy = (0, .95) if cell.isupper() else (.95, 0)
        patrols.append(dict(a=point(x - dx, y - dy), b=point(x + dx, y + dy), speed=1.2))
    return validate_design(dict(title=recipe["n"], palette=recipe["p"], walls=walls,
                                goals=[point(*center(cell)) for cell in recipe["g"]], patrols=patrols,
                                source=source, recipe=compact(recipe)))


def seeded_recipe(seed, brief=""):
    rng = random.Random(seed)
    cells = list(CELLS)
    rng.shuffle(cells)
    title = re.sub(r"[^A-Za-z0-9 '-]+", " ", brief).strip(" '-")
    if not title or brief == DEFAULT_BRIEF:
        title = rng.choice(("Lantern", "Moss", "Moon", "Ember", "Slate")) + " " + rng.choice(
            ("Court", "Vault", "Crossing", "Garden"))
    title = (title + " map") if len(title) < 2 else title[:28].rstrip()

    def oriented(cells):
        return "".join(cell.upper() if rng.randrange(2) else cell for cell in cells)

    g, e, w = rng.randint(4, 6), rng.randint(2, 5), rng.randint(3, 7)
    palette = next((i for i, color in enumerate(("slate", "amethyst", "juniper"))
                    if color in brief.casefold()), rng.randrange(3))
    return {"n": title, "p": palette, "w": oriented(cells[g+e:g+e+w]),
            "g": "".join(cells[:g]), "e": oriented(cells[g:g+e])}
