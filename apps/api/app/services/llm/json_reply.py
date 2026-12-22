"""Reads JSON out of a model's reply. Imports nothing from the app, so the recorded
study results can be scored without any keys."""

import json


def first_json_object(text: str) -> dict | None:
    """The first JSON object in `text`, tolerating code fences and chatter."""
    decoder = json.JSONDecoder()
    for start, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[start:])
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None
