# five_runs.py: send each prompt 5 times and record how the answers vary
import json, time
from google import genai
from dotenv import load_dotenv
import os

load_dotenv()

key = os.getenv("GEMINI_API_KEY")
client = genai.Client()
MODEL = "gemini-3.7-flash"        # replace with a name from list_models.py (without "models/")

PROMPTS = {
    "factual":    "What is the capital of Australia? Answer in one sentence.",
    "creative":   "Suggest one name for a school robotics club and explain it in one sentence.",
    "unknowable": "Give the exact title and authors of a 2019 research paper on "
                  "using large language models in Indian school classrooms.",
}
RUNS = 5
results = []

for label, prompt in PROMPTS.items():
    for run in range(1, RUNS + 1):
        start = time.perf_counter()
        # Each call is a fresh request with no memory of earlier runs,
        # so any difference between runs comes from sampling alone.
        resp = client.models.generate_content(model=MODEL, contents=prompt)
        seconds = time.perf_counter() - start

        usage = resp.usage_metadata
        text = (resp.text or "").strip()     # text can be None if a response is blocked
        results.append({
            "prompt": label,
            "run": run,
            "seconds": round(seconds, 2),
            "output_tokens": usage.candidates_token_count or 0,
            # Many recent models "think" before answering. These tokens are hidden but billed.
            "thinking_tokens": getattr(usage, "thoughts_token_count", None) or 0,
            "text": text,
        })
        print(f"[{label} #{run}] {seconds:.1f}s | out={usage.candidates_token_count} tokens")
        print("    " + text.replace("\n", " ")[:150])
        time.sleep(4)                         # stay under free-tier rate limits

# Summary: how many of the 5 answers are word-for-word different?
print("\n--- distinct answers per prompt ---")
for label in PROMPTS:
    texts = [r["text"] for r in results if r["prompt"] == label]
    print(f"{label:>10}: {len(set(texts))} distinct out of {RUNS}")

# Save everything so you can reread it later and attach it to your progress log
with open("day1_five_runs.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)