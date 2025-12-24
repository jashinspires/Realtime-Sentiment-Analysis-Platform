"""
REST API Routes for Sentiment Analysis Platform
Provides endpoints for health checks, posts retrieval, and sentiment aggregation
"""
import logging
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models.database import get_db, SocialMediaPost, SentimentAnalysis
from services.aggregator import AggregatorService
from config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """
    Check system health and connectivity
    
    Returns:
        Health status with service connectivity and stats
    """
    from main import redis_client
    
    status = "healthy"
    services = {
        "database": "connected",
        "redis": "connected"
    }
    stats = {
        "total_posts": 0,
        "total_analyses": 0,
        "recent_posts_1h": 0
    }
    
    # Check database
    try:
        result = await db.execute(select(func.count(SocialMediaPost.id)))
        stats["total_posts"] = result.scalar() or 0
        
        result = await db.execute(select(func.count(SentimentAnalysis.id)))
        stats["total_analyses"] = result.scalar() or 0
        
        # Count recent posts
        one_hour_ago = datetime.utcnow() - timedelta(hours=1)
        result = await db.execute(
            select(func.count(SocialMediaPost.id))
            .where(SocialMediaPost.ingested_at >= one_hour_ago)
        )
        stats["recent_posts_1h"] = result.scalar() or 0
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        services["database"] = "disconnected"
        status = "unhealthy"
    
    # Check Redis
    try:
        if redis_client:
            await redis_client.ping()
        else:
            services["redis"] = "disconnected"
            status = "degraded" if status == "healthy" else status
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        services["redis"] = "disconnected"
        status = "degraded" if status == "healthy" else status
    
    response = {
        "status": status,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "services": services,
        "stats": stats
    }
    
    if status == "unhealthy":
        raise HTTPException(status_code=503, detail=response)
    
    return response


@router.get("/api/posts")
async def get_posts(
    limit: int = Query(50, ge=1, le=100, description="Max posts to return"),
    offset: int = Query(0, ge=0, description="Number of posts to skip"),
    source: Optional[str] = Query(None, description="Filter by platform"),
    sentiment: Optional[str] = Query(None, description="Filter by sentiment"),
    start_date: Optional[datetime] = Query(None, description="Filter posts after this date"),
    end_date: Optional[datetime] = Query(None, description="Filter posts before this date"),
    db: AsyncSession = Depends(get_db)
):
    """
    Retrieve posts with filtering and pagination
    
    Returns:
        Paginated list of posts with their sentiment analysis
    """
    # Base query with join to get sentiment
    query = (
        select(SocialMediaPost)
        .options(selectinload(SocialMediaPost.analyses))
        .order_by(SocialMediaPost.created_at.desc())
    )
    
    # Apply filters
    filters = []
    
    if source:
        filters.append(SocialMediaPost.source == source)
    
    if start_date:
        filters.append(SocialMediaPost.created_at >= start_date)
    
    if end_date:
        filters.append(SocialMediaPost.created_at <= end_date)
    
    if filters:
        query = query.where(and_(*filters))
    
    # If filtering by sentiment, need to join with analysis
    if sentiment:
        query = (
            select(SocialMediaPost)
            .join(SentimentAnalysis, SocialMediaPost.post_id == SentimentAnalysis.post_id)
            .options(selectinload(SocialMediaPost.analyses))
            .where(SentimentAnalysis.sentiment_label == sentiment.lower())
            .order_by(SocialMediaPost.created_at.desc())
        )
        if filters:
            query = query.where(and_(*filters))
    
    # Get total count
    count_query = select(func.count(SocialMediaPost.id))
    if filters:
        count_query = count_query.where(and_(*filters))
    if sentiment:
        count_query = (
            select(func.count(SocialMediaPost.id))
            .join(SentimentAnalysis, SocialMediaPost.post_id == SentimentAnalysis.post_id)
            .where(SentimentAnalysis.sentiment_label == sentiment.lower())
        )
        if filters:
            count_query = count_query.where(and_(*filters))
    
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0
    
    # Apply pagination
    query = query.offset(offset).limit(limit)
    
    result = await db.execute(query)
    posts = result.scalars().unique().all()
    
    # Format response
    posts_data = []
    for post in posts:
        post_dict = {
            "post_id": post.post_id,
            "source": post.source,
            "content": post.content,
            "author": post.author,
            "created_at": post.created_at.isoformat() + "Z" if post.created_at else None,
        }
        
        # Add sentiment from first analysis
        if post.analyses:
            analysis = post.analyses[0]
            post_dict["sentiment"] = {
                "label": analysis.sentiment_label,
                "confidence": analysis.confidence_score,
                "emotion": analysis.emotion,
                "model_name": analysis.model_name
            }
        else:
            post_dict["sentiment"] = None
        
        posts_data.append(post_dict)
    
    return {
        "posts": posts_data,
        "total": total,
        "limit": limit,
        "offset": offset,
        "filters": {
            "source": source,
            "sentiment": sentiment,
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None
        }
    }


@router.get("/api/sentiment/aggregate")
async def get_sentiment_aggregate(
    period: str = Query(..., regex="^(minute|hour|day)$", description="Aggregation granularity"),
    start_date: Optional[datetime] = Query(None, description="Start of time range"),
    end_date: Optional[datetime] = Query(None, description="End of time range"),
    source: Optional[str] = Query(None, description="Filter by platform"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get sentiment counts aggregated by time period
    
    Returns:
        Time-series aggregated sentiment data
    """
    from main import redis_client
    
    aggregator = AggregatorService(redis_client)
    return await aggregator.get_aggregate(
        db=db,
        period=period,
        start_date=start_date,
        end_date=end_date,
        source=source
    )


@router.get("/api/sentiment/distribution")
async def get_sentiment_distribution(
    hours: int = Query(24, ge=1, le=168, description="Look back period in hours"),
    source: Optional[str] = Query(None, description="Filter by platform"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get current sentiment distribution for dashboard
    
    Returns:
        Sentiment distribution with counts and percentages
    """
    from main import redis_client
    
    aggregator = AggregatorService(redis_client)
    return await aggregator.get_distribution(
        db=db,
        hours=hours,
        source=source
    )


@router.get("/api/alerts")
async def get_alerts(
    limit: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """
    Get recent alerts
    """
    from services.alerting import AlertService
    from main import redis_client
    
    alert_service = AlertService(redis_client)
    return await alert_service.get_recent_alerts(db, limit=limit)
