"""
Day 4 · Unit 1.4 Try it: controlling output.

Part 1  TEMPERATURE: one fact-extraction task and one creative task, each run 3 times
        at LOW (0.0) and HIGH (1.5) temperature on a model that still RESPECTS
        temperature (gemini-3.1-flash-lite, thinking kept at minimal so only T changes).
Part 2  THINKING: three hard problems (timetable planning, counting maths, tricky
        Python) on the SAME model at a FAST setting (minimal thinking) and a REASONING
        setting (high thinking). Compares accuracy, time and cost (input, output, thinking).
Part 3  PROOF THAT NEWER MODELS IGNORE TEMPERATURE: the creative task twice on
        gemini-3.6-flash with temperature=0.0. If the two drafts differ, T was ignored.

Why two models? On gemini-3.6-flash and newer, temperature/top_p/top_k are silently
ignored (checked 30 Nov 2026), so a temperature test there would show nothing.

Setup (same .env as Days 1-3):
    pip install google-genai python-dotenv
    .env must contain GEMINI_API_KEY=...
Run from the Day_4 folder:   python temperature_and_thinking.py
Dry run (no API calls, fake answers, just to see the output shape):
    set DRY_RUN=1 && python temperature_and_thinking.py        (Windows cmd)

Free tier: ~20 requests per model per day (resets midnight Pacific = 1:30 pm IST).
This script sends 12 to flash-lite and 8 to 3.6-flash. Every result is saved to
results_day4.json, so a rerun only sends what is still missing.
"""

import json
import os
import random
import re
import sys
import time
from itertools import combinations
from pathlib import Path

from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8")      # Windows console: allow ₹, ×, – etc.
load_dotenv()
DRY_RUN = os.getenv("DRY_RUN") == "1"

TEMP_MODEL = os.getenv("TEMP_MODEL", "gemini-3.1-flash-lite")   # respects temperature
THINK_MODEL = os.getenv("THINK_MODEL", "gemini-3.6-flash")      # has the thinking dial
# If 3.6 Flash keeps returning 503 (overloaded), try:  set THINK_MODEL=gemini-3.1-flash-lite
# (supports minimal AND high, so the comparison stays fair; uses that model's quota).

# Paid-tier USD per 1M tokens (output price includes thinking). You pay $0 on the free
# tier; these show what the same calls would cost in production. VERIFY before use:
# https://ai.google.dev/gemini-api/docs/pricing
PRICES = {
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.6-flash": (0.75, 3.75),
    "gemini-3.8-flash": (0.75, 3.75),   # reported intro price; minimal thinking NOT supported (falls back to low)   # reported intro price to 31 Dec 2026; $1.50/$7.50 from 1 Jan 2027
}

HERE = Path(__file__).parent
CACHE = HERE / ("results_day4_dryrun.json" if DRY_RUN else "results_day4.json")
PAUSE_S = 0 if DRY_RUN else 13            # gap between live calls (stays under ~5 RPM)

LOW_T, HIGH_T = 0.0, 1.5
RUNS_P1 = 3                                # repeats per task per temperature
MAX_TRIES = 6                              # per request, for 429/5xx errors

# ---------------------------------------------------------------------------
# Tasks and ground truth (we wrote them, so we know the right answers)
# ---------------------------------------------------------------------------
REPORT = ("Term 1 report, Riya Sharma, Class 8B. Maths 78. Science 76, changed to 87 "
          "after re-evaluation. English 91. Hindi 84 (grace marks of 2 already included). "
          "Class average in Maths was 81.")
EXTRACT_PROMPT = (REPORT + "\n\nGive Riya's FINAL marks in exactly this format and nothing "
                  "else:\nMaths=<n>, Science=<n>, English=<n>, Hindi=<n>")
EXTRACT_TRUTH = "maths=78,science=87,english=91,hindi=84"

CREATIVE_PROMPT = ("Write a 2-line invitation for students to ATL Fest 2026: robots, "
                   "coding games and science models, on Friday 18 December 2026 at 10 am "
                   "in the ATL Lab. Make it fun. Output only the 2 lines.")
FACTS = [r"18(th)?\s*dec|dec\w*\s*18", r"10\s*(am|a\.m)", r"atl\s*lab"]   # date, time, venue must survive

PROBLEMS = {
    "P1 timetable": (
        "Five activities (Robotics, Coding, Art, Music, Sports) must fill five one-hour "
        "slots at 9, 10, 11, 12 and 13 o'clock, one each. Rules: Robotics is before Coding. "
        "Robotics and Coding share a lab, so they cannot be in back-to-back slots. Music is "
        "immediately after Art. Sports is not at 9 (the PT teacher arrives at 10) and not at "
        "12 or 13 (too hot). Art is not at 9. The music teacher leaves at 1 pm, so Music is "
        "not at 13. Find the only possible timetable.",
        "robotics,sports,art,music,coding",
        "the activities at 9, 10, 11, 12, 13 in order, comma-separated"),
    "P2 counting": (
        "In how many different ways can you make exactly ₹50 using any number of ₹1, ₹2, ₹5 "
        "and ₹10 coins? Order does not matter.",
        "341",
        "the number only"),
    "P3 python": (
        "What does this Python code print?\n\n"
        "x = [1, 2, 3]\ny = x\nx = x + [4]\ny += [5]\nz = [x, y]\nz[0].append(6)\n"
        "print(len(x), len(y), sum(y))",
        "5 4 11",
        "exactly what is printed"),
}
SETTINGS = {"fast": "minimal", "reasoning": "high"}


# ---------------------------------------------------------------------------
# One API call (or a fake one in DRY_RUN), returning a plain dict
# ---------------------------------------------------------------------------
def call(model: str, prompt: str, temperature=None, thinking="minimal", max_out=1024) -> dict:
    if DRY_RUN:
        return fake_call(model, prompt, temperature, thinking)
    from google import genai
    from google.genai import types
    client = genai.Client()
    cfg = dict(max_output_tokens=max_out,
               thinking_config=types.ThinkingConfig(thinking_level=thinking))
    if temperature is not None:
        cfg["temperature"] = temperature
    t0 = time.perf_counter()
    r = client.models.generate_content(model=model, contents=prompt,
                                       config=types.GenerateContentConfig(**cfg))
    secs = time.perf_counter() - t0
    u = r.usage_metadata
    cand = r.candidates[0] if r.candidates else None
    return {
        "text": (r.text or "").strip(),
        "in": u.prompt_token_count or 0,
        "out": u.candidates_token_count or 0,
        "think": u.thoughts_token_count or 0,       # None when the model did not think
        "secs": round(secs, 2),
        "finish": str(cand.finish_reason) if cand else "NONE",   # STOP or MAX_TOKENS
        "served_by": r.model_version,               # shows silent re-routing
        "thinking": thinking,
    }


def fake_call(model, prompt, temperature, thinking):
    """Made-up responses so you can see the output shape without spending quota."""
    rnd = random.Random()
    if "Riya" in prompt:
        text = ("Maths=78, Science=87, English=91, Hindi=84" if (temperature or 0) < 1
                or rnd.random() < 0.8 else "Maths=78, Science=76, English=91, Hindi=84")
    elif "invitation" in prompt:
        openers = ["Calling all inventors!", "Robots are waking up!", "Ready, set, code!"]
        text = (openers[0] if temperature == 0.0 and model == TEMP_MODEL else rnd.choice(openers)) + \
            " ATL Fest 2026 is here with robots, coding games and science models.\n" \
            "Join us Friday 18 December, 10 am, in the ATL Lab!"
    else:
        right = {"P1": "Robotics, Sports, Art, Music, Coding", "P2": "341", "P3": "5 4 11"}
        wrong = {"P1": "Robotics, Art, Music, Sports, Coding", "P2": "291", "P3": "4 4 11"}
        key = "P1" if "Five activities" in prompt else "P2" if "coins" in prompt else "P3"
        ok = thinking == "high" or (key == "P1" and rnd.random() < 0.5)
        text = "Working...\nANSWER: " + (right if ok else wrong)[key]
    think = {"minimal": 0, "low": 300, "high": rnd.randint(1500, 4000)}[thinking]
    out = len(text.split()) * 2
    return {"text": text, "in": len(prompt.split()) * 2, "out": out, "think": think,
            "secs": round(0.6 + (out + think) / 150, 2), "finish": "STOP",
            "served_by": model + "-fake", "thinking": thinking}


# ---------------------------------------------------------------------------
# Cache + polite calling: pause between calls, retry per-minute 429s, stop on daily quota
# ---------------------------------------------------------------------------
results = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def save():
    CACHE.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


def get(key: str, model: str, prompt: str, **kw) -> dict | None:
    if key in results:
        return results[key]                         # already done on an earlier run
    for attempt in range(1, MAX_TRIES + 1):
        try:
            res = call(model, prompt, **kw)
            break
        except Exception as e:                      # google.genai.errors.APIError
            code, msg = getattr(e, "code", None), str(e)
            if code == 429 and ("PerDay" in msg or "per_day" in msg.lower()):
                save()
                print(f"\nDaily free-tier quota used up for {model} at '{key}'. Saved "
                      f"{len(results)} results. Rerun after 1:30 pm IST; done ones are skipped.")
                return None
            if code == 400 and kw.get("thinking") == "minimal" and "thinking" in msg.lower():
                print(f"  ({model} rejects minimal thinking; using 'low' as the fast setting)")
                kw["thinking"] = "low"
                continue
            if code in (429, 500, 503, 504) and attempt < MAX_TRIES:
                # 429 = too many requests this minute (server says how long to wait);
                # 500/503/504 = Google's side is overloaded: back off 30, 60, 120, 240 s
                m = re.search(r"retry.*?(\d+)s", msg, re.I)
                wait = int(m.group(1)) + 2 if m else min(30 * 2 ** (attempt - 1), 240)
                print(f"  ({code} at '{key}', waiting {wait} s, attempt {attempt}/{MAX_TRIES})")
                time.sleep(wait)
                continue
            save()
            print(f"\nGave up on '{key}' after {attempt} tries ({code}): {msg[:160]}\n"
                  f"Saved {len(results)} results. Rerun later; finished ones are skipped.")
            return None
    else:
        return None
    m_in, m_out = PRICES.get(model, (0, 0))
    res["cost"] = (res["in"] * m_in + (res["out"] + res["think"]) * m_out) / 1e6
    results[key] = res
    save()
    print(f"  done: {key}  ({res['secs']} s, served by {res['served_by']})")
    time.sleep(PAUSE_S)
    return res


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------
def norm(s: str) -> str:
    return re.sub(r"\s+", "", s.lower())


def final_answer(text: str) -> str:
    m = re.findall(r"ANSWER:\s*(.+)", text)
    return m[-1].strip() if m else text.strip().splitlines()[-1] if text.strip() else ""


def words(s: str) -> set:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def similarity(texts: list[str]) -> float:
    """Average word overlap between every pair of drafts: 1.0 = identical wording."""
    pairs = list(combinations(texts, 2))
    if not pairs:
        return 1.0
    return sum(len(words(a) & words(b)) / len(words(a) | words(b)) for a, b in pairs) / len(pairs)


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
print(f"Part 1 on {TEMP_MODEL}, Parts 2-3 on {THINK_MODEL}"
      + ("   [DRY RUN: fake answers]" if DRY_RUN else ""))

print("\nPart 1: temperature")
p1 = {}
for task, prompt in [("extract", EXTRACT_PROMPT), ("creative", CREATIVE_PROMPT)]:
    for label, t in [("low", LOW_T), ("high", HIGH_T)]:
        for run in range(1, RUNS_P1 + 1):
            r = get(f"P1|{task}|T={t}|run{run}", TEMP_MODEL, prompt,
                    temperature=t, thinking="minimal", max_out=1024)
            if r is None:
                sys.exit(0)
            p1.setdefault((task, label, t), []).append(r)

print("\nPart 2: fast vs reasoning")
p2 = {}
for pname, (question, truth, fmt) in PROBLEMS.items():
    prompt = f"{question}\n\nEnd with one final line: ANSWER: <{fmt}>"
    for sname, level in SETTINGS.items():
        r = get(f"P2|{pname}|{sname}", THINK_MODEL, prompt, thinking=level, max_out=16384)
        if r is None:
            sys.exit(0)
        p2[(pname, sname)] = (r, norm(final_answer(r["text"])) == norm(truth))

print("\nPart 3: temperature=0 on a newer model")
p3 = [get(f"P3|creative|T=0|run{i}", THINK_MODEL, CREATIVE_PROMPT,
          temperature=0.0, thinking="minimal") for i in (1, 2)]
if None in p3:
    sys.exit(0)

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
print("\n" + "=" * 78 + "\nPART 1 · TEMPERATURE on " + TEMP_MODEL)
print(f"{'Task':9}{'T':>5}  {'distinct':>8}  {'correct/facts ok':>16}  {'similarity':>10}")
for (task, label, t), rs in p1.items():
    texts = [r["text"] for r in rs]
    if task == "extract":
        ok = sum(norm(x).rstrip(".") == EXTRACT_TRUTH for x in texts)
    else:
        ok = sum(all(re.search(f, x.lower()) for f in FACTS) for x in texts)
    print(f"{task:9}{t:>5}  {len(set(texts)):>8}  {f'{ok}/{len(texts)}':>16}  {similarity(texts):>10.2f}")
for (task, label, t), rs in p1.items():
    print(f"\n  {task} T={t}:")
    for i, r in enumerate(rs, 1):
        print(f"    run{i}: {r['text'][:110].replace(chr(10), ' / ')}")

print("\n" + "=" * 78 + "\nPART 2 · FAST vs REASONING on " + THINK_MODEL)
print(f"{'Problem':14}{'Setting':17}{'OK':>3}{'In':>6}{'Out':>6}{'Think':>7}{'Secs':>7}"
      f"{'Cost $':>10}  Answer")
for (pname, sname), (r, ok) in p2.items():
    lvl = f"{sname}({r['thinking']})"
    print(f"{pname:14}{lvl:17}{'✅' if ok else '❌':>3}{r['in']:>6}{r['out']:>6}{r['think']:>7}"
          f"{r['secs']:>7}{r['cost']:>10.5f}  {final_answer(r['text'])[:40]}"
          + ("  [MAX_TOKENS!]" if "MAX_TOKENS" in r["finish"] else ""))
print("\nTotals per setting (3 problems):")
for sname in SETTINGS:
    rows = [v for (p, s), v in p2.items() if s == sname]
    n_ok = sum(ok for _, ok in rows)
    cost = sum(r["cost"] for r, _ in rows)
    secs = sum(r["secs"] for r, _ in rows) / len(rows)
    think = sum(r["think"] for r, _ in rows)
    per_ok = f"${cost / n_ok:.5f}" if n_ok else "n/a"
    print(f"  {sname:10} correct {n_ok}/3 | avg {secs:5.1f} s | thinking {think:>6} tok | "
          f"cost ${cost:.5f} (x1,000 sets = ${cost * 1000:.2f}) | per correct {per_ok}")

print("\n" + "=" * 78 + f"\nPART 3 · temperature=0.0 on {THINK_MODEL}")
for i, r in enumerate(p3, 1):
    print(f"  run{i}: {r['text'][:110].replace(chr(10), ' / ')}")
same = p3[0]["text"] == p3[1]["text"]
print("  -> identical" if same else "  -> DIFFERENT although T=0: the temperature setting was ignored")
print(f"\nResults saved in {CACHE.name}. Served-by models: "
      f"{sorted({r['served_by'] for r in results.values()})}")
