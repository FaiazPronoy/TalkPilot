"""Command line: talkpilot sim, talkpilot serve, talkpilot bench, talkpilot audio."""

from __future__ import annotations

import asyncio
import json
import sys

import typer

app = typer.Typer(
    add_completion=False, no_args_is_help=True, help="TalkPilot, a Banglish voice agent."
)


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf:
            reconf(encoding="utf-8")


@app.command()
def sim(
    script: str = typer.Option(
        "", help="Replay a built in script: cancel, address, dispatched, return, attack, policy."
    ),
    as_json: bool = typer.Option(False, "--json", help="Print the full turn log as JSON."),
) -> None:
    """Text simulator with mock providers. Type to talk, or replay a script."""
    _utf8()
    from talkpilot.sim import interactive, run_script

    if not script:
        asyncio.run(interactive())
        return
    log = asyncio.run(run_script(script))
    if as_json:
        print(json.dumps(log, ensure_ascii=False, indent=2))
        return
    for t in log:
        if "summary" in t:
            print("\nactions:", json.dumps(t["summary"]["actions"], ensure_ascii=False))
            continue
        if t["caller"]:
            print(f"\ncaller > {t['caller']}")
        print(f"agent  > {t['agent']}")
        for e in t["tools"]:
            mode = "dry run" if e["dry_run"] else "run"
            args = json.dumps(e["args"], ensure_ascii=False)
            print(f"         [{e['tool']} {mode}: {e['code']}] {args}")


@app.command()
def serve(
    host: str = typer.Option("", help="Bind address. Default 127.0.0.1."),
    port: int = typer.Option(0, help="Port. Default 8765."),
) -> None:
    """Run the call server and web UI."""
    import uvicorn

    from talkpilot.config import settings

    s = settings()
    h = host or s.host
    p = port or s.port
    print(f"TalkPilot on http://{h}:{p}  mode={s.mode}")
    uvicorn.run("talkpilot.server:create_app", factory=True, host=h, port=p, log_level="warning")


@app.command()
def bench(
    suite: str = typer.Option("offline", help="offline (no key) or live (uses the Gemini key)."),
    seed: int = typer.Option(42, help="Random seed for scenarios and noise."),
    limit: int = typer.Option(0, help="Live suite only: number of scenarios per configuration."),
    out: str = typer.Option(
        "", help="Output JSON path. Default evidence/bench/<suite>-seed<seed>.json"
    ),
    parts: str = typer.Option("stt,llm,tts,e2e", help="Live suite only: parts to run."),
    cap: float = typer.Option(1.0, help="Live suite only: stop at this estimated spend (USD)."),
    pace: float = typer.Option(1.0, help="Live suite only: seconds between provider calls."),
) -> None:
    """Run TalkPilotBench and save a result file with machine, commit and seed."""
    _utf8()
    from talkpilot.bench.runner import run_suite

    path = run_suite(
        suite,
        seed=seed,
        limit=limit,
        out=out or None,
        parts=[p.strip() for p in parts.split(",") if p.strip()],
        cap=cap,
        pace=pace,
    )
    print(f"saved {path}")


@app.command()
def audio(
    count: int = typer.Option(60, help="Number of synthetic caller clips to generate."),
    seed: int = typer.Option(42),
) -> None:
    """Generate Tier A synthetic caller audio with Gemini TTS (needs the key)."""
    _utf8()
    from talkpilot.bench.audio_gen import generate

    generate(count=count, seed=seed)


tierb = typer.Typer(no_args_is_help=True, help="Tier B consented recordings (tooling only).")
app.add_typer(tierb, name="tierb")


@tierb.command("add")
def tierb_add(
    speaker_id: str,
    prompts: str = typer.Option(..., help="Text file: one prompt per line, same order as files."),
    files: list[str] = typer.Argument(..., help="WAV files recorded by the speaker."),  # noqa: B008
) -> None:
    """Ingest a consenting speaker's clips. Refuses without consent and owner approval."""
    _utf8()
    from pathlib import Path

    from talkpilot.bench.tierb import ConsentError, add_clips

    texts = [t for t in Path(prompts).read_text(encoding="utf-8").splitlines() if t.strip()]
    try:
        n = add_clips(speaker_id, [Path(f) for f in files], texts)
    except ConsentError as exc:
        raise SystemExit(f"refused: {exc}") from exc
    print(f"added {n} clips for {speaker_id}")


@tierb.command("withdraw")
def tierb_withdraw(speaker_id: str) -> None:
    """Delete a speaker's recordings and metadata at their request."""
    from talkpilot.bench.tierb import withdraw

    print(f"removed {withdraw(speaker_id)} clips for {speaker_id}")


if __name__ == "__main__":
    app()
