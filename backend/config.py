import os
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# How often the background loop ticks (seconds)
TICK_INTERVAL = float(os.getenv("TICK_INTERVAL", "4"))

# Backend URL the Streamlit frontend talks to
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

# If no Groq key is set, the Supervisor falls back to a deterministic
# rule-based incident generator so the demo still runs end-to-end.
LLM_ENABLED = bool(GROQ_API_KEY)
