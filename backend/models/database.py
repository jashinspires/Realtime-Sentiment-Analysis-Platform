"""
Database models and connection setup for the Sentiment Analysis Platform
Uses SQLAlchemy 2.0 async patterns with PostgreSQL
"""
from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Column, Integer, String, Text, Float, DateTime, JSON,
    ForeignKey, Index, create_engine
)
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

Base = declarative_base()


class SocialMediaPost(Base):
    """
    Stores raw social media posts
    Table: social_media_posts
    """
    __tablename__ = "social_media_posts"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(String(255), unique=True, nullable=False, index=True)
    source = Column(String(50), nullable=False, index=True)
    content = Column(Text, nullable=False)
    author = Column(String(255), nullable=False)
    created_at = Column(DateTime, nullable=False)
    ingested_at = Column(DateTime, default=func.now(), nullable=False)
    
    # Relationship to sentiment analysis
    analyses = relationship("SentimentAnalysis", back_populates="post", cascade="all, delete-orphan")
    
    # Indexes for frequently queried columns
    __table_args__ = (
        Index('idx_posts_created_at', 'created_at'),
        Index('idx_posts_source_created', 'source', 'created_at'),
    )
    
    def to_dict(self):
        return {
            "id": self.id,
            "post_id": self.post_id,
            "source": self.source,
            "content": self.content,
            "author": self.author,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "ingested_at": self.ingested_at.isoformat() if self.ingested_at else None
        }


class SentimentAnalysis(Base):
    """
    Stores sentiment analysis results
    Table: sentiment_analysis
    """
    __tablename__ = "sentiment_analysis"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(String(255), ForeignKey("social_media_posts.post_id", ondelete="CASCADE"), nullable=False)
    model_name = Column(String(100), nullable=False)
    sentiment_label = Column(String(20), nullable=False)  # positive, negative, neutral
    confidence_score = Column(Float, nullable=False)
    emotion = Column(String(50), nullable=True)  # joy, anger, sadness, fear, surprise, neutral
    analyzed_at = Column(DateTime, default=func.now(), nullable=False, index=True)
    
    # Relationship to post
    post = relationship("SocialMediaPost", back_populates="analyses")
    
    # Indexes for frequently queried columns
    __table_args__ = (
        Index('idx_analysis_sentiment', 'sentiment_label'),
        Index('idx_analysis_analyzed_at', 'analyzed_at'),
    )
    
    def to_dict(self):
        return {
            "id": self.id,
            "post_id": self.post_id,
            "model_name": self.model_name,
            "sentiment_label": self.sentiment_label,
            "confidence_score": self.confidence_score,
            "emotion": self.emotion,
            "analyzed_at": self.analyzed_at.isoformat() if self.analyzed_at else None
        }


class SentimentAlert(Base):
    """
    Stores triggered alerts
    Table: sentiment_alerts
    """
    __tablename__ = "sentiment_alerts"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    alert_type = Column(String(50), nullable=False)  # e.g., "high_negative_ratio"
    threshold_value = Column(Float, nullable=False)
    actual_value = Column(Float, nullable=False)
    window_start = Column(DateTime, nullable=False)
    window_end = Column(DateTime, nullable=False)
    post_count = Column(Integer, nullable=False)
    triggered_at = Column(DateTime, default=func.now(), nullable=False, index=True)
    details = Column(JSON, nullable=True)
    
    # Indexes
    __table_args__ = (
        Index('idx_alerts_triggered_at', 'triggered_at'),
        Index('idx_alerts_type', 'alert_type'),
    )
    
    def to_dict(self):
        return {
            "id": self.id,
            "alert_type": self.alert_type,
            "threshold_value": self.threshold_value,
            "actual_value": self.actual_value,
            "window_start": self.window_start.isoformat() if self.window_start else None,
            "window_end": self.window_end.isoformat() if self.window_end else None,
            "post_count": self.post_count,
            "triggered_at": self.triggered_at.isoformat() if self.triggered_at else None,
            "details": self.details
        }


# Database connection management
class Database:
    """Async database connection manager"""
    
    def __init__(self, database_url: str):
        self.database_url = database_url
        self.engine = create_async_engine(
            database_url,
            echo=False,
            pool_size=10,
            max_overflow=20
        )
        self.async_session = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False
        )
    
    async def create_tables(self):
        """Create all database tables"""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    
    async def drop_tables(self):
        """Drop all database tables"""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    
    async def get_session(self) -> AsyncSession:
        """Get a new database session"""
        async with self.async_session() as session:
            yield session
    
    async def close(self):
        """Close database connection"""
        await self.engine.dispose()


# Global database instance (initialized in main.py)
db: Optional[Database] = None


async def get_db() -> AsyncSession:
    """Dependency for getting database sessions"""
    async with db.async_session() as session:
        yield session
