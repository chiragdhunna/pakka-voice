"""Understands the Hinglish a caller actually says: mixed script, spoken digits and local times."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

DEVANAGARI = {
    "हाँ": "haan", "हां": "haan", "जी": "ji", "नहीं": "nahi", "नही": "nahi", "सही": "sahi",
    "गलत": "galat", "कल": "kal", "परसों": "parso", "आज": "aaj", "सुबह": "subah", "शाम": "shaam",
    "दोपहर": "dopahar", "बजे": "baje", "साढ़े": "saade", "सवा": "sava", "पौने": "paune",
    "ढाई": "dhai", "डेढ़": "dedh", "डॉक्टर": "doctor", "दांत": "daant", "दाँत": "daant",
    "बुखार": "bukhar", "त्वचा": "skin", "अपॉइंटमेंट": "appointment", "बुक": "book",
    "कैंसल": "cancel", "रद्द": "cancel", "बदल": "badal", "नंबर": "number", "मेरा": "mera",
    "शून्य": "zero", "एक": "ek", "दो": "do", "तीन": "teen", "चार": "chaar", "पांच": "paanch",
    "पाँच": "paanch", "छह": "chhe", "छः": "chhe", "सात": "saat", "आठ": "aath", "नौ": "nau",
    "दस": "das", "ग्यारह": "gyarah", "बारह": "barah", "सोमवार": "monday", "मंगलवार": "tuesday",
    "बुधवार": "wednesday", "गुरुवार": "thursday", "शुक्रवार": "friday", "शनिवार": "saturday",
    "रविवार": "sunday",
}  # fmt: skip
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

ONES = {
    "zero": 0, "shunya": 0, "oh": 0, "ek": 1, "one": 1, "do": 2, "two": 2, "teen": 3, "tin": 3,
    "three": 3, "chaar": 4, "char": 4, "four": 4, "paanch": 5, "panch": 5, "five": 5, "chhe": 6,
    "che": 6, "chhah": 6, "six": 6, "saat": 7, "sat": 7, "seven": 7, "aath": 8, "aat": 8,
    "eight": 8, "nau": 9, "no": 9, "nine": 9,
}  # fmt: skip
HOURS = {k: v for k, v in ONES.items() if v and k != "no"} | {
    "das": 10, "ten": 10, "gyarah": 11, "gyara": 11, "eleven": 11, "barah": 12, "bara": 12,
    "twelve": 12,
}  # fmt: skip
WEEKDAYS = {
    "monday": 0, "somvar": 0, "somwar": 0, "tuesday": 1, "mangalvar": 1, "mangalwar": 1,
    "wednesday": 2, "budhvar": 2, "budhwar": 2, "thursday": 3, "guruvar": 3, "guruwar": 3,
    "friday": 4, "shukravar": 4, "shukrawar": 4, "saturday": 5, "shanivar": 5, "shaniwar": 5,
    "sunday": 6, "ravivar": 6, "raviwar": 6, "itwar": 6,
}  # fmt: skip
DOCTORS = {
    "dentist": ("dentist", "dental", "daant", "dant", "tooth", "teeth"),
    "skin": ("skin", "dermatologist", "rash", "pimple", "khujli"),
    "general": ("general", "physician", "bukhar", "fever", "khansi", "cough", "checkup"),
}
YES = {"haan", "han", "haanji", "yes", "yeah", "sahi", "correct", "pakka", "confirm", "theek", "ok"}
NO = {"nahi", "nahin", "na", "galat", "wrong", "mat", "nope"}


def tokens(text: str) -> list[str]:
    text = text.translate(DIGITS).lower()
    for source, target in DEVANAGARI.items():
        text = re.sub(rf"(?<!\S){source}(?=[\s,।.?!]|$)", target, text)
    return re.findall(r"[a-z]+|\d+(?::\d\d)?|[\u0900-\u097f]+", text)


def parse_phone(words: list[str]) -> str | None:
    """Join spoken digits, including 'double nine' and 'triple zero', into a 10-digit number."""
    best, run, repeat = "", "", 1
    for word in [*words, "|"]:
        if word in ("double", "dabal"):
            repeat = 2
        elif word in ("triple", "tripal"):
            repeat = 3
        elif word.isdigit():
            run += word * repeat if len(word) == 1 else word
            repeat = 1
        elif word in ONES:
            run += str(ONES[word]) * repeat
            repeat = 1
        else:
            if len(run) > len(best):
                best = run
            run, repeat = "", 1
    if len(best) == 12 and best.startswith("91"):
        best = best[2:]
    return best if len(best) == 10 and best[0] in "6789" else None


def looks_like_phone(words: list[str]) -> bool:
    return sum(len(w) if w.isdigit() else 1 for w in words if w.isdigit() or w in ONES) >= 7


@dataclass(frozen=True)
class Clock:
    minutes: int
    certain: bool  # False when the caller did not say morning or evening


def parse_time(words: list[str]) -> Clock | None:
    part = None
    if {"subah", "morning", "am"} & set(words):
        part = "am"
    elif {"shaam", "sham", "evening", "dopahar", "afternoon", "pm", "raat"} & set(words):
        part = "pm"
    value = None
    for index, word in enumerate(words):
        following = words[index + 1] if index + 1 < len(words) else ""
        hour = HOURS.get(following, int(following) if following.isdigit() else None)
        if word in ("dhai", "adhai"):
            value = 150
        elif word in ("dedh", "ded"):
            value = 90
        elif word in ("saade", "sadhe", "sade", "sava", "savaa", "paune") and hour:
            value = hour * 60 + {"p": -15}.get(word[0], 15 if word.startswith("sav") else 30)
        elif re.fullmatch(r"\d{1,2}:\d\d", word):
            hours, minutes = map(int, word.split(":"))
            value = hours * 60 + minutes if hours < 24 and minutes < 60 else None
        elif following in ("baje", "am", "pm", "bje", "clock", "o"):
            hour = HOURS.get(word, int(word) if word.isdigit() and int(word) <= 23 else None)
            if hour and value is None:
                value = hour * 60
        if value is not None:
            break
    if value is None:
        return None
    if value >= 13 * 60:
        return Clock(value, True)
    base = value % 720
    if part:
        return Clock(base + (720 if part == "pm" else 0), True)
    return Clock(value, False)


def parse_day(words: list[str], today: date) -> date | None:
    if "aaj" in words or "today" in words:
        return today
    # 'kal' and 'parso' mean both past and future. A booking can only be in the future, and the
    # read-back always says the full date so that the caller can object.
    if "kal" in words or "tomorrow" in words:
        return today + timedelta(days=1)
    if "parso" in words or "parson" in words:
        return today + timedelta(days=2)
    for word in words:
        if word in WEEKDAYS:
            return today + timedelta(days=(WEEKDAYS[word] - today.weekday() - 1) % 7 + 1)
    return None


def parse_doctor(words: list[str]) -> str | None:
    found = {name for name, keys in DOCTORS.items() if set(keys) & set(words)}
    return found.pop() if len(found) == 1 else None


def parse_intent(words: list[str]) -> str | None:
    said = set(words)
    if said & {"cancel", "radd", "cancle"}:
        return "cancel"
    if said & {"reschedule", "badal", "badalna", "change", "shift"}:
        return "reschedule"
    if said & {"human", "insaan", "receptionist", "operator"}:
        return "human"
    if said & {"book", "appointment", "dikhana", "milna", "booking", "chahiye"}:
        return "book"
    return None


def parse_answer(words: list[str]) -> str | None:
    """'yes', 'no' or None. A mixed answer such as 'haan... nahi' counts as no."""
    said = set(words)
    if said & NO or "no" in said:
        return "no"
    return "yes" if said & YES else None
