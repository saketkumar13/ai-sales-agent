import json
import os
import re
import time
from typing import Callable
from groq import Groq
from agent.prompts import TOOL_DEFINITIONS


def estimate_groq_cost(input_tokens: int, output_tokens: int) -> float:
    return round((input_tokens * 0.59 + output_tokens * 0.79) / 1_000_000.0, 6)


def _to_groq_tools() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters"],
            },
        }
        for t in TOOL_DEFINITIONS
    ]


def run_groq_turn(
    system_prompt: str,
    messages: list[dict],
    tool_executor: Callable[[str, dict], dict],
    max_tool_rounds: int = 4,
) -> dict:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key == "your_groq_api_key_here":
        raise RuntimeError("GROQ_API_KEY is not configured.")

    model_name = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    client = Groq(api_key=api_key)

    chat_messages = [{"role": "system", "content": system_prompt}] + [
        {"role": m["role"], "content": m["content"]} for m in messages
    ]

    tools = _to_groq_tools()
    tool_calls_log = []
    total_input_tokens = 0
    total_output_tokens = 0
    start_time = time.perf_counter()

    final_text = ""
    for _ in range(max_tool_rounds + 1):
        response = client.chat.completions.create(
            model=model_name,
            messages=chat_messages,
            tools=tools,
            tool_choice="auto",
            temperature=0.2,
        )

        if response.usage:
            total_input_tokens += int(response.usage.prompt_tokens or 0)
            total_output_tokens += int(response.usage.completion_tokens or 0)

        msg = response.choices[0].message
        if msg.content:
            final_text = msg.content.strip()

        if not msg.tool_calls:
            break

        assistant_msg = {
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ],
        }
        chat_messages.append(assistant_msg)

        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except Exception:
                args = {}
            result = tool_executor(tc.function.name, args)
            tool_calls_log.append(
                {
                    "tool": tc.function.name,
                    "args": args,
                    "result": result,
                }
            )
            chat_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result),
                }
            )

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
    return {
        "reply": final_text or "I have processed your Zoho CRM request. How would you like to proceed?",
        "tool_calls": tool_calls_log,
        "model_used": model_name,
        "latency_ms": latency_ms,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "estimated_cost_usd": estimate_groq_cost(total_input_tokens, total_output_tokens),
    }


def extract_structured_groq(prompt: str) -> dict:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key == "your_groq_api_key_here":
        raise RuntimeError("GROQ_API_KEY is not configured.")

    model_name = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    client = Groq(api_key=api_key)
    start_time = time.perf_counter()

    response = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.0,
    )

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
    in_tok = int(response.usage.prompt_tokens or 0) if response.usage else 0
    out_tok = int(response.usage.completion_tokens or 0) if response.usage else 0

    raw_text = (response.choices[0].message.content or "{}").strip()
    try:
        parsed = json.loads(raw_text)
    except Exception:
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        parsed = json.loads(match.group(0)) if match else {}

    return {
        "data": parsed,
        "latency_ms": latency_ms,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "estimated_cost_usd": estimate_groq_cost(in_tok, out_tok),
    }
