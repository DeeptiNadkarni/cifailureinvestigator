"""Production import target: main:app."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
from ci_investigator.main import app, settings  # noqa: E402

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=settings.port)
