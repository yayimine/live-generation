"""Replay summarization and validation for the local Inkling coach."""
from game_config import validate_level


def condense_run(run):
    # Aggregate the full input history without changing the saved replay.
    durations = {}
    events = run["inputs"]
    for index, event in enumerate(events):
        end = events[index + 1]["time"] if index + 1 < len(events) else run["duration"]
        seconds = max(0.0, min(end, run["duration"]) - max(0.0, event["time"]))
        mask = event["mask"]
        durations[mask] = durations.get(mask, 0.0) + seconds
    replay = {key: value for key, value in run.items() if key not in ("id", "inputs")}
    replay["input_summary"] = {
        "event_count": len(events),
        "seconds_by_mask": {mask: round(seconds, 3) for mask, seconds in sorted(durations.items())},
    }
    return replay


def validate_rating(value):
    if not isinstance(value, dict):
        raise ValueError('review must be a JSON object')
    if type(value.get('rating')) is not int or not 1 <= value['rating'] <= 10:
        raise ValueError('rating must be an integer from 1 to 10')
    return {"rating": value["rating"]}


def validate_map_review(value):
    rating = validate_rating(value)["rating"]
    feedback = value.get("feedback")
    if not isinstance(feedback, str) or not 1 <= len(feedback.strip()) <= 700:
        raise ValueError("Expected a short visual critique with the map rating.")
    return {"rating": rating, "feedback": feedback.strip()}

def validate_review(value):
    if isinstance(value, dict) and "estimatedSeconds" in value:
        estimate = value["estimatedSeconds"]
        if type(estimate) is not int or not 1 <= estimate <= 90:
            raise ValueError("Estimated completion time must be 1–90 whole seconds.")
        validate_level(value.get("nextLevel"))
        return value
    validate_rating(value)
    if set(value) <= {"rating", "source", "notice"}:
        return value
    if not isinstance(value.get('feedback'), str) or not value['feedback'].strip():
        raise ValueError('feedback is required')
    validate_level(value.get("nextLevel"))
    return value
