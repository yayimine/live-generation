"""Image-and-text judging over a local llama.cpp endpoint."""
import base64
import binascii
import json
import os
import struct
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from arena_image import PNG_SIGNATURE, render_arena
from game_config import configured_level, validate_level
from protocol import condense_run, validate_rating
from run_metrics import summarize

MODEL = "inkling-2-mini"
MAX_IMAGE_BYTES = 1_500_000


def judge_prompt(run):
    evidence = {"run": condense_run(run), "metrics": summarize(run)}
    return (
        "Judge this finished Cube Coach run using the arena image and the recorded telemetry. "
        "Cyan is the player, yellow marks uncollected goals, and gray blocks are solid. "
        "Use telemetry for timing, hit order, completion and path efficiency; "
        "a final frame alone cannot show those. "
        "Give up to 6 points for fraction of goals completed (round to nearest), "
        "0–2 for route quality (0 for a run that stays stuck or idle without a hit), "
        "and 2 for a clear within half the timer or 1 for a slower clear. "
        "Incomplete runs get 0 time points. The minimum overall rating is 1. "
        'Return only a JSON object with one integer from 1 to 10, e.g. {"rating":7}. '
        "Movement mask bits are W=1, A=2, S=4, D=8.\n"
        + json.dumps(evidence, separators=(",", ":"), allow_nan=False)
    )


def image_data(run, supplied):
    if supplied is None:
        return base64.b64encode(render_arena(run)).decode("ascii")
    if not isinstance(supplied, str) or len(supplied) > (MAX_IMAGE_BYTES + 2) // 3 * 4:
        raise ValueError("Arena image must be a PNG under 1.5 MB.")
    try:
        decoded = base64.b64decode(supplied, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Arena image has invalid base64.") from error
    if len(decoded) < 33 or not decoded.startswith(PNG_SIGNATURE) or decoded[12:16] != b"IHDR":
        raise ValueError("Arena image is not a PNG.")
    width, height = struct.unpack(">II", decoded[16:24])
    if not 40 <= width <= 1024 or not 40 <= height <= 1024 or len(decoded) > MAX_IMAGE_BYTES:
        raise ValueError("Arena PNG must be 40–1024 pixels per side and under 1.5 MB.")
    return supplied


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def complete(content, port, max_tokens, timeout):
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("CUBE_COACH_RUNTIME_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    request = Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                      data=json.dumps(payload).encode(), headers=headers)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            answer = json.load(response)["choices"][0]["message"]["content"]
    except HTTPError as error:
        with error:
            body = error.read(2048).decode("utf-8", errors="replace")
        raise RuntimeError(f"Inkling runtime returned HTTP {error.code}: {body}") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError("Inkling vision runtime is unavailable or still loading.") from error
    try:
        return json.loads(answer)
    except (ValueError, TypeError) as error:
        raise RuntimeError("Inkling did not return valid JSON.") from error


def next_level(run, score, port):
    facts = summarize(run)
    prompt = (
        "Design the next round of a top-down WASD game. Use the previous results to "
        "choose a fair challenge. If the player struggled, use fewer goals and blocks. "
        "If the player cleared quickly, add a challenge. Return only one JSON object "
        "with integer goalCount (1–8), obstacleCount (0–5), and seconds (15–90). "
        'Example: {"goalCount":3,"obstacleCount":2,"seconds":40}.\n'
        + json.dumps(dict(facts, rating=score), separators=(",", ":"))
    )
    plan = complete([{"type": "text", "text": prompt}], port, 400, 45)
    if not isinstance(plan, dict):
        raise ValueError("Expected a level plan.")
    for key, minimum, maximum in (("goalCount", 1, 8), ("obstacleCount", 0, 5), ("seconds", 15, 90)):
        if type(plan.get(key)) is not int or not minimum <= plan[key] <= maximum:
            raise ValueError(f"Invalid {key} for the next level.")
    goals, blocks, seconds = plan["goalCount"], plan["obstacleCount"], plan["seconds"]
    config = dict(plan, layout="random", level={
        "title": "Inkling challenge",
        "description": f"Collect {goals} yellow {'goal' if goals == 1 else 'goals'} "
                       f"before {seconds} seconds run out.",
        "seconds": seconds,
    })
    return validate_level(configured_level(config))


def request_rating(run, supplied_image, port, generate_level=False):
    content = [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image_data(run, supplied_image)}},
        {"type": "text", "text": judge_prompt(run)},
    ]
    try:
        score = validate_rating(complete(content, port, 768, 120))
    except ValueError as error:
        raise RuntimeError("Inkling did not return a valid numeric rating.") from error
    result = dict(score, source="Inkling 2 Mini (image + text)")
    if generate_level:
        try:
            result["nextLevel"] = next_level(run, score["rating"], port)
            result["feedback"] = "Inkling set the next round’s goals, obstacles, and time."
        except (ValueError, RuntimeError) as error:
            result["notice"] = f"Could not generate the next level. {error}"
    return result
