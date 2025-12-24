"""
Configuration module for the Sentiment Analysis Backend
Loads all settings from environment variables with sensible defaults
"""
import os
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # Database Configuration
    postgres_user: str = "sentiment_user"
    postgres_password: str = "sentiment_pass"
    postgres_db: str = "sentiment_db"
    postgres_host: str = "database"
    postgres_port: int = 5432
    database_url: str = ""
    
    # Redis Configuration
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_stream_name: str = "social_posts_stream"
    redis_consumer_group: str = "sentiment_workers"
    redis_cache_prefix: str = "sentiment_cache"
    
    # AI Model Configuration
    huggingface_model: str = "distilbert-base-uncased-finetuned-sst-2-english"
    emotion_model: str = "j-hartmann/emotion-english-distilroberta-base"
    external_llm_provider: str = "groq"
    external_llm_api_key: str = ""
    external_llm_model: str = "llama-3.1-8b-instant"
    
    # API Configuration
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"
    
    # Alert Configuration
    alert_negative_ratio_threshold: float = 2.0
    alert_window_minutes: int = 5
    alert_min_posts: int = 10
    
    class Config:
        env_file = ".env"
        case_sensitive = False
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Build database URL if not provided
        if not self.database_url:
            self.database_url = (
                f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            )


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()
