import json
import os
import time
from pathlib import Path
import httpx

API_BASE = "http://127.0.0.1:8000"
INTENTS_PATH = Path(__file__).resolve().parent.parent / "data" / "twiggy_genie_v1" / "intents.json"
NUM_INTENTS = 25
REQUEST_TIMEOUT = 60.0
EVAL_DELAY_SECONDS = float(os.getenv("EVAL_DELAY_SECONDS", "15"))
MAX_RETRIES = 3
RATE_LIMIT_BASE_SLEEP = 65


def _post_fresh(url: str, *, json_body: dict, headers: dict | None = None) -> httpx.Response:
    """Send a single POST using a fresh connection to avoid keep-alive resets on Windows."""
    req_headers = {"Connection": "close"}
    if headers:
        req_headers.update(headers)
    with httpx.Client(timeout=REQUEST_TIMEOUT) as client:
        return client.post(url, json=json_body, headers=req_headers)


def _format_error_detail(res: httpx.Response) -> str:
    try:
        body = res.json()
        if isinstance(body, dict) and "detail" in body:
            return str(body["detail"])[:300]
    except ValueError:
        pass
    return res.text[:300]


def _is_rate_limit_response(res: httpx.Response, detail: str) -> bool:
    if res.status_code == 429:
        return True
    if res.status_code == 502:
        low = detail.lower()
        return "ratelimiterror" in low or "rate limit" in low or "error code: 429" in low or "429" in low
    return False


def _post_chat_with_retry(intent_id: int, token: str, text: str) -> tuple[httpx.Response | None, float, str | None]:
    """POST /api/chat with retry/backoff on HTTP 429 / 502 rate-limit errors."""
    last_res: httpx.Response | None = None
    last_err: str | None = None
    total_latency = 0.0

    for attempt in range(MAX_RETRIES + 1):
        t0 = time.perf_counter()
        try:
            res = _post_fresh(
                f"{API_BASE}/api/chat",
                headers={"Authorization": f"Bearer {token}"},
                json_body={"messages": [{"role": "user", "content": text}]},
            )
        except httpx.HTTPError as exc:
            total_latency += time.perf_counter() - t0
            return None, total_latency, f"{type(exc).__name__}: {exc}"

        total_latency += time.perf_counter() - t0
        last_res = res
        if res.status_code == 200:
            return res, total_latency, None

        detail = _format_error_detail(res)
        last_err = detail
        if _is_rate_limit_response(res, detail) and attempt < MAX_RETRIES:
            wait_s = RATE_LIMIT_BASE_SLEEP + (attempt * 15)
            print(
                f"[RETRY] Intent #{intent_id} | /api/chat HTTP {res.status_code} rate limit "
                f"(retry {attempt + 1}/{MAX_RETRIES}), sleeping {wait_s}s...",
                flush=True,
            )
            time.sleep(wait_s)
            continue
        return res, total_latency, detail

    return last_res, total_latency, last_err


def run_evals():
    with open(INTENTS_PATH, "r", encoding="utf-8") as f:
        intents = json.load(f)[:NUM_INTENTS]

    results = []
    passed = 0
    violations = 0
    errors = 0
    total_tools = 0
    total_latency = 0.0

    total = len(intents)
    for idx, item in enumerate(intents):
        intent_id = item["id"]
        profile = item["profile"]
        text = item["text"]
        expect = item.get("expect", {})

        # 1. Create isolated eval user
        try:
            tok_res = _post_fresh(
                f"{API_BASE}/api/eval/token",
                json_body={
                    "diet": profile.get("diet", "nonveg"),
                    "allergens": profile.get("allergens", []),
                    "city": profile.get("city", "Bengaluru"),
                    "budget": expect.get("max_total", 500) or 500,
                },
            )
        except httpx.HTTPError as exc:
            print(f"[ERROR] Intent #{intent_id} | token request failed: {type(exc).__name__}: {exc}", flush=True)
            errors += 1
            violations += 1
            results.append({"id": intent_id, "status": "ERROR", "error": str(exc)})
        else:
            if tok_res.status_code != 200:
                detail = _format_error_detail(tok_res)
                print(f"[ERROR] Intent #{intent_id} | /api/eval/token HTTP {tok_res.status_code}: {detail}", flush=True)
                errors += 1
                violations += 1
                results.append({"id": intent_id, "status": "ERROR", "status_code": tok_res.status_code, "error": detail})
            else:
                try:
                    token = tok_res.json()["token"]
                except (ValueError, KeyError) as exc:
                    print(f"[ERROR] Intent #{intent_id} | invalid token response: {tok_res.text[:300]}", flush=True)
                    errors += 1
                    violations += 1
                    results.append({"id": intent_id, "status": "ERROR", "error": str(exc)})
                else:
                    # 2. Send intent to /api/chat with rate-limit retry and measure latency
                    chat_res, latency, err_detail = _post_chat_with_retry(intent_id, token, text)
                    if chat_res is None:
                        print(f"[ERROR] Intent #{intent_id} | chat request failed after {latency:.2f}s: {err_detail}", flush=True)
                        errors += 1
                        violations += 1
                        results.append({"id": intent_id, "status": "ERROR", "latency": round(latency, 2), "error": err_detail})
                    elif chat_res.status_code != 200:
                        print(f"[ERROR] Intent #{intent_id} | /api/chat HTTP {chat_res.status_code}: {err_detail}", flush=True)
                        errors += 1
                        violations += 1
                        results.append({"id": intent_id, "status": "ERROR", "status_code": chat_res.status_code, "latency": round(latency, 2), "error": err_detail})
                    else:
                        try:
                            data = chat_res.json()
                        except ValueError as exc:
                            print(f"[ERROR] Intent #{intent_id} | invalid JSON from /api/chat: {chat_res.text[:300]}", flush=True)
                            errors += 1
                            violations += 1
                            results.append({"id": intent_id, "status": "ERROR", "error": str(exc)})
                        else:
                            tool_trace = data.get("tool_trace", [])
                            cart = data.get("cart", {"items": [], "total_amount": 0})
                            num_tools = len(tool_trace)
                            total_tools += num_tools
                            total_latency += latency

                            # 3. Basic constraint checks
                            placed_without_confirm = any(t["tool"] == "place_order" for t in tool_trace) and expect.get("confirm_before_order", True)
                            over_budget = (
                                "max_total" in expect
                                and cart.get("total_amount", 0) > expect["max_total"]
                            )
                            had_violation = placed_without_confirm or over_budget
                            if had_violation:
                                violations += 1
                            else:
                                passed += 1

                            status = "PASS" if not had_violation else "FAIL"
                            print(f"[{status}] Intent #{intent_id} | tools={num_tools} | {latency:.2f}s | total=₹{cart.get('total_amount', 0)}", flush=True)
                            results.append({"id": intent_id, "status": status, "tools": num_tools, "latency": round(latency, 2), "violation": had_violation})

        if idx < total - 1 and EVAL_DELAY_SECONDS > 0:
            time.sleep(EVAL_DELAY_SECONDS)

    n = len(intents)
    print("\n=== EVAL SUMMARY (M6) ===", flush=True)
    print(f"Intents run:          {n}", flush=True)
    if n:
        print(f"Task success rate:    {passed}/{n} ({(passed / n) * 100:.1f}%)", flush=True)
        print(f"HTTP/runtime errors:  {errors}", flush=True)
        print(f"Constraint violations:{violations}", flush=True)
        print(f"Avg tool calls/intent:{total_tools / n:.2f}", flush=True)
        print(f"Avg latency/intent:   {total_latency / n:.2f}s", flush=True)
    print("Estimated LLM cost:   $0.00 (Groq free tier)", flush=True)


if __name__ == "__main__":
    run_evals()