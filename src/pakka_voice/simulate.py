"""A simulated caller on a bad line, used to measure wrong bookings with and without read-back.

The caller has a fixed goal and replies to what the agent says. Every utterance passes through a
seeded noise channel that makes the substitutions speech recognition makes on Hinglish numbers.
"""

from __future__ import annotations

import random
import statistics
import time
from datetime import date, datetime, timedelta

from .dialog import Session
from .language import tokens
from .store import Store

WORDS = "zero ek do teen chaar paanch chhe saat aath nau das gyarah barah".split()
CONFUSIONS = {
    "saat": ["aath", "saade"], "aath": ["saat"], "teen": ["ek", "tees"], "do": ["nau"],
    "nau": ["do"], "ek": ["teen"], "chaar": ["paanch"], "paanch": ["chaar"], "chhe": ["teen"],
    "das": ["barah"], "gyarah": ["barah"], "barah": ["gyarah"], "kal": ["aaj"], "parso": ["kal"],
    "saade": ["sava"], "sava": ["saade"], "subah": ["shaam"], "shaam": ["subah"],
    "dentist": ["agent"], "skin": ["scheme"], "haan": ["nahi"], "nahi": ["haan"], "zero": ["do"],
}  # fmt: skip
TODAY = date(2027, 1, 4)


def distort(text: str, rate: float, rng: random.Random) -> str:
    heard = []
    for word in text.split():
        roll = rng.random()
        if roll < rate and word in CONFUSIONS:
            heard.append(rng.choice(CONFUSIONS[word]))
        elif roll < rate * 0.3:
            continue
        else:
            heard.append(word)
    return " ".join(heard)


class Caller:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.doctor = rng.choice(["dentist", "skin", "general"])
        self.offset = rng.choice([1, 2])
        self.hour = rng.choice([10, 11, 12, 1, 2, 3, 4, 5])
        self.half = rng.random() < 0.35 and self.hour not in (1, 2)
        self.phone = str(rng.choice([6, 7, 8, 9])) + "".join(rng.choices("0123456789", k=9))
        hour24 = self.hour if self.hour >= 10 else self.hour + 12
        day = TODAY + timedelta(days=self.offset)
        starts = datetime(day.year, day.month, day.day, hour24, 30 if self.half else 0)
        self.goal = {
            "kind": "book",
            "phone": self.phone,
            "doctor": self.doctor,
            "starts": starts.isoformat(timespec="minutes"),
        }

    def day(self) -> str:
        return {1: "kal", 2: "parso"}[self.offset]

    def time(self) -> str:
        return ("saade " if self.half else "") + WORDS[self.hour] + " baje"

    def digits(self) -> str:
        return " ".join(WORDS[int(d)] for d in self.phone)

    def speak(self, session: Session) -> str:
        if session.proposal:
            wrong = [
                k for k in ("doctor", "starts", "phone") if session.proposal[k] != self.goal[k]
            ]
            if not wrong:
                return "haan ji sahi hai"
            say = {
                "doctor": f"nahi mujhe {self.doctor} doctor chahiye",
                "starts": f"nahi galat hai {self.day()} {self.time()}",
                "phone": f"nahi galat number {self.digits()}",
            }
            return say[wrong[0]]
        return {
            None: f"mujhe {self.doctor} se {self.day()} {self.time()} appointment book karni hai",
            "intent": "appointment book karni hai",
            "doctor": f"{self.doctor} doctor",
            "day": f"{self.day()} aana hai",
            "time": self.time(),
            "phone": f"mera number {self.digits()}",
        }.get(session.asked, f"{self.day()} {self.time()}")


def run(
    calls: int = 1000, seed: int = 11, rates=(0.0, 0.05, 0.1, 0.2), max_turns: int = 14
) -> dict:
    rows, latencies = [], []
    for rate in rates:
        for confirm in (False, True):
            correct = wrong = turns = 0
            for number in range(calls):
                rng = random.Random(f"{seed}-{rate}-{number}")
                caller, session = Caller(rng), Session(Store(), TODAY, confirm)
                for _ in range(max_turns):
                    heard = distort(caller.speak(session), rate, rng)
                    started = time.perf_counter()
                    reply = session.hear(heard)
                    latencies.append((time.perf_counter() - started) * 1000)
                    turns += 1
                    if reply.done:
                        break
                actions = session.store.actions()
                for action in actions:
                    action.pop("at")
                correct += actions == [caller.goal]
                wrong += bool(actions) and actions != [caller.goal]
            rows.append(
                {
                    "noise": rate,
                    "confirm": confirm,
                    "calls": calls,
                    "correct": correct,
                    "wrong": wrong,
                    "no_booking": calls - correct - wrong,
                    "turns_per_call": round(turns / calls, 2),
                }
            )
    return {
        "simulated": True,
        "seed": seed,
        "rows": rows,
        "agent_ms_p50": round(statistics.median(latencies), 3),
        "agent_ms_p95": round(statistics.quantiles(latencies, n=20)[18], 3),
    }


__all__ = ["Caller", "distort", "run", "tokens"]
