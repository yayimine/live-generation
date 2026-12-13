"""Image-and-text judging over a local llama.cpp endpoint."""
import base64
import binascii
from functools import lru_cache
import json
import os
import struct
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from arena_image import PNG_SIGNATURE, map_preview, render_arena
from game_config import configured_level, validate_level
from protocol import condense_run, validate_map_review, validate_rating
from maze import map_walls
from run_metrics import summarize
from time_forecast import (MAX_ROUND_SECONDS, apply_timer, forecast_prompt, pack_layout,
                           route_hint, validate_forecast)

MODEL = "inkling-2-mini"
MAX_IMAGE_BYTES = 1_500_000


def judge_prompt(run, generate_level=False):
    replay = condense_run(run)
    level = replay["level"]
    facts = summarize(run)
    evidence = {
        **facts,
        "goals": level["goals"],
        "obstacles": level.get("obstacles") or [],
        "hits": replay["hits"],
        "finalPosition": replay.get("finalPosition"),
        "input_summary": replay["input_summary"],
    }
    prompt = (
        "Score this WASD run using image and facts. Cyan is player, yellow is uncollected "
        "goals, gray is solid blocks. Goal points: round(6×goals_hit/goals_total). "
        "Route points: 0 for idle or stuck, 1 for some progress, 2 for efficient movement. "
        "Time points: 2 for a clear within half the limit, 1 for a slower clear, "
        "0 otherwise. Add points, minimum 1. W=1 A=2 S=4 D=8. "
    )
    if generate_level:
        prompt += (
            "Also choose the next arena: easier after struggle, harder after a fast clear. "
            "Use goalCount 1–8, obstacleCount 0–5, seconds 15–90. "
            'Return only integer JSON like {"rating":7,"goalCount":3,"obstacleCount":2,"seconds":40}. '
        )
    else:
        prompt += 'Return only integer JSON like {"rating":7}. '
    return prompt + "\n" + json.dumps(evidence, separators=(",", ":"), allow_nan=False)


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


def complete(content, port, max_tokens, timeout, *, reasoning_budget=None, response_schema=None, raw=False,
             temperature=0, seed=None):
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": content}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if reasoning_budget is not None:
        payload["reasoning_budget_tokens"], payload["reasoning_budget_message"] = reasoning_budget
    if response_schema is not None:
        payload["response_format"] = {"type": "json_object", "schema": response_schema}
    if seed is not None:
        payload["seed"] = seed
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
    if raw:
        return answer
    try:
        return json.loads(answer)
    except (ValueError, TypeError) as error:
        raise ValueError("Inkling did not return valid JSON.") from error


def request_art_prompts(seed, maze, style, port):
    cues = ("Use a clear patrol silhouette after recent obstacle contacts. " if style & 2 else "")
    cues += ("Keep the moss dark so lit beacons stand out. " if style & 1 else "")
    prompt = (
        "Write two short asset captions for a top-down lantern maze. "
        f"Maze seed {maze}, art seed {seed}. Use these to vary the silhouettes. {cues}"
        "Patrol: one red creature or automaton with a recognizable silhouette and pale eyes, top view. "
        "Moss: one low dark green patch of moss or ferns for a dungeon floor, top view. "
        "Describe each object alone, in 8–20 words with concrete features and colors. "
        'Return only JSON with two strings, like {"patrol":"red bat with angular wings, top view",'
        '"moss":"dark green moss with three rounded tufts, top view"}.'
    )
    plan = complete(prompt, port, 160, 40, reasoning_budget=(24, "Give the two captions now as JSON."))
    names = ("patrol", "moss")
    if not isinstance(plan, dict) or any(not isinstance(plan.get(name), str)
                                        or not 1 <= len(plan[name].strip()) <= 180 for name in names):
        raise ValueError("Inkling did not return two valid art captions.")
    return tuple(plan[name].strip() for name in names)


def request_map_review(level, port):
    validate_level(level)
    image = base64.b64encode(map_preview(level)).decode("ascii")
    design = level.get("design") or {}
    geometry = dict(walls=map_walls(level), blocks=level.get("obstacles") or [],
                    orderedBeacons=level["goals"], patrolLanes=design.get("patrols", []))
    prompt = (
        "You are reviewing the visual design of a top-down pixel-art map. Grade only the map shown. "
        "Score visual composition and use of space (4 points), readable and deliberate red enemy placement "
        "(2 points), the visual hierarchy and placement of ordered yellow beacons (2 points), and how well "
        "the palette, sprites and terrain fit together (2 points). Cyan marks the starting point. "
        "Use geometry to support what you can see. Give one specific strength and one specific improvement. "
        'Return only JSON with an integer rating from 1 to 10 and short feedback, for example '
        '{"rating":7,"feedback":"The central entrance reads clearly. Separate the two east beacons."}. '
        f"Geometry: {json.dumps(geometry, separators=(',', ':'))}"
    )
    content = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + image}},
               {"type": "text", "text": prompt}]
    result = complete(content, port, 460, 100, reasoning_budget=(100, "Give the visual map critique now as JSON."))
    return validate_map_review(result)


def next_level(plan):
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
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image_data(run, supplied_image)}}
    try:
        review = complete([image, {"type": "text", "text": judge_prompt(run, generate_level)}],
                          port, 768, 85 if generate_level else 120)
        score = validate_rating(review)
    except ValueError as error:
        if not generate_level:
            raise RuntimeError("Inkling did not return a valid numeric rating.") from error
        # Preserve rating-only recovery when a joint answer cannot be parsed.
        try:
            score = validate_rating(complete([image, {"type": "text", "text": judge_prompt(run)}],
                                             port, 768, 85))
        except ValueError as retry_error:
            raise RuntimeError("Inkling did not return a valid numeric rating.") from retry_error
        result = dict(score, source="Inkling 2 Mini (image + text)")
        result["notice"] = "Inkling could only rate this run. No next level was generated."
        return result
    result = dict(score, source="Inkling 2 Mini (image + text)")
    if generate_level:
        try:
            result["nextLevel"] = next_level(review)
            result["feedback"] = "Inkling set the next round’s goals, obstacles, and time."
        except ValueError as error:
            result["notice"] = f"Could not generate the next level. {error}"
    return result


@lru_cache(maxsize=32)
def predict_seconds(image, prompt, port):
    content = [
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + image}},
        {"type": "text", "text": prompt},
    ]
    return validate_forecast(complete(content, port, 768, 100,
                                      reasoning_budget=(256, "Give the best estimate now as JSON.")))


def request_forecast(level, speed, history, port, *, timed=False, local_estimate=None):
    hint = route_hint(level, speed)
    image = image_data({"level": level, "hits": []}, None)
    try:
        estimate = predict_seconds(image, forecast_prompt(level, speed, history, hint), port)
        source = "Inkling 2 Mini (image + text)"
    except (RuntimeError, ValueError):
        if hint is None and local_estimate is None:
            raise RuntimeError("No valid forecast or route estimate is available.")
        estimate = min(90, max(1, round(local_estimate if local_estimate is not None else hint)))
        source = "Route estimate"
    if level.get("mazeSeed"):
        next_level = dict(level, playerSpeed=speed)
    elif timed:
        next_level = dict(level, seconds=MAX_ROUND_SECONDS, playerSpeed=speed,
                          description="Aim for a 15–25 second clear.")
    else:
        next_level = apply_timer(level, estimate)
    return {
        "estimatedSeconds": estimate,
        "source": source,
        "nextLevel": next_level,
        "compactLevel": dict(pack_layout(next_level), s=next_level["seconds"], p=speed),
    }
