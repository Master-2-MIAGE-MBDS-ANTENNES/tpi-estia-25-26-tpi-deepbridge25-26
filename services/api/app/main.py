from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import health, inference, studies
from app.settings import get_settings


settings = get_settings()

app = FastAPI(
    title="DeepBridge API",
    version="0.1.0",
    description="AI and measurement API for carotid stenosis research.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(studies.router)
app.include_router(inference.router)
