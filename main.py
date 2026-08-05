"""Dev entrypoint: `python main.py` (also works via `uvicorn core.api:app`)."""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("core.api:app", host="127.0.0.1", port=8000, reload=True)
