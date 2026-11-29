"""
Day 3 · Unit 1.3 Try it: the same chart as an IMAGE vs as EXTRACTED TEXT.

Part 1: draw a small attendance chart (known data = ground truth), save it as
        PNG (two pixel sizes) and as a digital PDF, then extract the PDF's text.
Part 2: ask Gemini the same 3 questions twice, once with the image, once with the
        extracted text, and compare answers and tokens (input, image, output, thinking).
Part 3: image token counts at two pixel sizes x two media_resolution settings.

Setup (same .env as Day 1 and Day 2):
    pip install google-genai python-dotenv matplotlib pypdf
    .env must contain GEMINI_API_KEY=...   Optional: GEMINI_MODEL=gemini-3.5-flash
Run from the Day_3 folder:  uv run chart_image_vs_text.py   (or: python chart_image_vs_text.py)
Free tier is fine: about 12 small requests in total.
"""

import json
import os
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                       # draw to files, no window needed
import matplotlib.pyplot as plt
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pypdf import PdfReader

load_dotenv()
client = genai.Client()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")

# Paid-tier USD per 1M tokens for gemini-3.5-flash (checked 29 Nov 2026; one input
# rate for text, image and audio). VERIFY on https://ai.google.dev/gemini-api/docs/pricing
PRICE_IN_PER_M = 1.50
PRICE_OUT_PER_M = 9.00                      # includes thinking tokens

OUT = Path(__file__).parent / "chart_files"
OUT.mkdir(exist_ok=True)

# Free tier = about 20 generate_content requests per model per DAY (resets at midnight
# Pacific = 1:30 pm IST). This script needs 10. Every answer is saved in CACHE, so a
# rerun only sends the requests that are still missing and never wastes quota.
CACHE = OUT / f"results_{MODEL}.json"
PAUSE_S = 13                                # gap between live calls: stays under ~5 requests/minute

# ---------------------------------------------------------------------------
# Ground truth. Because WE made the chart, we know the right answers exactly.
# ---------------------------------------------------------------------------
MONTHS = ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
VALUES = [82.4, 87.1, 78.6, 91.3, 88.7, 84.2]   # ATL Lab attendance %, Class 8

QUESTIONS = {
    # point e strength: the main point of a chart
    "Q1 main point": "Which month had the highest attendance, and is the overall trend "
                     "from July to December rising, falling or mixed? Answer in one sentence.",
    # point f weak spot: one exact value
    "Q2 exact value": "What was the exact attendance percentage in September? "
                      "Reply with the number only.",
    # point f weak spot: counting + exact comparison against a threshold
    "Q3 count": "How many months had attendance above 85%? Give the number, then name the months.",
}
TRUTH = {
    "Q1 main point": "October (91.3%); mixed (up and down), ending a little above July",
    "Q2 exact value": "78.6",
    "Q3 count": "3: Aug, Oct, Nov",
}


# ---------------------------------------------------------------------------
# Part 1: make the chart and extract text from its PDF
# ---------------------------------------------------------------------------
def make_chart() -> dict[str, Path]:
    plt.rcParams["pdf.fonttype"] = 42          # real text in the PDF, so it can be extracted
    fig, ax = plt.subplots(figsize=(8, 5))
    bars = ax.bar(MONTHS, VALUES, color="#4C78A8")
    ax.bar_label(bars, labels=[f"{v}" for v in VALUES], fontsize=8)   # small value labels
    ax.set_title("ATL Lab attendance, Class 8 (Jul–Dec 2026)")
    ax.set_ylabel("Attendance %")
    ax.set_ylim(70, 95)                         # cut y-axis: makes bars look more different
    fig.tight_layout()

    paths = {
        "small_png": OUT / "chart_small.png",   # 8x5 in at 60 dpi  -> 480 x 300 px
        "large_png": OUT / "chart_large.png",   # 8x5 in at 200 dpi -> 1600 x 1000 px
        "pdf": OUT / "chart.pdf",               # digital (vector) PDF: carries its own text
    }
    fig.savefig(paths["small_png"], dpi=60)
    fig.savefig(paths["large_png"], dpi=200)
    fig.savefig(paths["pdf"])
    plt.close(fig)
    return paths


def extract_text(pdf_path: Path) -> str:
    # This is what a normal PDF text extractor gives you: characters only, no bars.
    return "\n".join(page.extract_text() or "" for page in PdfReader(pdf_path).pages)


# ---------------------------------------------------------------------------
# Helpers: one request, and reading the token counts out of usage_metadata
# ---------------------------------------------------------------------------
def thinking_config(level: str = "low") -> types.ThinkingConfig | None:
    return types.ThinkingConfig(thinking_level=level)


def tokens_by_modality(usage) -> dict[str, int]:
    # prompt_tokens_details splits the INPUT by modality, e.g. TEXT 45, IMAGE 1120
    out = {}
    for d in (usage.prompt_tokens_details or []):
        out[str(d.modality.value if hasattr(d.modality, "value") else d.modality)] = d.token_count or 0
    return out


def ask(key: str, contents, media_resolution=None) -> dict:
    """Return a saved result for `key` if we have one; otherwise call Gemini once and save it."""
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    if key in cache:
        return cache[key]
    for attempt in range(1, 4):
        try:
            result = _call(contents, media_resolution)
            break
        except (errors.ClientError, errors.ServerError) as e:
            per_day = "PerDay" in str(e)
            if e.code == 429 and per_day:
                print(f"\nDaily quota reached at '{key}'. Results so far are saved in {CACHE.name}.")
                print("It resets at midnight Pacific (1:30 pm IST). Rerun after that, or set")
                print("GEMINI_MODEL in .env to another Flash model (quota is per model).")
                sys.exit(1)
            if e.code in (429, 500, 503) and attempt < 3:
                # per-minute limit or a busy server: wait, then try the same request again
                print(f"  ({e.code} at '{key}', waiting 30 s and retrying, attempt {attempt}/3)")
                time.sleep(30)
                continue
            raise
    cache[key] = result
    CACHE.write_text(json.dumps(cache, indent=2, ensure_ascii=False))
    time.sleep(PAUSE_S)
    return result


def _call(contents, media_resolution=None) -> dict:
    config = types.GenerateContentConfig(
        thinking_config=thinking_config("low"),
        media_resolution=media_resolution,      # None = model default (1,120 for images on Gemini 3)
    )
    r = client.models.generate_content(model=MODEL, contents=contents, config=config)
    u = r.usage_metadata
    mod = tokens_by_modality(u)
    in_tok = u.prompt_token_count or 0
    out_tok = u.candidates_token_count or 0
    think_tok = u.thoughts_token_count or 0
    return {
        "answer": (r.text or "").strip().replace("\n", " "),
        "in": in_tok,
        "image": mod.get("IMAGE", 0),
        "text_in": mod.get("TEXT", 0),
        "out": out_tok,
        "think": think_tok,
        # Day 2 formula: input × input price + (output + thinking) × output price
        "cost": in_tok * PRICE_IN_PER_M / 1e6 + (out_tok + think_tok) * PRICE_OUT_PER_M / 1e6,
    }


# ---------------------------------------------------------------------------
# Part 2: same 3 questions, image vs extracted text
# ---------------------------------------------------------------------------
def part_2(paths: dict[str, Path], chart_text: str) -> None:
    image_part = types.Part.from_bytes(data=paths["large_png"].read_bytes(), mime_type="image/png")
    text_part = "Text extracted from a chart (PDF text layer):\n" + chart_text

    print("\nPART 2: same chart, same questions, image vs extracted text")
    rows = []
    for qid, q in QUESTIONS.items():
        for label, media in (("image", image_part), ("text", text_part)):
            m = ask(f"{qid}|{label}", [media, q])
            rows.append((qid, label, m))
            print(f"\n{qid} [{label}]  truth: {TRUTH[qid]}")
            print(f"  answer: {m['answer']}")
            print(f"  tokens: in {m['in']} (image {m['image']}, text {m['text_in']}), "
                  f"out {m['out']}, think {m['think']}, cost ${m['cost']:.6f}")

    header = f"{'Question':<15} {'Sent as':<6} {'In tok':>7} {'Image':>6} {'Text in':>8} {'Out':>5} {'Think':>6} {'Cost $':>9}"
    print("\n" + header)
    print("-" * len(header))
    for qid, label, m in rows:
        print(f"{qid:<15} {label:<6} {m['in']:>7} {m['image']:>6} {m['text_in']:>8} "
              f"{m['out']:>5} {m['think']:>6} {m['cost']:>9.6f}")
    print("Cost is the paid-tier price for one request (free tier: no charge).")


# ---------------------------------------------------------------------------
# Part 3: image tokens at two pixel sizes x two media_resolution settings
# ---------------------------------------------------------------------------
def part_3(paths: dict[str, Path]) -> None:
    print("\nPART 3: image tokens by pixel size and media_resolution")
    # count_tokens is free, but it doesn't take media_resolution, so it shows the default only
    for key in ("small_png", "large_png"):
        part = types.Part.from_bytes(data=paths[key].read_bytes(), mime_type="image/png")
        n = client.models.count_tokens(model=MODEL, contents=[part]).total_tokens
        print(f"  count_tokens, default resolution, {key:<9}: {n} tokens")

    # For LOW vs HIGH we send a tiny request and read the IMAGE tokens from usage_metadata.
    header = f"\n  {'Image':<10} {'media_resolution':<17} {'Image tok':>9} {'Input cost $':>13}"
    print(header)
    for key in ("small_png", "large_png"):
        part = types.Part.from_bytes(data=paths[key].read_bytes(), mime_type="image/png")
        for res in (types.MediaResolution.MEDIA_RESOLUTION_LOW, types.MediaResolution.MEDIA_RESOLUTION_HIGH):
            name = res.value.replace("MEDIA_RESOLUTION_", "")
            m = ask(f"part3|{key}|{name}", [part, "Reply with the single word OK."], media_resolution=res)
            print(f"  {key:<10} {name:<17} {m['image']:>9} {m['image'] * PRICE_IN_PER_M / 1e6:>13.6f}")


if __name__ == "__main__":
    print(f"Model: {MODEL}")
    paths = make_chart()
    chart_text = extract_text(paths["pdf"])

    print("\nPART 1: text extracted from the chart's PDF (this is ALL the 'text' version gets)")
    print("-" * 60)
    print(chart_text)
    print("-" * 60)
    print("Text tokens for this extract:",
          client.models.count_tokens(model=MODEL, contents=chart_text).total_tokens)

    part_2(paths, chart_text)
    part_3(paths)
