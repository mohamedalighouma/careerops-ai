from fastapi import FastAPI

app = FastAPI(title="CareerOps AI")


@app.get("/health")
def health() -> dict[str, str]:
    """Process liveness only."""
    return {"status": "ok"}
