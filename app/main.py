from fastapi import FastAPI

app = FastAPI(title="CRM")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}