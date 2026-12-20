"""Pre-registered, pinned, multi-attempt live model pilot driver.

Standard library only. Reads OPENROUTER_API_KEY from the environment; never
writes the credential or raw provider envelopes into the repository.
"""
import argparse
import datetime
import hashlib
import json
import os
import pathlib
import random
import time
import urllib.error
import urllib.request

ARMS = ("c", "object-json", "numeric-rows", "word64-hex", "numeric-patch")
SYSTEM_MESSAGE = "Follow the user's task and output contract."
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214"
DEFAULT_ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_PIN = "relace/prime"
DEFAULT_PROVIDER = "Relace"
DEFAULT_SERVICE_TIER = "priority"
DEFAULT_MAX_TOKENS = 4096
DEFAULT_TEMPERATURE = 0.0
DEFAULT_REASONING_EFFORT = "low"
DEFAULT_PROMPT_PRICE = 0.00000002
DEFAULT_COMPLETION_PRICE = 0.0000001
DEFAULT_COMPLETION_SAFETY = 2
DEFAULT_FEE_SAFETY = 2
DEFAULT_FRAMING_TOKENS = 512
DEFAULT_BUDGET = 1.0


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def request_bound(prompt_bytes, settings):
    prompt_tokens = prompt_bytes + settings["framing_token_allowance"]
    core = (prompt_tokens * settings["prompt_price_per_token"]
            + settings["completion_safety_factor"] * settings["max_tokens"]
            * settings["completion_price_per_token"])
    return settings["fee_tax_safety_factor"] * core


def make_schedule(prompts_dir, seed, blocks=5):
    prompts_dir = pathlib.Path(prompts_dir)
    rng = random.Random(seed)
    schedule = []
    index = 0
    for block in range(1, blocks + 1):
        arms = list(ARMS)
        rng.shuffle(arms)
        for position, arm in enumerate(arms, 1):
            index += 1
            data = (prompts_dir / (arm + ".txt")).read_bytes()
            schedule.append({
                "attempt": index,
                "block": block,
                "position": position,
                "arm": arm,
                "prompt_sha256": sha256_bytes(data),
                "prompt_utf8_bytes": len(data),
            })
    return schedule


def build_preregistration(prompts_dir, seed, blocks=5, budget=DEFAULT_BUDGET):
    schedule = make_schedule(prompts_dir, seed, blocks)
    settings = {
        "endpoint": DEFAULT_ENDPOINT,
        "model": DEFAULT_MODEL,
        "provider_routing": {"order": [DEFAULT_PIN], "allow_fallbacks": False},
        "pinned_endpoint_slug": DEFAULT_PIN,
        "expected_provider": DEFAULT_PROVIDER,
        "expected_service_tier": DEFAULT_SERVICE_TIER,
        "system_message": SYSTEM_MESSAGE,
        "max_tokens": DEFAULT_MAX_TOKENS,
        "temperature": DEFAULT_TEMPERATURE,
        "reasoning_effort": DEFAULT_REASONING_EFFORT,
        "stream": False,
        "tools": [],
        "blocks": blocks,
        "order_seed": seed,
        "budget_usd": budget,
        "prompt_price_per_token": DEFAULT_PROMPT_PRICE,
        "completion_price_per_token": DEFAULT_COMPLETION_PRICE,
        "completion_safety_factor": DEFAULT_COMPLETION_SAFETY,
        "fee_tax_safety_factor": DEFAULT_FEE_SAFETY,
        "framing_token_allowance": DEFAULT_FRAMING_TOKENS,
    }
    bounds = [request_bound(row["prompt_utf8_bytes"], settings) for row in schedule]
    identity_source = json.dumps({"settings": settings, "schedule": schedule}, sort_keys=True).encode()
    return {
        "schema": "arcloom-experiment-002-cohort-v1",
        "created_at": utc_now(),
        "run_id": sha256_bytes(identity_source)[:16],
        "settings": settings,
        "schedule": schedule,
        "conservative_total_bound_usd": round(sum(bounds), 8),
        "per_attempt_conservative_bound_usd": {
            str(row["attempt"]): round(bound, 8) for row, bound in zip(schedule, bounds)
        },
    }


def write_json_atomic(path, obj):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def fetch(urlopen, req, timeout):
    with urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def preregister(args):
    prereg = build_preregistration(args.prompts, args.seed, args.blocks, args.budget)
    out = args.out
    if out.exists():
        raise SystemExit(f"refusing to overwrite {out}")
    write_json_atomic(out, prereg)
    print(f"run_id {prereg['run_id']} seed {args.seed} blocks {args.blocks}")
    print(f"conservative_total_bound_usd {prereg['conservative_total_bound_usd']}")
    for row in prereg["schedule"]:
        print(f"{row['attempt']:2d} block {row['block']} pos {row['position']} {row['arm']}")
    print(f"wrote {out}")


def execute_run(prereg, prompts_dir, private_dir, sanitized_out, key, timeout=180.0, opener=None):
    if not key:
        raise ValueError("OPENROUTER_API_KEY is not set")
    opener = opener or urllib.request.urlopen
    prompts_dir = pathlib.Path(prompts_dir)
    private_dir = pathlib.Path(private_dir)
    sanitized_out = pathlib.Path(sanitized_out)
    if private_dir.exists() and any(private_dir.iterdir()):
        raise FileExistsError(f"private directory is not empty: {private_dir}")
    if sanitized_out.exists():
        raise FileExistsError(f"refusing to overwrite {sanitized_out}")
    private_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

    settings = prereg["settings"]
    schedule = prereg["schedule"]
    prompts = {}
    for arm in ARMS:
        data = (prompts_dir / (arm + ".txt")).read_bytes()
        expected = [row["prompt_sha256"] for row in schedule if row["arm"] == arm][0]
        if sha256_bytes(data) != expected:
            raise ValueError(f"prompt hash mismatch for {arm}")
        prompts[arm] = data.decode("utf-8")

    records = []
    for row in schedule:
        records.append({
            "attempt": row["attempt"], "block": row["block"], "position": row["position"],
            "arm": row["arm"], "attempted": False, "status": "unattempted",
            "reason": None, "prompt_sha256": row["prompt_sha256"],
            "prompt_utf8_bytes": row["prompt_utf8_bytes"],
        })

    state = {
        "schema": "arcloom-experiment-002-cohort-run-v1",
        "run_id": prereg.get("run_id"),
        "started_at": utc_now(),
        "completed_at": None,
        "settings": settings,
        "schedule_seed": settings["order_seed"],
        "conservative_total_bound_usd": prereg["conservative_total_bound_usd"],
        "conservative_spent_bound_usd": 0.0,
        "reported_spent_usd": 0.0,
        "attempted_count": 0,
        "completed_count": 0,
        "aborted": False,
        "abort_reason": None,
        "records": records,
    }
    write_json_atomic(private_dir / "run-state.json", {"phase": "started", "run_id": state["run_id"], "started_at": state["started_at"]})
    write_json_atomic(sanitized_out, state)

    spent_bound = 0.0
    spent_reported = 0.0
    budget = settings["budget_usd"]

    def abort_remaining(reason):
        state["aborted"] = True
        state["abort_reason"] = reason
        for later in records:
            if not later["attempted"] and later["reason"] is None:
                later["reason"] = "aborted: " + reason
        write_json_atomic(sanitized_out, state)

    for row, record in zip(schedule, records):
        if state["aborted"]:
            break
        bound = request_bound(row["prompt_utf8_bytes"], settings)
        if spent_bound + bound > budget:
            abort_remaining("conservative budget check would exceed USD budget")
            break
        prompt = prompts[row["arm"]]
        body = {
            "model": settings["model"],
            "messages": [
                {"role": "system", "content": settings["system_message"]},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": settings["max_tokens"],
            "temperature": settings["temperature"],
            "reasoning": {"effort": settings["reasoning_effort"]},
            "stream": False,
            "provider": settings["provider_routing"],
        }
        payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
        req = urllib.request.Request(
            settings["endpoint"], data=payload, method="POST",
            headers={"Authorization": "Bearer " + key,
                     "Content-Type": "application/json",
                     "Accept": "application/json"},
        )
        checkpoint_path = private_dir / f"attempt-{row['attempt']:03d}.json"
        if checkpoint_path.exists():
            raise FileExistsError(checkpoint_path)
        write_json_atomic(checkpoint_path, {
            "attempt": row["attempt"], "arm": row["arm"], "phase": "submitting",
            "started_at": utc_now(),
        })
        started = utc_now()
        t0 = time.monotonic()
        status = None
        raw = None
        error = None
        try:
            status, raw = fetch(opener, req, timeout)
        except urllib.error.HTTPError as exc:
            status = exc.code
            try:
                raw = exc.read()
            except Exception:
                raw = None
            error = "HTTPError"
        except Exception as exc:
            error = type(exc).__name__ + ": " + str(exc)
        latency = round(time.monotonic() - t0, 3)
        envelope = None
        if raw:
            (private_dir / f"attempt-{row['attempt']:03d}.response.bin").write_bytes(raw)
            try:
                envelope = json.loads(raw.decode("utf-8"))
            except Exception:
                envelope = None
            if not isinstance(envelope, dict):
                envelope = None
        if envelope and isinstance(envelope.get("error"), dict):
            error = "provider_error: " + str(envelope["error"].get("message", "unknown"))
        if error is None and envelope is None:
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
        provider = envelope.get("provider") if isinstance(envelope, dict) else None
        model = envelope.get("model") if isinstance(envelope, dict) else None
        service_tier = envelope.get("service_tier") if isinstance(envelope, dict) else None

        routing_ok = (error is None and status == 200 and model == settings["model"]
                      and provider == settings["expected_provider"]
                      and service_tier == settings["expected_service_tier"])
        if error is None and not routing_ok:
            error = "routing/model verification failed"
        reported_cost = None
        if isinstance(usage, dict) and isinstance(usage.get("cost"), (int, float)):
            reported_cost = float(usage["cost"])
            spent_reported += reported_cost
        spent_bound += bound
        attempted = status is not None or error is not None
        state["attempted_count"] += int(attempted)
        state["completed_count"] += int(attempted and routing_ok)
        state["conservative_spent_bound_usd"] = round(spent_bound, 8)
        state["reported_spent_usd"] = round(spent_reported, 8)
        record.update({
            "attempted": attempted,
            "status": "completed" if routing_ok else "failed",
            "reason": error,
            "started_at": started,
            "latency_seconds": latency,
            "http_status": status,
            "request": {
                "endpoint": settings["endpoint"],
                "model": settings["model"],
                "provider_routing": settings["provider_routing"],
                "system_message": settings["system_message"],
                "prompt_sha256": row["prompt_sha256"],
                "prompt_utf8_bytes": row["prompt_utf8_bytes"],
                "max_tokens": settings["max_tokens"],
                "temperature": settings["temperature"],
                "reasoning_effort": settings["reasoning_effort"],
                "stream": settings["stream"],
                "tools": settings["tools"],
                "conservative_cost_bound_usd": round(bound, 8),
            },
            "response": {
                "provider": provider,
                "model": model,
                "service_tier": service_tier,
                "content": content,
                "refusal": message.get("refusal"),
                "finish_reason": choice.get("finish_reason"),
                "native_finish_reason": choice.get("native_finish_reason"),
                "usage": usage,
                "reasoning_present": bool(message.get("reasoning")),
                "reported_cost_usd": reported_cost,
            } if attempted else None,
        })
        if content is not None:
            (private_dir / f"attempt-{row['attempt']:03d}-{row['arm']}.answer.txt").write_text(content, encoding="utf-8")
        write_json_atomic(checkpoint_path, {
            "attempt": row["attempt"], "arm": row["arm"],
            "phase": "completed" if routing_ok else "failed",
            "status": status, "error": error, "latency_seconds": latency,
        })
        write_json_atomic(sanitized_out, state)
        print(f"[{row['attempt']:02d}/{len(schedule)}] block {row['block']} {row['arm']}: "
              f"status={status} provider={provider} tier={service_tier} "
              f"finish={choice.get('finish_reason')} latency={latency}s error={error}", flush=True)
        if not routing_ok:
            abort_remaining(error or "routing/model verification failed")
            break

    state["completed_at"] = utc_now()
    write_json_atomic(private_dir / "run-state.json", {
        "phase": "finished", "run_id": state["run_id"], "started_at": state["started_at"],
        "completed_at": state["completed_at"], "attempted_count": state["attempted_count"],
        "aborted": state["aborted"], "abort_reason": state["abort_reason"],
    })
    write_json_atomic(sanitized_out, state)
    return state


def run(args):
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY is not set")
    prereg = json.loads(args.prereg.read_text(encoding="utf-8"))
    if args.prompts.resolve() != pathlib.Path(args.prompts).resolve():
        pass
    state = execute_run(prereg, args.prompts, args.private_dir, args.sanitized, key, args.timeout)
    print(f"attempted {state['attempted_count']}/{len(state['records'])} "
          f"reported_spent_usd {state['reported_spent_usd']} "
          f"bound {state['conservative_spent_bound_usd']} aborted={state['aborted']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    pre = sub.add_parser("preregister")
    pre.add_argument("--prompts", type=pathlib.Path, required=True)
    pre.add_argument("--seed", type=int, required=True)
    pre.add_argument("--blocks", type=int, default=5)
    pre.add_argument("--budget", type=float, default=DEFAULT_BUDGET)
    pre.add_argument("--out", type=pathlib.Path, required=True)
    pre.set_defaults(func=preregister)
    run_p = sub.add_parser("run")
    run_p.add_argument("--prereg", type=pathlib.Path, required=True)
    run_p.add_argument("--prompts", type=pathlib.Path, required=True)
    run_p.add_argument("--private-dir", type=pathlib.Path, required=True)
    run_p.add_argument("--sanitized", type=pathlib.Path, required=True)
    run_p.add_argument("--timeout", type=float, default=180.0)
    run_p.set_defaults(func=run)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
