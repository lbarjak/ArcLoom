"""One-shot live model pilot driver for Experiment 002 (standard library only).

The driver makes exactly one direct request per prepared prompt, in a recorded
order, without retries or tools, and records raw responses privately. It reads
the provider credential from OPENROUTER_API_KEY; no credential is ever written
to disk or to the sanitized output.
"""
import argparse
import datetime
import json
import os
import pathlib
import time
import urllib.error
import urllib.request

SYSTEM_MESSAGE = "Follow the user's task and output contract."
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214"
DEFAULT_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_ORDER = "word64-hex,c,numeric-patch,object-json,numeric-rows"


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def request_bound(prompt_bytes, max_tokens, prompt_price, completion_price):
    # Conservative bound: one token per prompt byte, double the explicit output
    # limit for reasoning/accounting differences, and the largest listed endpoint
    # prices for this exact model.
    return prompt_bytes * prompt_price + 2 * max_tokens * completion_price


def run(args):
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY is not set")
    prompts_dir = args.prompts.resolve()
    private_dir = args.private_dir.resolve()
    private_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    arms = args.order.split(",")
    if len(arms) != len(set(arms)) or set(arms) != set(args.arms.split(",")):
        raise SystemExit("--order must be a permutation of --arms")
    prompts = {}
    for arm in arms:
        data = (prompts_dir / (arm + ".txt")).read_bytes()
        prompts[arm] = data.decode("utf-8")

    records = []
    spent_bound = 0.0
    spent_reported = 0.0
    for index, arm in enumerate(arms, 1):
        prompt = prompts[arm]
        bound = request_bound(len(prompt.encode("utf-8")), args.max_tokens,
                              args.max_prompt_price, args.max_completion_price)
        if spent_bound + bound > args.budget:
            records.append({"arm": arm, "order_index": index, "attempted": False,
                            "error": "conservative budget check would exceed USD budget"})
            continue
        body = {
            "model": args.model,
            "messages": [
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "reasoning": {"effort": args.reasoning_effort},
            "stream": False,
        }
        payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
        req = urllib.request.Request(
            args.endpoint, data=payload, method="POST",
            headers={"Authorization": "Bearer " + key,
                     "Content-Type": "application/json",
                     "Accept": "application/json"},
        )
        started = utc_now()
        t0 = time.monotonic()
        status = None
        raw = None
        error = None
        content = None
        try:
            with urllib.request.urlopen(req, timeout=args.timeout) as resp:
                status = resp.status
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            raw = exc.read()
            error = "HTTPError"
        except Exception as exc:  # timeout, connection failure, etc.
            error = type(exc).__name__ + ": " + str(exc)
        latency = round(time.monotonic() - t0, 3)
        envelope = None
        if raw:
            (private_dir / (f"{index:02d}-{arm}.response.bin")).write_bytes(raw)
            try:
                envelope = json.loads(raw.decode("utf-8"))
            except Exception:
                envelope = None
        if isinstance(envelope, dict) and isinstance(envelope.get("error"), dict):
            error = "provider_error: " + str(envelope["error"].get("message", "unknown"))
        if error is None and not isinstance(envelope, dict):
            error = "invalid JSON response"
        choice = {}
        usage = None
        if isinstance(envelope, dict):
            choices = envelope.get("choices")
            if isinstance(choices, list) and choices:
                choice = choices[0] if isinstance(choices[0], dict) else {}
            usage = envelope.get("usage")
        message_candidate = choice.get("message")
        message = message_candidate if isinstance(message_candidate, dict) else {}
        content = message.get("content")
        if content is not None and not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=True)
        cost = None
        if isinstance(usage, dict) and isinstance(usage.get("cost"), (int, float)):
            cost = float(usage["cost"])
            spent_reported += cost
        spent_bound += bound
        submitted = status is not None or error is not None
        record = {
            "arm": arm,
            "order_index": index,
            "attempted": submitted,
            "started_at": started,
            "latency_seconds": latency,
            "http_status": status,
            "error": error,
            "request": {
                "endpoint": args.endpoint,
                "model": args.model,
                "system_message": SYSTEM_MESSAGE,
                "prompt_sha256": args.prompt_hashes[arm],
                "prompt_utf8_bytes": len(prompt.encode("utf-8")),
                "max_tokens": args.max_tokens,
                "temperature": args.temperature,
                "reasoning_effort": args.reasoning_effort,
                "stream": False,
                "tools": [],
                "conservative_cost_bound_usd": round(bound, 8),
            },
            "response": {
                "provider": envelope.get("provider") if isinstance(envelope, dict) else None,
                "model": envelope.get("model") if isinstance(envelope, dict) else None,
                "content": content,
                "reasoning": message.get("reasoning"),
                "refusal": message.get("refusal"),
                "finish_reason": choice.get("finish_reason"),
                "native_finish_reason": choice.get("native_finish_reason"),
                "usage": usage,
                "reported_cost_usd": cost,
            },
        }
        records.append(record)
        print(f"[{index}/5] {arm}: status={status} latency={latency}s "
              f"finish={record['response']['finish_reason']} "
              f"content_bytes={len((content or '').encode('utf-8'))} "
              f"error={error}", flush=True)
        # Write answers for the existing judge.
        if content is not None:
            (private_dir / (arm + ".answer.txt")).write_text(content, encoding="utf-8")

    summary = {
        "schema": "arcloom-experiment-002-pilot-v1",
        "generated_at": utc_now(),
        "settings": {
            "endpoint": args.endpoint,
            "model": args.model,
            "provider": "openrouter",
            "system_message": SYSTEM_MESSAGE,
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "reasoning_effort": args.reasoning_effort,
            "stream": False,
            "tools": [],
            "order_seed": args.seed,
            "order": arms,
            "budget_usd": args.budget,
            "budget_price_assumptions_per_token": {
                "prompt": args.max_prompt_price,
                "completion": args.max_completion_price,
                "completion_safety_factor": 2,
            },
        },
        "attempted_count": sum(1 for r in records if r.get("attempted")),
        "conservative_spent_bound_usd": round(spent_bound, 8),
        "reported_spent_usd": round(spent_reported, 8),
        "records": records,
    }
    args.sanitized.parent.mkdir(parents=True, exist_ok=True)
    args.sanitized.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.sanitized}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompts", type=pathlib.Path, required=True)
    parser.add_argument("--private-dir", type=pathlib.Path, required=True)
    parser.add_argument("--sanitized", type=pathlib.Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--order", default=DEFAULT_ORDER)
    parser.add_argument("--arms", default="c,object-json,numeric-rows,word64-hex,numeric-patch")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--budget", type=float, default=1.0)
    parser.add_argument("--max-prompt-price", type=float, default=0.0000009)
    parser.add_argument("--max-completion-price", type=float, default=0.00000365)
    args = parser.parse_args()
    hashes = {}
    for arm in args.order.split(","):
        import hashlib
        hashes[arm] = hashlib.sha256((args.prompts / (arm + ".txt")).read_bytes()).hexdigest()
    args.prompt_hashes = hashes
    run(args)


if __name__ == "__main__":
    main()
