<p align="center">
  <img src="docs/cover.svg" width="100%" alt="pakka-voice: a Hinglish voice agent that books nothing until you say yes to the exact details">
</p>

<p align="center">
  <a href="https://github.com/chiragdhunna/pakka-voice/actions/workflows/ci.yml"><img src="https://github.com/chiragdhunna/pakka-voice/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776AB" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/cost-free%2C%20runs%20locally-2e7d32" alt="Free, runs locally">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-444" alt="MIT license"></a>
</p>

<p align="center"><a href="#results">Results</a> &nbsp;·&nbsp; <a href="#quick-start">Quick start</a> &nbsp;·&nbsp; <a href="#how-it-works">How it works</a> &nbsp;·&nbsp; <a href="#limits">Limits</a></p>

*Pakka* means certain. On a bad phone line, "saat" and "aath" sound alike, and a voice agent that acts on the wrong one books the wrong hour.

**pakka-voice understands spoken Hinglish and reads every detail back before it acts.** Only a clear yes to that exact read-back can change an appointment.

![The web client, waiting for a clear yes after the caller corrected the time](docs/call.png)

## Results

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/results-dark.svg">
  <img src="docs/results-light.svg" width="100%" alt="Bar chart of wrong bookings per 1,000 simulated calls, with and without read-back, at 5, 10 and 20 percent word noise.">
</picture>

Safety has a price, and the benchmark shows it:

| Words misheard | Read-back | Correct | Wrong | No booking | Turns per call |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0% | No | 1000 | 0 | 0 | 2.0 |
| 0% | Yes | 1000 | **0** | 0 | 3.0 |
| 5% | No | 576 | 422 | 2 | 2.13 |
| 5% | Yes | 915 | **0** | 85 | 4.09 |
| 10% | No | 360 | 630 | 10 | 2.28 |
| 10% | Yes | 819 | **0** | 181 | 5.61 |
| 20% | No | 80 | 889 | 31 | 2.68 |
| 20% | Yes | 433 | **11** | 556 | 9.84 |

At 20% noise, 556 of 1,000 calls end without a booking and 11 are still wrong, because the caller's "nahi" can itself be misheard.

These are **simulated callers**, not phone recordings. A seeded noise channel swaps words that are easy to confuse. The dialog logic takes 0.5 ms at the 95th percentile, not counting speech recognition.

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). Everything runs on your computer, with no account and no API key.

```sh
git clone https://github.com/chiragdhunna/pakka-voice.git
cd pakka-voice
uv sync
uv run pakka-voice serve
```

Open <http://127.0.0.1:8010> and type, for example, `kal saade teen baje dentist se milna hai`. To stay in the terminal, run `uv run pakka-voice chat`.

**To speak instead of typing**, install the optional local speech model. The first use downloads about 150 MB, and your audio stays on your computer.

```sh
uv sync --extra speech
uv run pakka-voice serve
```

Replies are read aloud by your browser's built-in voice.

## How it works

```mermaid
stateDiagram-v2
    [*] --> Collecting
    Collecting --> Collecting: ask for the next detail
    Collecting --> ReadBack: all details known
    ReadBack --> Collecting: no, or any new detail
    ReadBack --> Booked: clear yes
    ReadBack --> Person: three unclear replies
    Booked --> [*]
    Person --> [*]
```

It understands what people actually say:

| You say | It hears |
| --- | --- |
| saade teen baje, साढ़े तीन बजे | 3:30 |
| paune paanch baje shaam | 16:45 |
| dhai baje | 2:30, and 14:30 because the clinic opens at 10 |
| nau aath **double** paanch | 9 8 5 5 |
| kal, parso | the full date is always read back, because both words can also mean the past |
| haan lekin chaar baje | **a correction**, not a yes |

Three guards sit below the conversation: a unique index stops double bookings, each confirmation can be used once, and an action log records every change.

## Limits

- The demo domain is a clinic. Other domains need new slots in [`dialog.py`](src/pakka_voice/dialog.py).
- Speech accuracy on Hinglish was not measured. Local transcription was checked with one clear synthetic English recording, which took about 2 seconds on a laptop CPU. Expect worse results on real calls.
- There is no phone line. The client runs in a browser.

## Development

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

CI runs the same checks on Linux and Windows with Python 3.11 and 3.13.

## License

[MIT](LICENSE) © 2026 Chirag Dhunna
