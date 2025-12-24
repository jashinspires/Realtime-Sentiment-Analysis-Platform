"""
Database processor for worker service
Handles saving posts and analysis results to the database
"""
import logging
from datetime import datetime
from typing import Dict, Any, Tuple

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

logger = logging.getLogger(__name__)


# Define models inline to avoid import issues
from sqlalchemy import Column, Integer, String, Text, Float, DateTime, JSON, ForeignKey, Index
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

Base = declarative_base()


class SocialMediaPost(Base):
    """Social media post model"""
    __tablename__ = "social_media_posts"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(String(255), unique=True, nullable=False, index=True)
    source = Column(String(50), nullable=False, index=True)
    content = Column(Text, nullable=False)
    author = Column(String(255), nullable=False)
    created_at = Column(DateTime, nullable=False)
    ingested_at = Column(DateTime, default=func.now(), nullable=False)
    
    analyses = relationship("SentimentAnalysis", back_populates="post", cascade="all, delete-orphan")


class SentimentAnalysis(Base):
    """Sentiment analysis result model"""
    __tablename__ = "sentiment_analysis"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(String(255), ForeignKey("social_media_posts.post_id", ondelete="CASCADE"), nullable=False)
    model_name = Column(String(100), nullable=False)
    sentiment_label = Column(String(20), nullable=False)
    confidence_score = Column(Float, nullable=False)
    emotion = Column(String(50), nullable=True)
    analyzed_at = Column(DateTime, default=func.now(), nullable=False, index=True)
    
    post = relationship("SocialMediaPost", back_populates="analyses")


async def save_post_and_analysis(
    session: AsyncSession,
    post_data: Dict[str, Any],
    sentiment_result: Dict[str, Any],
    emotion_result: Dict[str, Any]
) -> Tuple[int, int]:
    """
    Save post and analysis results to database
    
    Args:
        session: SQLAlchemy async session
        post_data: Original post data from ingester
        sentiment_result: Output from analyze_sentiment()
        emotion_result: Output from analyze_emotion()
        
    Returns:
        tuple: (post_id, analysis_id) - database IDs of created records
    """
    try:
        # Parse created_at - ensure it's a naive UTC datetime
        created_at = post_data.get('created_at')
        if isinstance(created_at, str):
            try:
                # Parse ISO format and convert to naive UTC
                dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                # Remove timezone info for naive datetime
                created_at = dt.replace(tzinfo=None)
            except ValueError:
                created_at = datetime.utcnow()
        elif isinstance(created_at, datetime):
            # Remove timezone if present
            created_at = created_at.replace(tzinfo=None)
        else:
            created_at = datetime.utcnow()
        
        # Check if post already exists
        existing = await session.execute(
            select(SocialMediaPost).where(SocialMediaPost.post_id == post_data['post_id'])
        )
        existing_post = existing.scalar_one_or_none()
        
        if existing_post:
            # Update ingested_at timestamp
            existing_post.ingested_at = datetime.utcnow()
            post_db_id = existing_post.id
            logger.debug(f"Updated existing post: {post_data['post_id']}")
        else:
            # Create new post
            post = SocialMediaPost(
                post_id=post_data['post_id'],
                source=post_data.get('source', 'unknown'),
                content=post_data.get('content', ''),
                author=post_data.get('author', 'anonymous'),
                created_at=created_at,
                ingested_at=datetime.utcnow()
            )
            session.add(post)
            await session.flush()
            post_db_id = post.id
        
        # Create sentiment analysis record
        analysis = SentimentAnalysis(
            post_id=post_data['post_id'],
            model_name=sentiment_result.get('model_name', 'unknown'),
            sentiment_label=sentiment_result.get('sentiment_label', 'neutral'),
            confidence_score=sentiment_result.get('confidence_score', 0.5),
            emotion=emotion_result.get('emotion'),
            analyzed_at=datetime.utcnow()
        )
        session.add(analysis)
        await session.flush()
        analysis_db_id = analysis.id
        
        # Commit transaction
        await session.commit()
        
        return post_db_id, analysis_db_id
        
    except Exception as e:
        await session.rollback()
        logger.error(f"Failed to save post and analysis: {e}")
        raise
