"""
Tests for Aggregator Service
Tests data aggregation, caching, and metrics retrieval
"""
import pytest
import json
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock


class MockRow:
    """Mock database row"""
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


@pytest.fixture
def mock_db_session():
    """Create a mock database session"""
    session = MagicMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def mock_redis():
    """Create a mock Redis client"""
    redis = MagicMock()
    redis.ping = AsyncMock(return_value=True)
    redis.get = AsyncMock(return_value=None)
    redis.setex = AsyncMock()
    return redis


class TestAggregatorService:
    """Tests for AggregatorService class"""
    
    def test_aggregator_initialization(self, mock_redis):
        """Test service can be initialized"""
        from services.aggregator import AggregatorService
        
        aggregator = AggregatorService(mock_redis)
        
        assert aggregator.redis == mock_redis
        assert aggregator.cache_prefix == "sentiment_cache"
        assert aggregator.cache_ttl == 60
    
    def test_aggregator_custom_prefix(self, mock_redis):
        """Test service with custom cache prefix"""
        from services.aggregator import AggregatorService
        
        aggregator = AggregatorService(mock_redis, cache_prefix="custom_prefix")
        
        assert aggregator.cache_prefix == "custom_prefix"
    
    @pytest.mark.asyncio
    async def test_get_distribution_cache_hit(self, mock_db_session, mock_redis):
        """Test distribution returns cached result"""
        from services.aggregator import AggregatorService
        
        cached_data = {
            "timeframe_hours": 24,
            "distribution": {"positive": 100, "negative": 50, "neutral": 30},
            "total": 180,
            "percentages": {"positive": 55.56, "negative": 27.78, "neutral": 16.67}
        }
        mock_redis.get = AsyncMock(return_value=json.dumps(cached_data))
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_distribution(mock_db_session, hours=24)
        
        assert result["cached"] is True
        assert result["distribution"]["positive"] == 100
    
    @pytest.mark.asyncio
    async def test_get_distribution_cache_miss(self, mock_db_session, mock_redis):
        """Test distribution calculates from database on cache miss"""
        from services.aggregator import AggregatorService
        
        mock_redis.get = AsyncMock(return_value=None)
        
        # Mock database results - first call is sentiment, second is emotion
        mock_sentiment_result = MagicMock()
        mock_sentiment_result.all.return_value = [
            MockRow(sentiment_label="positive", count=50),
            MockRow(sentiment_label="negative", count=20),
            MockRow(sentiment_label="neutral", count=30)
        ]
        
        mock_emotion_result = MagicMock()
        mock_emotion_result.all.return_value = [
            MockRow(emotion="joy", count=40),
            MockRow(emotion="sadness", count=15),
            MockRow(emotion="neutral", count=25)
        ]
        
        # Return different results for different calls
        mock_db_session.execute = AsyncMock(side_effect=[mock_sentiment_result, mock_emotion_result])
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_distribution(mock_db_session, hours=24)
        
        assert result["cached"] is False
        assert result["timeframe_hours"] == 24
        assert "distribution" in result
    
    @pytest.mark.asyncio
    async def test_get_distribution_with_source_filter(self, mock_db_session, mock_redis):
        """Test distribution with source filter"""
        from services.aggregator import AggregatorService
        
        mock_redis.get = AsyncMock(return_value=None)
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_distribution(mock_db_session, hours=24, source="reddit")
        
        assert result["source"] == "reddit"
    
    @pytest.mark.asyncio
    async def test_get_aggregate_default_params(self, mock_db_session, mock_redis):
        """Test aggregate with default parameters"""
        from services.aggregator import AggregatorService
        
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_aggregate(mock_db_session, period='hour')
        
        assert result["period"] == "hour"
        assert "start_date" in result
        assert "end_date" in result
        assert "data" in result
        assert "summary" in result
    
    @pytest.mark.asyncio
    async def test_get_aggregate_minute_period(self, mock_db_session, mock_redis):
        """Test aggregate with minute granularity"""
        from services.aggregator import AggregatorService
        
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_aggregate(mock_db_session, period='minute')
        
        assert result["period"] == "minute"
    
    @pytest.mark.asyncio
    async def test_get_aggregate_day_period(self, mock_db_session, mock_redis):
        """Test aggregate with day granularity"""
        from services.aggregator import AggregatorService
        
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_aggregate(mock_db_session, period='day')
        
        assert result["period"] == "day"
    
    @pytest.mark.asyncio
    async def test_get_aggregate_with_date_range(self, mock_db_session, mock_redis):
        """Test aggregate with custom date range"""
        from services.aggregator import AggregatorService
        
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        start = datetime.utcnow() - timedelta(days=7)
        end = datetime.utcnow()
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_aggregate(
            mock_db_session, 
            period='hour', 
            start_date=start, 
            end_date=end
        )
        
        assert result["start_date"] == start.isoformat()
        assert result["end_date"] == end.isoformat()
    
    @pytest.mark.asyncio
    async def test_get_aggregate_with_data(self, mock_db_session, mock_redis):
        """Test aggregate processes data rows correctly"""
        from services.aggregator import AggregatorService
        
        timestamp = datetime.utcnow()
        mock_result = MagicMock()
        mock_result.all.return_value = [
            MockRow(timestamp=timestamp, sentiment_label="positive", count=10, avg_confidence=0.9),
            MockRow(timestamp=timestamp, sentiment_label="negative", count=5, avg_confidence=0.8),
        ]
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_aggregate(mock_db_session, period='hour')
        
        assert len(result["data"]) > 0
        assert result["summary"]["total_posts"] > 0
        assert result["summary"]["positive_total"] == 10
        assert result["summary"]["negative_total"] == 5
    
    @pytest.mark.asyncio
    async def test_get_recent_metrics(self, mock_db_session, mock_redis):
        """Test recent metrics retrieval"""
        from services.aggregator import AggregatorService
        
        mock_result = MagicMock()
        mock_result.all.return_value = [
            MockRow(sentiment_label="positive", count=15),
            MockRow(sentiment_label="negative", count=5),
            MockRow(sentiment_label="neutral", count=10)
        ]
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        aggregator = AggregatorService(mock_redis)
        result = await aggregator.get_recent_metrics(mock_db_session)
        
        assert "last_minute" in result
        assert "last_hour" in result
        assert "last_24_hours" in result
    
    @pytest.mark.asyncio
    async def test_cache_failure_graceful(self, mock_db_session, mock_redis):
        """Test graceful handling of cache failures"""
        from services.aggregator import AggregatorService
        
        # Cache read fails
        mock_redis.get = AsyncMock(side_effect=Exception("Redis error"))
        
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        aggregator = AggregatorService(mock_redis)
        # Should not raise, just log warning and proceed
        result = await aggregator.get_distribution(mock_db_session)
        
        assert result is not None
        assert result["cached"] is False


class TestAggregatorHelpers:
    """Test helper functions and calculations"""
    
    def test_percentage_calculation(self):
        """Test percentage calculation logic"""
        distribution = {"positive": 50, "negative": 30, "neutral": 20}
        total = sum(distribution.values())
        
        percentages = {
            key: round((value / total * 100), 2) if total > 0 else 0.0
            for key, value in distribution.items()
        }
        
        assert percentages["positive"] == 50.0
        assert percentages["negative"] == 30.0
        assert percentages["neutral"] == 20.0
    
    def test_percentage_with_zero_total(self):
        """Test percentage calculation with zero total"""
        distribution = {"positive": 0, "negative": 0, "neutral": 0}
        total = sum(distribution.values())
        
        percentages = {
            key: round((value / total * 100), 2) if total > 0 else 0.0
            for key, value in distribution.items()
        }
        
        assert percentages["positive"] == 0.0
        assert percentages["negative"] == 0.0
    
    def test_time_period_mapping(self):
        """Test time period mapping"""
        trunc_map = {
            'minute': 'minute',
            'hour': 'hour',
            'day': 'day'
        }
        
        assert trunc_map.get('minute', 'hour') == 'minute'
        assert trunc_map.get('invalid', 'hour') == 'hour'


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
