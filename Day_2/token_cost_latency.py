"""
Day 2 · Unit 1.2 Try it: tokens, cost and latency with Gemini.

Part 1: count tokens for English, Hindi, Hinglish, code and numbers (count_tokens is free).
Part 2: estimate the cost of sending each text 10,000 times (input and output separately).
Part 3: measure time to first token (TTFT) vs total time for a short and a long answer.

Setup (same as Day 1):
    pip install google-genai python-dotenv
    .env must contain GEMINI_API_KEY=...   (the SDK also accepts GOOGLE_API_KEY)
    Optional in .env: GEMINI_MODEL=gemini-3.5-flash   (use the same ID as five_runs.py)
"""

import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()                      # puts GEMINI_API_KEY from .env into the environment
client = genai.Client()            # reads GEMINI_API_KEY / GOOGLE_API_KEY automatically
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

# Paid-tier prices in USD per 1M tokens for gemini-3.5-flash, checked 28 Nov 2026.
# VERIFY these on https://ai.google.dev/gemini-api/docs/pricing for YOUR model ID:
# prices differ per model and some Flash models have temporary intro pricing.
PRICE_IN_PER_M = 1.50
PRICE_OUT_PER_M = 9.00             # output price includes thinking tokens

N_REQUESTS = 10_000
ASSUMED_OUTPUT_TOKENS = 150        # assumption: each request gets a ~150-token reply

# ---------------------------------------------------------------------------
# The five texts. English, Hindi and Hinglish say the same thing, so their
# token counts are a fair "same meaning, different language" comparison.
# ---------------------------------------------------------------------------
TEXTS = {
    "English": (
        "Our school's Atal Tinkering Lab gives students in classes six to eight a place "
        "to build simple robots, test sensors and learn to code. Each week, small teams "
        "pick a real problem from the school, such as wasted water or dark corridors, and "
        "design a working model to solve it. At the end of the term, they present their "
        "projects to parents and teachers."
    ),
    "Hindi": (
        "हमारे स्कूल की अटल टिंकरिंग लैब कक्षा छह से आठ तक के छात्रों को सरल रोबोट बनाने, "
        "सेंसर जाँचने और कोडिंग सीखने की जगह देती है। हर हफ़्ते छोटी टीमें स्कूल की कोई असली "
        "समस्या चुनती हैं, जैसे पानी की बर्बादी या अंधेरे गलियारे, और उसे हल करने के लिए एक "
        "काम करने वाला मॉडल बनाती हैं। सत्र के अंत में वे अपने प्रोजेक्ट अभिभावकों और "
        "शिक्षकों के सामने प्रस्तुत करती हैं।"
    ),
    "Hinglish": (
        "Hamare school ki Atal Tinkering Lab class 6 se 8 ke students ko simple robots "
        "banane, sensors test karne aur coding seekhne ki jagah deti hai. Har week chhoti "
        "teams school ki koi real problem choose karti hain, jaise paani ki wastage ya dark "
        "corridors, aur use solve karne ke liye ek working model design karti hain. Term ke "
        "end mein woh apne projects parents aur teachers ke saamne present karti hain."
    ),
    "Code": (
        "def average_marks(students: list[dict]) -> dict[str, float]:\n"
        "    \"\"\"Return each student's average across all subjects.\"\"\"\n"
        "    result = {}\n"
        "    for s in students:\n"
        "        marks = [m for m in s['marks'].values() if m is not None]\n"
        "        result[s['name']] = round(sum(marks) / len(marks), 2) if marks else 0.0\n"
        "    return result\n"
    ),
    "Numbers": (
        "Roll numbers and marks: 2026081, 87.5, 2026082, 91.25, 2026083, 76.0, "
        "2026084, 64.75, 2026085, 99.5, 2026086, 58.25, 2026087, 83.0, 2026088, 70.5. "
        "Fees: 4,52,310.75 INR; dates: 2026-11-28, 2027-01-22; phone: +91 98110 45672."
    ),
}


def usd(x: float) -> str:
    return f"${x:,.4f}" if x < 1 else f"${x:,.2f}"


# ---------------------------------------------------------------------------
# Part 1 + 2: count tokens, then estimate cost for 10,000 requests
# ---------------------------------------------------------------------------
def part_1_and_2() -> None:
    print(f"Model: {MODEL}\n")
    print("PART 1 + 2: token counts and cost for", f"{N_REQUESTS:,} requests")
    header = f"{'Text':<9} {'Chars':>6} {'Words':>6} {'Tokens':>7} {'Chars/tok':>9} {'vs Eng':>7} {'Input cost':>11} {'Output cost':>12}"
    print(header)
    print("-" * len(header))

    english_tokens = None
    for name, text in TEXTS.items():
        # count_tokens asks Gemini's OWN tokenizer (3a: counts are not portable between models)
        tokens = client.models.count_tokens(model=MODEL, contents=text).total_tokens
        if english_tokens is None:
            english_tokens = tokens

        # 3c formula: tokens × requests × price-per-token
        input_cost = tokens * N_REQUESTS * PRICE_IN_PER_M / 1_000_000
        output_cost = ASSUMED_OUTPUT_TOKENS * N_REQUESTS * PRICE_OUT_PER_M / 1_000_000

        print(f"{name:<9} {len(text):>6} {len(text.split()):>6} {tokens:>7} "
              f"{len(text) / tokens:>9.2f} {tokens / english_tokens:>6.2f}x "
              f"{usd(input_cost):>11} {usd(output_cost):>12}")

    print(f"\nOutput cost assumes {ASSUMED_OUTPUT_TOKENS} visible output tokens per request "
          "and NO thinking tokens; thinking would add to it at the output price.\n")


# ---------------------------------------------------------------------------
# Part 3: time to first token vs total time (streaming)
# ---------------------------------------------------------------------------
PROMPTS = {
    "short": "In one sentence, what is a token in a language model?",
    "long": "Explain what tokens are in a language model in about 600 words, "
            "with two examples. Plain prose, no headings.",
}


def make_config(level: str | None) -> types.GenerateContentConfig | None:
    # Keep thinking low so TTFT mostly shows network + prefill (3d).
    # The parameter name has changed between model versions; if it fails we run with defaults.
    if level is None:
        return None
    return types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level=level))


def timed_stream(prompt: str, config) -> dict:
    start = time.perf_counter()
    ttft = None
    usage = None
    chars = 0
    for chunk in client.models.generate_content_stream(model=MODEL, contents=prompt, config=config):
        text = getattr(chunk, "text", None)       # some chunks carry no visible text
        if text:
            if ttft is None:
                ttft = time.perf_counter() - start  # first VISIBLE token arrived
            chars += len(text)
        if chunk.usage_metadata:
            usage = chunk.usage_metadata            # final chunk has the full counts
    total = time.perf_counter() - start

    out_tok = (usage.candidates_token_count or 0) if usage else 0
    think_tok = (getattr(usage, "thoughts_token_count", 0) or 0) if usage else 0
    gen_time = total - (ttft or 0)
    return {
        "ttft": ttft or total,
        "total": total,
        "in_tok": (usage.prompt_token_count or 0) if usage else 0,
        "out_tok": out_tok,
        "think_tok": think_tok,
        "speed": (out_tok + think_tok) / total if gen_time > 0 else float("nan"),
    }


def part_3(runs: int = 2) -> None:
    print("PART 3: time to first token vs total time (streaming)")
    config = make_config("low")
    try:
        timed_stream("Say OK.", config)             # warm-up call; also tests the config
    except Exception as e:
        print(f"(thinking_level not accepted by {MODEL}: {e.__class__.__name__}; using model defaults)")
        config = None
        timed_stream("Say OK.", config)

    header = f"{'Answer':<6} {'Run':>3} {'In tok':>7} {'Out tok':>8} {'Think tok':>10} {'TTFT s':>7} {'Total s':>8} {'Tok/s':>7}"
    print(header)
    print("-" * len(header))
    for label, prompt in PROMPTS.items():
        for r in range(1, runs + 1):
            m = timed_stream(prompt, config)
            print(f"{label:<6} {r:>3} {m['in_tok']:>7} {m['out_tok']:>8} {m['think_tok']:>10} "
                  f"{m['ttft']:>7.2f} {m['total']:>8.2f} {m['speed']:>7.1f}")
    print("\nTok/s = (output + thinking tokens) ÷ total. Thinking tokens arrive BEFORE the first visible token.")


if __name__ == "__main__":
    # part_1_and_2()
    part_3()