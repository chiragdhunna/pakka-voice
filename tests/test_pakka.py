import json
import threading
import urllib.error
import urllib.request
from datetime import date

import pytest

from pakka_voice import language as lang
from pakka_voice import simulate
from pakka_voice.dialog import Session
from pakka_voice.server import App, make_server
from pakka_voice.store import Store

TODAY = date(2027, 1, 4)  # a Monday
PHONE = "nau aath saat chhe double paanch chaar teen do ek"


@pytest.mark.parametrize(
    ("said", "minutes", "certain"),
    [
        ("saade teen baje", 210, False),
        ("sava gyarah baje subah", 675, True),
        ("paune paanch baje shaam", 1005, True),
        ("dhai baje", 150, False),
        ("dedh baje dopahar", 810, True),
        ("साढ़े तीन बजे", 210, False),
        ("4 pm", 960, True),
        ("15:30", 930, True),
    ],
)
def test_spoken_times(said, minutes, certain):
    assert lang.parse_time(lang.tokens(said)) == lang.Clock(minutes, certain)


def test_phone_forms():
    assert lang.parse_phone(lang.tokens(PHONE)) == "9876554321"
    assert lang.parse_phone(lang.tokens("+91 98765 54321")) == "9876554321"
    assert lang.parse_phone(lang.tokens("triple nine 8765432")) == "9998765432"
    assert lang.parse_phone(lang.tokens("nau aath saat")) is None


def test_weekday_is_always_in_the_future():
    assert lang.parse_day(["monday"], TODAY) == date(2027, 1, 11)
    assert lang.parse_day(["friday"], TODAY) == date(2027, 1, 8)


def book(session):
    session.hear("mujhe dentist se kal saade teen baje appointment chahiye")
    return session.hear("mera number " + PHONE)


def test_nothing_is_written_before_yes():
    store = Store()
    session = Session(store, TODAY)
    reply = book(session)
    assert "98765 54321" in reply.text and "Tuesday 5 January" in reply.text
    assert store.actions() == []
    assert session.hear("haan ji").action["starts"] == "2027-01-05T15:30"
    assert len(store.actions()) == 1


def test_yes_with_a_new_detail_is_a_correction():
    store = Store()
    session = Session(store, TODAY)
    book(session)
    reply = session.hear("haan lekin chaar baje")
    assert store.actions() == [] and "4:00" in reply.text
    assert session.hear("haan").action["starts"].endswith("16:00")


@pytest.mark.parametrize("said", ["haan nahi", "nahi", "galat hai"])
def test_mixed_or_negative_answers_never_book(said):
    store = Store()
    session = Session(store, TODAY)
    book(session)
    session.hear(said)
    assert store.actions() == []


def test_unclear_answers_hand_off_without_acting():
    store = Store()
    session = Session(store, TODAY)
    book(session)
    for _ in range(3):
        reply = session.hear("hmm hello awaaz aa rahi hai")
    assert reply.done and store.actions() == []


def test_cancel_and_reschedule():
    store = Store()
    first = Session(store, TODAY)
    book(first)
    first.hear("haan")
    move = Session(store, TODAY)
    move.hear("appointment badalna hai " + PHONE)
    move.hear("parso 11 baje")
    assert move.hear("haan").action["starts"] == "2027-01-06T11:00"
    assert [a["starts"] for a in store.find("9876554321")] == ["2027-01-06T11:00"]
    cancel = Session(store, TODAY)
    cancel.hear("cancel karna hai")
    cancel.hear(PHONE)
    cancel.hear("haan")
    assert store.find("9876554321") == []


def test_double_booking_is_refused():
    store = Store()
    first, second = Session(store, TODAY), Session(store, TODAY)
    book(first)
    book(second)
    first.hear("haan")
    reply = second.hear("haan")
    assert "doosra time" in reply.text and len(store.actions()) == 1


def test_action_is_applied_once():
    store = Store()
    for _ in range(2):
        store.apply("same", "book", "9876554321", "skin", "2027-01-05T10:00")
    assert len(store.actions()) == 1


def test_read_back_reduces_wrong_bookings():
    rows = simulate.run(calls=150, rates=(0.0, 0.1))["rows"]
    clean = [row for row in rows if row["noise"] == 0]
    assert all(row["wrong"] == 0 and row["correct"] == 150 for row in clean)
    without, with_gate = (row for row in rows if row["noise"] == 0.1)
    assert with_gate["wrong"] < without["wrong"] / 5


def test_http_round_trip():
    server = make_server(App(Store()), port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def post(path, body):
        request = urllib.request.Request(base + path, json.dumps(body).encode())
        with urllib.request.urlopen(request) as response:
            return json.loads(response.read())

    try:
        assert b"Pakka Voice" in urllib.request.urlopen(base + "/").read()
        key = post("/api/start", {})["session"]
        assert post("/api/say", {"session": key, "text": "skin doctor book"})["state"]["doctor"]
        with pytest.raises(urllib.error.HTTPError) as error:
            post("/api/say", {"session": "nope", "text": "x"})
        assert error.value.code == 400
    finally:
        server.shutdown()
        server.server_close()
