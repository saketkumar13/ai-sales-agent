import json
import os
import time
from typing import Callable
from google import genai
from google.genai import types
from agent.prompts import TOOL_DEFINITIONS


def estimate_gemini_cost(input_tokens: int, output_tokens: int) -> float:
    return round((input_tokens * 0.15 + output_tokens * 0.60) / 1_000_000.0, 6)


def _to_gemini_tools() -> list[types.Tool]:
    declarations = []
    for t in TOOL_DEFINITIONS:
        declarations.append(
            types.FunctionDeclaration(
                name=t["name"],
                description=t["description"],
                parameters=t["parameters"],
            )
        )
    return [types.Tool(function_declarations=declarations)]


def run_gemini_turn(
    system_prompt: str,
    messages: list[dict],
    tool_executor: Callable[[str, dict], dict],
    max_tool_rounds: int = 4,
) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    client = genai.Client(api_key=api_key)

    contents = []
    for m in messages:
        role = "model" if m["role"] == "assistant" else "user"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=m["content"])]))

    tools = _to_gemini_tools()
    tool_calls_log = []
    total_input_tokens = 0
    total_output_tokens = 0
    start_time = time.perf_counter()

    final_text = ""
    for _ in range(max_tool_rounds + 1):
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                tools=tools,
                temperature=0.2,
            ),
        )

        if response.usage_metadata:
            total_input_tokens += int(response.usage_metadata.prompt_token_count or 0)
            total_output_tokens += int(response.usage_metadata.candidates_token_count or 0)

        candidate = response.candidates[0] if response.candidates else None
        if not candidate or not candidate.content or not candidate.content.parts:
            break

        contents.append(candidate.content)

        function_calls = [p.function_call for p in candidate.content.parts if p.function_call]
        text_parts = [p.text for p in candidate.content.parts if getattr(p, "text", None)]
        if text_parts:
            final_text = "\n".join(text_parts).strip()

        if not function_calls:
            break

        response_parts = []
        for fc in function_calls:
            args = dict(fc.args) if fc.args else {}
            result = tool_executor(fc.name, args)
            tool_calls_log.append(
                {
                    "tool": fc.name,
                    "args": args,
                    "result": result,
                }
            )
            response_parts.append(
                types.Part.from_function_response(
                    name=fc.name,
                    response={"result": result},
                )
            )

        contents.append(types.Content(role="user", parts=response_parts))

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
    return {
        "reply": final_text or "I have updated your request. How else can I assist with Zoho CRM?",
        "tool_calls": tool_calls_log,
        "model_used": model_name,
        "latency_ms": latency_ms,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "estimated_cost_usd": estimate_gemini_cost(total_input_tokens, total_output_tokens),
    }


def extract_structured_gemini(prompt: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    client = genai.Client(api_key=api_key)
    start_time = time.perf_counter()

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.0,
        ),
    )

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
    in_tok = int(response.usage_metadata.prompt_token_count or 0) if response.usage_metadata else 0
    out_tok = int(response.usage_metadata.candidates_token_count or 0) if response.usage_metadata else 0

    raw_text = (response.text or "{}").strip()
    try:
        parsed = json.loads(raw_text)
    except Exception:
        parsed = {}

    return {
        "data": parsed,
        "latency_ms": latency_ms,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "estimated_cost_usd": estimate_gemini_cost(in_tok, out_tok),
    }
