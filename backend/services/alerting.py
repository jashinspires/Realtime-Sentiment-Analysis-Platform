"""
Alert Service
Monitors sentiment metrics and triggers alerts on anomalies
"""
import os
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import redis.asyncio as redis
from sqlalchemy import select, func, and_, insert
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import SentimentAnalysis, SentimentAlert

logger = logging.getLogger(__name__)


class AlertService:
    """
    Monitors sentiment metrics and triggers alerts on anomalies
    """
    
    def __init__(
        self,
        redis_client: redis.Redis,
        threshold: float = None,
        window_minutes: int = None,
        min_posts: int = None
    ):
        """
        Initialize with configuration from environment variables
        """
        self.redis = redis_client
        self.threshold = threshold or float(os.getenv("ALERT_NEGATIVE_RATIO_THRESHOLD", "2.0"))
        self.window_minutes = window_minutes or int(os.getenv("ALERT_WINDOW_MINUTES", "5"))
        self.min_posts = min_posts or int(os.getenv("ALERT_MIN_POSTS", "10"))
        
        logger.info(
            f"AlertService initialized: threshold={self.threshold}, "
            f"window={self.window_minutes}min, min_posts={self.min_posts}"
        )
    
    async def check_thresholds(self, db: AsyncSession) -> Optional[Dict[str, Any]]:
        """
        Check if current sentiment metrics exceed alert thresholds
        
        Logic:
        1. Count positive/negative posts in last ALERT_WINDOW_MINUTES
        2. If total posts < ALERT_MIN_POSTS, return None (not enough data)
        3. Calculate ratio = negative_count / positive_count
        4. If ratio > ALERT_NEGATIVE_RATIO_THRESHOLD, trigger alert
        
        Returns:
            dict if alert triggered, None otherwise
        """
        now = datetime.utcnow()
        window_start = now - timedelta(minutes=self.window_minutes)
        
        # Count sentiments in window
        query = (
            select(
                SentimentAnalysis.sentiment_label,
                func.count(SentimentAnalysis.id).label('count')
            )
            .where(SentimentAnalysis.analyzed_at >= window_start)
            .group_by(SentimentAnalysis.sentiment_label)
        )
        
        result = await db.execute(query)
        rows = result.all()
        
        counts = {'positive': 0, 'negative': 0, 'neutral': 0}
        for row in rows:
            label = row.sentiment_label.lower()
            if label in counts:
                counts[label] = row.count
        
        total = sum(counts.values())
        
        # Not enough data
        if total < self.min_posts:
            logger.debug(f"Not enough posts for alert check: {total} < {self.min_posts}")
            return None
        
        # Calculate ratio (avoid division by zero)
        positive_count = max(counts['positive'], 1)
        negative_count = counts['negative']
        ratio = negative_count / positive_count
        
        logger.debug(f"Alert check: ratio={ratio:.2f}, threshold={self.threshold}")
        
        # Check threshold
        if ratio > self.threshold:
            alert_data = {
                "alert_triggered": True,
                "alert_type": "high_negative_ratio",
                "threshold": self.threshold,
                "actual_ratio": round(ratio, 2),
                "window_minutes": self.window_minutes,
                "metrics": {
                    "positive_count": counts['positive'],
                    "negative_count": counts['negative'],
                    "neutral_count": counts['neutral'],
                    "total_count": total
                },
                "window_start": window_start.isoformat(),
                "window_end": now.isoformat(),
                "timestamp": now.isoformat()
            }
            
            logger.warning(f"Alert triggered! {alert_data}")
            return alert_data
        
        return None
    
    async def save_alert(self, db: AsyncSession, alert_data: Dict[str, Any]) -> int:
        """
        Save alert to database
        
        Args:
            db: Database session
            alert_data: Alert information from check_thresholds()
            
        Returns:
            int: Database ID of saved alert
        """
        alert = SentimentAlert(
            alert_type=alert_data.get('alert_type', 'high_negative_ratio'),
            threshold_value=alert_data.get('threshold', 0.0),
            actual_value=alert_data.get('actual_ratio', 0.0),
            window_start=datetime.fromisoformat(alert_data['window_start']),
            window_end=datetime.fromisoformat(alert_data['window_end']),
            post_count=alert_data.get('metrics', {}).get('total_count', 0),
            details=alert_data.get('metrics')
        )
        
        db.add(alert)
        await db.commit()
        await db.refresh(alert)
        
        logger.info(f"Alert saved with ID: {alert.id}")
        return alert.id
    
    async def get_recent_alerts(
        self,
        db: AsyncSession,
        limit: int = 10
    ) -> list:
        """
        Get most recent alerts
        """
        query = (
            select(SentimentAlert)
            .order_by(SentimentAlert.triggered_at.desc())
            .limit(limit)
        )
        
        result = await db.execute(query)
        alerts = result.scalars().all()
        
        return [alert.to_dict() for alert in alerts]
