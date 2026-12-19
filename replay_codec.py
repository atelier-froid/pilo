"""Versioned JSON for one replay, including shared tracking links and quote lines."""

import json
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import messages


def dumps(state: dict) -> str:
    # Number mutable containers in traversal order. Pairs preserve key types and
    # insertion order even if the storage engine reorders JSON object members.
    seen: dict[int, int] = {}

    def encode(value: Any) -> Any:
        kind = type(value)
        if value is None or kind in (str, int, float, bool):
            return value
        if kind in (dict, list, set):
            if id(value) in seen:
                return ["ref", seen[id(value)]]
            seen[id(value)] = len(seen)
            if kind is dict:
                return ["dict", [[encode(k), encode(v)] for k, v in value.items()]]
            if kind is set:
                # Stable even for mixed types and across processes with different hash seeds.
                return ["set", [encode(v) for v in sorted(value, key=repr)]]
            return ["list", [encode(v) for v in value]]
        if kind is tuple:
            return ["tuple", [encode(v) for v in value]]
        if kind is messages.Alert:
            return ["alert", value.template, value.price, encode(value.fields)]
        if kind in (datetime, date):
            return [kind.__name__, value.isoformat()]
        if kind is timedelta:
            return ["timedelta", value.days, value.seconds, value.microseconds]
        if kind is Decimal:
            return ["decimal", str(value)]
        raise TypeError(f"Unsupported replay value: {kind.__name__}")

    return json.dumps(["pilo-1", encode(state)], allow_nan=False, separators=(",", ":"))


def loads(payload: str) -> dict:
    seen: list[Any] = []

    def decode(value: Any) -> Any:
        if value is None or type(value) in (str, int, float, bool):
            return value
        match value:
            case ["ref", int(index)] if type(index) is int and 0 <= index < len(seen):
                return seen[index]
            case ["dict", list(items)]:
                mapping: dict = {}
                seen.append(mapping)
                for pair in items:
                    if not isinstance(pair, list) or len(pair) != 2:
                        raise ValueError("Invalid replay entry")
                    key, item = pair
                    # Assignment evaluates the right side before the key.
                    decoded_key = decode(key)
                    mapping[decoded_key] = decode(item)
                return mapping
            case ["list", list(items)]:
                sequence: list = []
                seen.append(sequence)
                sequence.extend(decode(item) for item in items)
                return sequence
            case ["set", list(items)]:
                members: set = set()
                seen.append(members)
                members.update(decode(item) for item in items)
                return members
            case ["tuple", list(items)]:
                return tuple(decode(item) for item in items)
            case ["alert", str(template), price, fields]:
                return messages.Alert(template, price=price, **decode(fields))
            case ["datetime", str(stamp)]:
                return datetime.fromisoformat(stamp)
            case ["date", str(day)]:
                return date.fromisoformat(day)
            case ["timedelta", int(days), int(seconds), int(micros)]:
                return timedelta(days, seconds, micros)
            case ["decimal", str(amount)]:
                return Decimal(amount)
        raise ValueError("Invalid replay value")

    match json.loads(payload):
        case ["pilo-1", ["dict", _] as root]:
            try:
                return decode(root)
            except (
                TypeError,
                KeyError,
                IndexError,
                OverflowError,
                InvalidOperation,
            ) as exc:
                raise ValueError("Invalid replay value") from exc
    raise ValueError("Invalid replay format")
