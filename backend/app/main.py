"""Usage: uv run uvicorn backend.app.main:app --reload"""

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import Depends, FastAPI

from ..api.auth import router as auth_router
from ..api.improvement import router as improvement_router
from ..api.ocr import router as ocr_router
from ..api.scoring import router as scoring_router
from ..api.tracker import router as tracker_router
from .core.auth import current_user
from .module.improvement.main import load_models

# Reads the PG* database settings from .env. Variables already set, as in a deployment, are kept.
load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the improvement models before serving, so the first request doesn't pay for it.
    load_models()
    yield


app = FastAPI(title="MyCareerAI", lifespan=lifespan)
app.include_router(auth_router, prefix="/api")
# Every other router requires a logged-in user; add new ones here the same way.
app.include_router(ocr_router, prefix="/api", dependencies=[Depends(current_user)])
app.include_router(scoring_router, prefix="/api", dependencies=[Depends(current_user)])
app.include_router(improvement_router, prefix="/api", dependencies=[Depends(current_user)])
app.include_router(tracker_router, prefix="/api", dependencies=[Depends(current_user)])
