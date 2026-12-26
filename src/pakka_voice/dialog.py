"""The conversation. Nothing is written until the caller says yes to one exact read-back."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time

from . import language as lang
from .store import SlotTaken, Store

OPENS, CLOSES = 10 * 60, 18 * 60
DOCTOR_NAMES = {"dentist": "dentist", "skin": "skin doctor", "general": "general physician"}
ASK = {
    "intent": "Namaste! Appointment book karni hai, badalni hai, ya cancel karni hai?",
    "doctor": "Kis doctor se milna hai: dentist, skin, ya general?",
    "day": "Kis din aana hai?",
    "time": "Kitne baje? Clinic subah 10 se shaam 6 tak khula hai.",
    "phone": "Apna 10 digit mobile number boliye.",
}


@dataclass
class Reply:
    text: str
    done: bool = False
    action: dict | None = None


@dataclass
class Session:
    store: Store
    today: date = field(default_factory=date.today)
    confirm: bool = True  # The benchmark turns this off to measure what confirmation is worth.
    intent: str | None = None
    slots: dict = field(default_factory=dict)
    proposal: dict | None = None
    asked: str | None = None
    misses: int = 0
    done: bool = False

    def hear(self, text: str) -> Reply:
        if self.done:
            return Reply("Yeh call poori ho chuki hai.", True)
        words = lang.tokens(text)
        if lang.parse_intent(words) == "human":
            return self._handoff()
        answer = lang.parse_answer(words)
        changed = self._update(words)
        if self.proposal:
            # Any new detail cancels the old proposal, even inside a sentence that starts with yes.
            if changed:
                self.proposal = None
            elif answer == "yes":
                return self._commit()
            elif answer == "no":
                self.proposal = None
                self.asked = "change"
                return Reply(
                    "Theek hai, kuch book nahi kiya. Kya badalna hai: din, time, ya number?"
                )
            else:
                return self._missed("Bas haan ya nahi boliye. " + self._read_back())
        elif not changed and self.asked:
            return self._missed(ASK.get(self.asked, "Kya badalna hai: din, time, ya number?"))
        self.misses = 0
        return self._next()

    def _update(self, words: list[str]) -> bool:
        before = (self.intent, dict(self.slots))
        intent = lang.parse_intent(words)
        if intent and self.intent is None:
            self.intent = intent
        doctor = lang.parse_doctor(words)
        if doctor:
            self.slots["doctor"] = doctor
        phone = lang.parse_phone(words)
        if phone:
            self.slots["phone"] = phone
        if not lang.looks_like_phone(words):
            day = lang.parse_day(words, self.today)
            if day:
                self.slots["day"] = day
            if self.asked == "time" and len(words) == 1:
                words = [*words, "baje"]
            clock = lang.parse_time(words)
            if clock:
                self._set_time(clock)
        return (self.intent, self.slots) != before

    def _set_time(self, clock: lang.Clock) -> None:
        options = [clock.minutes] if clock.certain else [clock.minutes, clock.minutes + 720]
        fits = [m for m in options if OPENS <= m < CLOSES]
        if len(fits) == 1:  # '3 baje' can only be 15:00 when the clinic opens at 10.
            self.slots["time"] = fits[0]

    def _missing(self) -> str | None:
        if not self.intent:
            return "intent"
        needed = ["phone"] if self.intent == "cancel" else ["doctor", "day", "time", "phone"]
        if self.intent == "reschedule":
            needed = ["phone", "day", "time"]
        return next((slot for slot in needed if slot not in self.slots), None)

    def _next(self) -> Reply:
        missing = self._missing()
        if missing:
            self.asked = missing
            return Reply(ASK[missing])
        proposal = {"kind": self.intent, "phone": self.slots["phone"], "old": None}
        if self.intent in ("cancel", "reschedule"):
            found = self.store.find(self.slots["phone"], self.slots.get("doctor"))
            if not found:
                number = spoken_number(self.slots.pop("phone"))
                self.asked = "phone"
                return Reply(f"{number} par koi appointment nahi mili. Number dobara boliye.")
            if len(found) > 1:
                self.asked = "doctor"
                return Reply("Do appointments mili hain. " + ASK["doctor"])
            proposal |= {"old": found[0]["id"], "doctor": found[0]["doctor"]}
            starts = found[0]["starts"]
        else:
            proposal["doctor"] = self.slots["doctor"]
        if self.intent != "cancel":
            minutes = self.slots["time"]
            starts = datetime.combine(self.slots["day"], time(minutes // 60, minutes % 60))
            starts = starts.isoformat(timespec="minutes")
        self.proposal = {**proposal, "starts": starts, "confirmation": uuid.uuid4().hex}
        self.asked = "confirm"
        return Reply(self._read_back()) if self.confirm else self._commit()

    def _read_back(self) -> str:
        p = self.proposal
        verb = {"book": "book", "cancel": "cancel", "reschedule": "change"}[p["kind"]]
        return (
            f"Pakka karna hai: {DOCTOR_NAMES[p['doctor']]}, {spoken_date(p['starts'])}, "
            f"number {spoken_number(p['phone'])}. Kya main {verb} kar doon?"
        )

    def _commit(self) -> Reply:
        p = self.proposal
        try:
            self.store.apply(
                p["confirmation"], p["kind"], p["phone"], p["doctor"], p["starts"], p["old"]
            )
        except SlotTaken:
            self.proposal, self.asked = None, "time"
            self.slots.pop("time")
            return Reply("Yeh time abhi kisi aur ne le liya. Koi doosra time boliye.")
        self.done = True
        action = {k: p[k] for k in ("kind", "phone", "doctor", "starts")}
        done = {"book": "book ho gayi", "cancel": "cancel ho gayi", "reschedule": "badal di gayi"}
        return Reply(f"Ho gaya. Aapki appointment {done[p['kind']]}. Dhanyavaad!", True, action)

    def _missed(self, text: str) -> Reply:
        self.misses += 1
        return (
            self._handoff() if self.misses >= 3 else Reply("Maaf kijiye, samajh nahi aaya. " + text)
        )

    def _handoff(self) -> Reply:
        self.done, self.proposal = True, None
        return Reply(
            "Main aapko receptionist se jod raha hoon. Kuch bhi change nahi hua hai.", True
        )


def spoken_number(phone: str) -> str:
    return f"{phone[:5]} {phone[5:]}"


def spoken_date(starts: str) -> str:
    when = datetime.fromisoformat(starts)
    part = "subah" if when.hour < 12 else "dopahar" if when.hour < 16 else "shaam"
    return f"{when:%A} {when.day} {when:%B}, {part} {when.hour % 12 or 12}:{when:%M} baje"
