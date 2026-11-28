# genai_models.py: confirm the key loads, then list the Flash models it can use
import os
from dotenv import load_dotenv
from google import genai

# Read .env into environment variables. It looks in this script's folder first,
# then the parent folders, so the .env in your project root will be found.
load_dotenv()

key = os.getenv("GEMINI_API_KEY")
if not key:
    raise SystemExit("GEMINI_API_KEY not found. Check the .env file name and the variable name.")

# Show only the first and last 4 characters. Never print the full key.
print(f"Key loaded: {key[:4]}...{key[-4:]} ({len(key)} chars)")

client = genai.Client()           # now finds GEMINI_API_KEY
for m in client.models.list():    # this is a real API call, so it also checks the key is valid
    if "flash" in m.name:
        print(m.name)