from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import simulate
from .dialog import ASK, Session
from .server import App, make_server
from .speech import Recognizer, SpeechUnavailable
from .store import Store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pakka-voice")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="open the web client")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8010)
    serve.add_argument("--db", default="pakka.db")
    serve.add_argument("--model", default="base", help="faster-whisper model name")
    commands.add_parser("chat", help="talk to the agent in the terminal")
    listen = commands.add_parser("transcribe", help="transcribe an audio file locally")
    listen.add_argument("audio", type=Path)
    listen.add_argument("--model", default="base")
    bench = commands.add_parser("bench", help="simulate calls on a noisy line")
    bench.add_argument("--calls", type=int, default=1000)
    bench.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    if args.command == "serve":
        server = make_server(App(Store(args.db), args.model), args.host, args.port)
        print(f"Pakka Voice is running at http://{args.host}:{args.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Stopped.")
    elif args.command == "chat":
        session = Session(Store(), asked="intent")
        print(f"AGENT  {ASK['intent']}")
        while not session.done:
            try:
                heard = input("YOU    ")
            except EOFError:
                break
            reply = session.hear(heard)
            print(f"AGENT  {reply.text}")
    elif args.command == "transcribe":
        try:
            print(Recognizer(args.model).transcribe(args.audio.read_bytes()))
        except SpeechUnavailable as error:
            print(error, file=sys.stderr)
            return 1
    else:
        result = simulate.run(args.calls)
        print(
            f"{'Noise':>6} {'Read-back':>10} {'Correct':>9} {'Wrong':>7} {'None':>6} {'Turns':>6}"
        )
        for row in result["rows"]:
            print(
                f"{row['noise']:>6.0%} {'yes' if row['confirm'] else 'no':>10} {row['correct']:>9}"
                f" {row['wrong']:>7} {row['no_booking']:>6} {row['turns_per_call']:>6}"
            )
        if args.out:
            args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return 0
