"""
Data Aggregation Service
Provides aggregated sentiment metrics for dashboards and reports
Includes Redis caching for performance
"""
import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
import redis.asyncio as redis
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import SentimentAnalysis, SocialMediaPost

logger = logging.getLogger(__name__)


class AggregatorService:
    """
    Aggregates sentiment data for visualization and reporting
    """
    
    def __init__(self, redis_client: redis.Redis, cache_prefix: str = "sentiment_cache"):
        self.redis = redis_client
        self.cache_prefix = cache_prefix
        self.cache_ttl = 60  # 60 seconds default TTL
    
    async def get_distribution(
        self, 
        db: AsyncSession,
        hours: int = 24,
        source: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get current sentiment distribution for a time period
        
        Args:
            db: Database session
            hours: Look back period in hours
            source: Optional source filter
            
        Returns:
            Distribution data with counts and percentages
        """
        cache_key = f"{self.cache_prefix}:distribution:{hours}:{source or 'all'}"
        
        # Try cache first
        try:
            cached = await self.redis.get(cache_key)
            if cached:
                result = json.loads(cached)
                result['cached'] = True
                return result
        except Exception as e:
            logger.warning(f"Cache read failed: {e}")
        
        # Calculate from database
        threshold = datetime.utcnow() - timedelta(hours=hours)
        
        # Build query
        query = (
            select(
                SentimentAnalysis.sentiment_label,
                func.count(SentimentAnalysis.id).label('count')
            )
            .join(SocialMediaPost, SentimentAnalysis.post_id == SocialMediaPost.post_id)
            .where(SentimentAnalysis.analyzed_at >= threshold)
        )
        
        if source:
            query = query.where(SocialMediaPost.source == source)
        
        query = query.group_by(SentimentAnalysis.sentiment_label)
        
        result = await db.execute(query)
        rows = result.all()
        
        # Build distribution
        distribution = {'positive': 0, 'negative': 0, 'neutral': 0}
        for row in rows:
            label = row.sentiment_label.lower()
            if label in distribution:
                distribution[label] = row.count
        
        total = sum(distribution.values())
        
        # Calculate percentages
        percentages = {
            key: round((value / total * 100), 2) if total > 0 else 0.0
            for key, value in distribution.items()
        }
        
        # Get top emotions
        emotion_query = (
            select(
                SentimentAnalysis.emotion,
                func.count(SentimentAnalysis.id).label('count')
            )
            .join(SocialMediaPost, SentimentAnalysis.post_id == SocialMediaPost.post_id)
            .where(
                and_(
                    SentimentAnalysis.analyzed_at >= threshold,
                    SentimentAnalysis.emotion.isnot(None)
                )
            )
        )
        
        if source:
            emotion_query = emotion_query.where(SocialMediaPost.source == source)
        
        emotion_query = emotion_query.group_by(SentimentAnalysis.emotion)
        
        emotion_result = await db.execute(emotion_query)
        emotion_rows = emotion_result.all()
        
        top_emotions = {}
        for row in emotion_rows:
            if row.emotion:
                top_emotions[row.emotion] = row.count
        
        response = {
            'timeframe_hours': hours,
            'source': source,
            'distribution': distribution,
            'total': total,
            'percentages': percentages,
            'top_emotions': top_emotions,
            'cached': False,
            'cached_at': datetime.utcnow().isoformat()
        }
        
        # Cache result
        try:
            await self.redis.setex(cache_key, self.cache_ttl, json.dumps(response))
        except Exception as e:
            logger.warning(f"Cache write failed: {e}")
        
        return response
    
    async def get_aggregate(
        self,
        db: AsyncSession,
        period: str = 'hour',
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        source: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get sentiment counts aggregated by time period
        
        Args:
            db: Database session
            period: 'minute', 'hour', or 'day'
            start_date: Start of time range
            end_date: End of time range
            source: Optional source filter
            
        Returns:
            Time-series aggregated data
        """
        # Set defaults
        if end_date is None:
            end_date = datetime.utcnow()
        if start_date is None:
            start_date = end_date - timedelta(hours=24)
        
        # PostgreSQL date_trunc format
        trunc_map = {
            'minute': 'minute',
            'hour': 'hour',
            'day': 'day'
        }
        trunc_format = trunc_map.get(period, 'hour')
        
        # Build aggregation query
        time_bucket = func.date_trunc(trunc_format, SentimentAnalysis.analyzed_at)
        
        query = (
            select(
                time_bucket.label('timestamp'),
                SentimentAnalysis.sentiment_label,
                func.count(SentimentAnalysis.id).label('count'),
                func.avg(SentimentAnalysis.confidence_score).label('avg_confidence')
            )
            .join(SocialMediaPost, SentimentAnalysis.post_id == SocialMediaPost.post_id)
            .where(
                and_(
                    SentimentAnalysis.analyzed_at >= start_date,
                    SentimentAnalysis.analyzed_at <= end_date
                )
            )
        )
        
        if source:
            query = query.where(SocialMediaPost.source == source)
        
        query = query.group_by(time_bucket, SentimentAnalysis.sentiment_label)
        query = query.order_by(time_bucket)
        
        result = await db.execute(query)
        rows = result.all()
        
        # Reorganize data by timestamp
        time_data = {}
        for row in rows:
            ts = row.timestamp.isoformat() if row.timestamp else None
            if ts not in time_data:
                time_data[ts] = {
                    'timestamp': ts,
                    'positive_count': 0,
                    'negative_count': 0,
                    'neutral_count': 0,
                    'total_count': 0,
                    'confidence_sum': 0.0,
                    'confidence_count': 0
                }
            
            label = row.sentiment_label.lower()
            count = row.count
            
            if label == 'positive':
                time_data[ts]['positive_count'] = count
            elif label == 'negative':
                time_data[ts]['negative_count'] = count
            elif label == 'neutral':
                time_data[ts]['neutral_count'] = count
            
            time_data[ts]['total_count'] += count
            if row.avg_confidence:
                time_data[ts]['confidence_sum'] += row.avg_confidence * count
                time_data[ts]['confidence_count'] += count
        
        # Calculate percentages and averages
        data = []
        summary = {'total_posts': 0, 'positive_total': 0, 'negative_total': 0, 'neutral_total': 0}
        
        for ts, td in sorted(time_data.items()):
            total = td['total_count']
            avg_conf = (td['confidence_sum'] / td['confidence_count']) if td['confidence_count'] > 0 else 0.0
            
            entry = {
                'timestamp': td['timestamp'],
                'positive_count': td['positive_count'],
                'negative_count': td['negative_count'],
                'neutral_count': td['neutral_count'],
                'total_count': total,
                'positive_percentage': round((td['positive_count'] / total * 100), 2) if total > 0 else 0.0,
                'negative_percentage': round((td['negative_count'] / total * 100), 2) if total > 0 else 0.0,
                'neutral_percentage': round((td['neutral_count'] / total * 100), 2) if total > 0 else 0.0,
                'average_confidence': round(avg_conf, 2)
            }
            data.append(entry)
            
            summary['total_posts'] += total
            summary['positive_total'] += td['positive_count']
            summary['negative_total'] += td['negative_count']
            summary['neutral_total'] += td['neutral_count']
        
        return {
            'period': period,
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'data': data,
            'summary': summary
        }
    
    async def get_recent_metrics(
        self,
        db: AsyncSession
    ) -> Dict[str, Any]:
        """
        Get metrics for the last minute, hour, and 24 hours
        Used for periodic WebSocket updates
        """
        now = datetime.utcnow()
        
        async def get_counts(threshold: datetime) -> Dict[str, int]:
            query = (
                select(
                    SentimentAnalysis.sentiment_label,
                    func.count(SentimentAnalysis.id).label('count')
                )
                .where(SentimentAnalysis.analyzed_at >= threshold)
                .group_by(SentimentAnalysis.sentiment_label)
            )
            result = await db.execute(query)
            rows = result.all()
            
            counts = {'positive': 0, 'negative': 0, 'neutral': 0, 'total': 0}
            for row in rows:
                label = row.sentiment_label.lower()
                if label in counts:
                    counts[label] = row.count
                    counts['total'] += row.count
            return counts
        
        last_minute = await get_counts(now - timedelta(minutes=1))
        last_hour = await get_counts(now - timedelta(hours=1))
        last_24_hours = await get_counts(now - timedelta(hours=24))
        
        return {
            'last_minute': last_minute,
            'last_hour': last_hour,
            'last_24_hours': last_24_hours
        }
