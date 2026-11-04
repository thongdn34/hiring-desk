import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db import init_database
from app.hr import router as hr_router
from app.public import router as public_router
from app.submissions import router as submissions_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    database_url = os.environ.get("DATABASE_URL")
    if database_url:
        init_database(database_url)
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(public_router)
app.include_router(submissions_router)
app.include_router(hr_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
