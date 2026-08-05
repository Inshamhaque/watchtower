import os

from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# How often the background tick loop fires (seconds)
TICK_INTERVAL = float(os.getenv("TICK_INTERVAL", "4"))

# Backend URL the Streamlit frontend talks to
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

# Which domain adapter is active. Must be a key in adapters.ADAPTERS.
ACTIVE_ADAPTER = os.getenv("ACTIVE_ADAPTER", "restaurant")

# If no Groq key is set, the Supervisor falls back to deterministic rule-based
# incident correlation so the framework still runs end-to-end.
LLM_ENABLED = bool(GROQ_API_KEY)
