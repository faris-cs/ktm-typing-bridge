"""Human-paced OS keyboard output for the local KTM extension bridge."""

from __future__ import annotations

import random
import threading
import time


_typing_lock = threading.Lock()
_stop_event = threading.Event()
_keyboard = None
_key_api = None

_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")
_ROW_OFFSETS = (0.0, 0.25, 0.75)
_POSITIONS = {
    char: (index + _ROW_OFFSETS[row], row)
    for row, chars in enumerate(_ROWS)
    for index, char in enumerate(chars)
}
_FINGER = {
    **dict.fromkeys("qaz", "lp"), **dict.fromkeys("wsx", "lr"),
    **dict.fromkeys("edc", "lm"), **dict.fromkeys("rfvtgb", "li"),
    **dict.fromkeys("yhnujm", "ri"), **dict.fromkeys("ik,", "rm"),
    **dict.fromkeys("ol.", "rr"), **dict.fromkeys("p;/", "rp"),
}


def stop_current() -> None:
    """Request an immediate stop; any held key is released in its finally block."""
    _stop_event.set()


def _keyboard_api():
    global _keyboard, _key_api
    if _keyboard is None:
        from pynput.keyboard import Controller, Key, KeyCode

        _keyboard = Controller()
        _key_api = (Key, KeyCode)
    return _keyboard, _key_api


def _interruptible_wait(seconds: float) -> bool:
    return not _stop_event.wait(max(0.0, seconds))


def _press_for(keyboard, key, hold_seconds: float) -> bool:
    keyboard.press(key)
    try:
        return _interruptible_wait(hold_seconds)
    finally:
        keyboard.release(key)


def _adjacent_key(character: str) -> str:
    character = character.lower()
    if character not in _POSITIONS:
        return character
    x, y = _POSITIONS[character]
    choices = []
    for candidate, (cx, cy) in _POSITIONS.items():
        distance = abs(cx - x) + abs(cy - y) * 1.2
        if candidate != character and distance <= 1.55:
            choices.append(candidate)
    return random.choice(choices) if choices else character


def _transition_factor(previous: str, current: str) -> float:
    previous, current = previous.lower(), current.lower()
    if previous in _POSITIONS and current in _POSITIONS:
        if _FINGER.get(previous) == _FINGER.get(current):
            return 1.30
        if previous in "qwertasdfgzxcvb" and current in "yuiophjklbnm":
            return 0.84
        if previous in "yuiophjklbnm" and current in "qwertasdfgzxcvb":
            return 0.84
    return 1.0


def _type_key(keyboard, Key, KeyCode, character: str) -> bool:
    return _press_for(keyboard, KeyCode.from_char(character), random.uniform(0.045, 0.085))


def _backspace(keyboard, Key) -> bool:
    return _press_for(keyboard, Key.backspace, random.uniform(0.045, 0.085))


def type_word(word: str, wpm: float = 135.0, add_space: bool = True) -> dict[str, object]:
    """Type one word with jitter, QWERTY-aware gaps, and occasional corrections."""
    if not isinstance(word, str) or not word or len(word) > 128:
        raise ValueError("word must be a non-empty string of at most 128 characters")
    if any(character.isspace() for character in word):
        raise ValueError("word must not contain whitespace")
    if not isinstance(wpm, (int, float)) or isinstance(wpm, bool) or not 20 <= wpm <= 300:
        raise ValueError("wpm must be between 20 and 300")
    if not isinstance(add_space, bool):
        raise ValueError("add_space must be a boolean")
    if not _typing_lock.acquire(blocking=False):
        raise RuntimeError("another word is already being typed")

    try:
        _stop_event.clear()
        keyboard, (Key, KeyCode) = _keyboard_api()
        if len(word) > 7 and not _interruptible_wait(random.uniform(0.075, 0.135)):
            return {"ok": True, "stopped": True}

        factors = [1.0]
        factors.extend(_transition_factor(word[index - 1], word[index]) for index in range(1, len(word)))
        average_factor = sum(factors) / len(factors)
        target_cycle = 12.0 / float(wpm)
        typos = 0

        for index, character in enumerate(word):
            if _stop_event.is_set():
                return {"ok": True, "stopped": True}
            factor = factors[index] / average_factor
            hold = random.uniform(0.045, 0.085)
            emitted = character
            if character.isalpha() and random.random() < 0.015:
                emitted = _adjacent_key(character)
                typos += 1
            if not _press_for(keyboard, KeyCode.from_char(emitted), hold):
                return {"ok": True, "stopped": True, "typos": typos}

            if emitted != character:
                if not _interruptible_wait(random.uniform(0.130, 0.180)):
                    return {"ok": True, "stopped": True, "typos": typos}
                if not _backspace(keyboard, Key):
                    return {"ok": True, "stopped": True, "typos": typos}
                if not _press_for(keyboard, KeyCode.from_char(character), random.uniform(0.045, 0.085)):
                    return {"ok": True, "stopped": True, "typos": typos}

            jittered_cycle = target_cycle * factor + random.gauss(0.0, target_cycle * 0.07)
            gap = max(0.004, jittered_cycle - hold)
            if not _interruptible_wait(gap):
                return {"ok": True, "stopped": True, "typos": typos}

        if add_space:
            if not _press_for(keyboard, Key.space, random.uniform(0.045, 0.085)):
                return {"ok": True, "stopped": True, "typos": typos}
        return {"ok": True, "stopped": False, "typos": typos}
    finally:
        _typing_lock.release()
