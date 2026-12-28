#!/usr/bin/env python3
"""Run structured decisions with a d3 model via Ollama's /v1/systemone endpoint.

Stdlib-only helper. Supports text state, optional still images (raw base64 in the
top-level ``images`` field), and typed questions: choice, score, noul.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


VALID_TYPES = {"choice", "score", "noul"}


def encode_image(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")
    return base64.b64encode(path.read_bytes()).decode("ascii")


def validate_questions(questions: dict[str, Any]) -> None:
    if not isinstance(questions, dict) or not questions:
        raise ValueError("'questions' must be a non-empty JSON object.")
    for qid, q in questions.items():
        if not isinstance(q, dict):
            raise ValueError(f"Question '{qid}' must be an object.")
        qtype = q.get("type")
        if qtype not in VALID_TYPES:
            raise ValueError(
                f"Question '{qid}': type must be one of {sorted(VALID_TYPES)}, got {qtype!r}."
            )
        if not q.get("instructions"):
            raise ValueError(f"Question '{qid}': missing 'instructions'.")
        if qtype == "choice":
            if not isinstance(q.get("criteria"), dict) or len(q["criteria"]) < 2:
                raise ValueError(
                    f"Question '{qid}': 'choice' requires 'criteria' object with >= 2 options."
                )
        elif qtype == "score":
            criteria = q.get("criteria")
            if not isinstance(criteria, list) or not (2 <= len(criteria) <= 10):
                raise ValueError(
                    f"Question '{qid}': 'score' requires 'criteria' array of 2-10 levels."
                )


def load_json_arg(raw: str) -> Any:
    p = Path(raw)
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8-sig"))
    return json.loads(raw)


def format_compact(result: dict[str, Any], elapsed: float) -> str:
    lines = [f"model={result.get('model')} elapsed={elapsed:.2f}s"]
    answers = result.get("answers", {})
    for qid, ans in answers.items():
        atype = ans.get("type")
        if atype == "choice":
            choice = ans.get("choice")
            prob = ans.get("probabilities", {}).get(choice, 0.0)
            conf = ans.get("confidence", 0.0)
            lines.append(f"  {qid}: {choice} (p={prob:.3f}, conf={conf:.3f})")
        elif atype == "noul":
            lines.append(f"  {qid}: yes={ans.get('noul', 0.0):.3f}")
        elif atype == "score":
            score = ans.get("score", 0.0)
            legend = ans.get("legend", {})
            max_idx = max((int(k) for k in legend.keys()), default=0)
            lines.append(
                f"  {qid}: score={score:.2f} (0..{max_idx} index, conf={ans.get('confidence', 0.0):.3f})"
            )
        else:
            lines.append(f"  {qid}: {json.dumps(ans)}")
    return "\n".join(lines)


def post_systemone(host: str, payload: dict[str, Any], timeout: int) -> dict[str, Any]:
    url = host.rstrip("/") + "/v1/systemone"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ollama HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Ollama at {url}: {exc.reason}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Query a d3 decision model via Ollama's /v1/systemone endpoint."
    )
    parser.add_argument("--request", help="Full request JSON file (model/state/questions/images).")
    parser.add_argument("--model", default="d3:4b", help="Ollama model tag (default: d3:4b).")
    parser.add_argument("--state", help="Text state or path to a UTF-8 text file.")
    parser.add_argument("--questions", help="Questions JSON file or inline JSON string.")
    parser.add_argument("--images", nargs="*", default=[], help="Still image paths to attach.")
    parser.add_argument(
        "--host",
        default=os.environ.get("OLLAMA_HOST", "http://localhost:11434"),
        help="Ollama base URL (default: $OLLAMA_HOST or http://localhost:11434).",
    )
    parser.add_argument("--timeout", type=int, default=120, help="HTTP timeout in seconds.")
    parser.add_argument("--compact", action="store_true", help="Print a concise summary.")
    parser.add_argument("--output", help="Optional path to write full JSON response.")
    args = parser.parse_args()

    if args.request:
        payload = load_json_arg(args.request)
        if args.model and "model" not in payload:
            payload["model"] = args.model
        if args.images:
            imgs = list(payload.get("images") or [])
            imgs.extend(encode_image(Path(p)) for p in args.images)
            payload["images"] = imgs
    else:
        if args.state is None or args.questions is None:
            parser.error("Provide --request, or both --state and --questions.")
        state_path = Path(args.state)
        state_val: Any = state_path.read_text(encoding="utf-8") if state_path.is_file() else args.state
        questions = load_json_arg(args.questions)
        payload = {
            "model": args.model,
            "state": state_val,
            "questions": questions,
        }
        if args.images:
            payload["images"] = [encode_image(Path(p)) for p in args.images]

    validate_questions(payload.get("questions", {}))

    t0 = time.perf_counter()
    result = post_systemone(args.host, payload, timeout=args.timeout)
    elapsed = time.perf_counter() - t0

    if args.output:
        Path(args.output).write_text(json.dumps(result, indent=2), encoding="utf-8")

    if args.compact:
        print(format_compact(result, elapsed))
    else:
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
