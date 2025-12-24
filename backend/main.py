"""
Sentiment Analysis Platform - Backend API
FastAPI application entry point with startup/shutdown handlers
"""
import logging
import os
import asyncio
from contextlib import asynccontextmanager
from typing import Optional

import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import get_settings
from models.database import Database
from api.routes import router as api_router
from api.websocket import router as ws_router

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

db: Optional[Database] = None
redis_client: Optional[redis.Redis] = None
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and Redis on startup; close on shutdown."""
    global db, redis_client
    
    logger.info("Starting Sentiment Analysis Backend...")
    
    try:
        db = Database(settings.database_url)
        await db.create_tables()
        logger.info("Database tables created/verified")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        raise
    
    try:
        redis_client = redis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            decode_responses=True
        )
        await redis_client.ping()
        logger.info("Redis connection established")
    except Exception as e:
        logger.error(f"Redis initialization failed: {e}")
        # Redis is optional; continue without it
        redis_client = None
    
    import models.database as models_db
    models_db.db = db
    
    logger.info("Backend startup complete")
    
    yield
    
    logger.info("Shutting down...")
    
    if redis_client:
        await redis_client.close()
    
    if db:
        await db.close()
    
    logger.info("Shutdown complete")


app = FastAPI(
    title="Sentiment Analysis Platform",
    description="Real-time sentiment analysis of social media posts",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(ws_router)


@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "name": "Sentiment Analysis Platform API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/api/health"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True
    )
