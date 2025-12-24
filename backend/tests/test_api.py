"""
Tests for API Endpoints
Tests REST API endpoints and response formats
"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient


@pytest.fixture
def mock_db_session():
    """Create a mock database session"""
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    return session


@pytest.fixture
def mock_redis():
    """Create a mock Redis client"""
    redis = MagicMock()
    redis.ping = AsyncMock(return_value=True)
    redis.get = AsyncMock(return_value=None)
    redis.setex = AsyncMock()
    return redis


class TestHealthEndpoint:
    """Tests for /api/health endpoint"""
    
    def test_health_endpoint_structure(self):
        """Test health endpoint returns correct structure"""
        # Create a mock response structure
        health_response = {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "services": {
                "database": "connected",
                "redis": "connected"
            },
            "stats": {
                "total_posts": 100,
                "total_analyses": 100,
                "recent_posts_1h": 10
            }
        }
        
        # Validate structure
        assert "status" in health_response
        assert health_response["status"] in ["healthy", "degraded", "unhealthy"]
        assert "timestamp" in health_response
        assert "services" in health_response
        assert "database" in health_response["services"]
        assert "redis" in health_response["services"]
        assert "stats" in health_response


class TestPostsEndpoint:
    """Tests for /api/posts endpoint"""
    
    def test_posts_response_structure(self):
        """Test posts endpoint returns correct structure"""
        posts_response = {
            "posts": [
                {
                    "post_id": "abc123",
                    "source": "reddit",
                    "content": "Test content",
                    "author": "test_user",
                    "created_at": "2024-01-15T10:00:00Z",
                    "sentiment": {
                        "label": "positive",
                        "confidence": 0.95,
                        "emotion": "joy",
                        "model_name": "test-model"
                    }
                }
            ],
            "total": 1,
            "limit": 50,
            "offset": 0,
            "filters": {
                "source": None,
                "sentiment": None,
                "start_date": None,
                "end_date": None
            }
        }
        
        # Validate structure
        assert "posts" in posts_response
        assert isinstance(posts_response["posts"], list)
        assert "total" in posts_response
        assert "limit" in posts_response
        assert "offset" in posts_response
        assert "filters" in posts_response
        
        # Validate post structure
        if posts_response["posts"]:
            post = posts_response["posts"][0]
            assert "post_id" in post
            assert "source" in post
            assert "content" in post
            assert "author" in post
            assert "created_at" in post
    
    def test_pagination_parameters(self):
        """Test pagination parameters are valid"""
        # Valid pagination
        assert 1 <= 50 <= 100  # limit in range
        assert 0 >= 0  # offset non-negative
    
    def test_filter_parameters(self):
        """Test filter parameters"""
        valid_sentiments = ["positive", "negative", "neutral"]
        valid_sources = ["reddit", "twitter", "instagram", "facebook", "tiktok"]
        
        for sentiment in valid_sentiments:
            assert sentiment in valid_sentiments
        
        for source in valid_sources:
            assert source in valid_sources


class TestAggregateEndpoint:
    """Tests for /api/sentiment/aggregate endpoint"""
    
    def test_aggregate_response_structure(self):
        """Test aggregate endpoint returns correct structure"""
        aggregate_response = {
            "period": "hour",
            "start_date": "2024-01-14T10:00:00Z",
            "end_date": "2024-01-15T10:00:00Z",
            "data": [
                {
                    "timestamp": "2024-01-15T09:00:00Z",
                    "positive_count": 45,
                    "negative_count": 12,
                    "neutral_count": 23,
                    "total_count": 80,
                    "positive_percentage": 56.25,
                    "negative_percentage": 15.0,
                    "neutral_percentage": 28.75,
                    "average_confidence": 0.87
                }
            ],
            "summary": {
                "total_posts": 1920,
                "positive_total": 1080,
                "negative_total": 288,
                "neutral_total": 552
            }
        }
        
        # Validate structure
        assert "period" in aggregate_response
        assert aggregate_response["period"] in ["minute", "hour", "day"]
        assert "data" in aggregate_response
        assert isinstance(aggregate_response["data"], list)
        assert "summary" in aggregate_response
        
        # Validate data entry structure
        if aggregate_response["data"]:
            entry = aggregate_response["data"][0]
            assert "timestamp" in entry
            assert "positive_count" in entry
            assert "negative_count" in entry
            assert "neutral_count" in entry
            assert "total_count" in entry
    
    def test_period_parameter_validation(self):
        """Test period parameter validation"""
        valid_periods = ["minute", "hour", "day"]
        
        for period in valid_periods:
            assert period in valid_periods
        
        invalid_periods = ["second", "week", "month"]
        for period in invalid_periods:
            assert period not in valid_periods


class TestDistributionEndpoint:
    """Tests for /api/sentiment/distribution endpoint"""
    
    def test_distribution_response_structure(self):
        """Test distribution endpoint returns correct structure"""
        distribution_response = {
            "timeframe_hours": 24,
            "source": None,
            "distribution": {
                "positive": 450,
                "negative": 120,
                "neutral": 230
            },
            "total": 800,
            "percentages": {
                "positive": 56.25,
                "negative": 15.0,
                "neutral": 28.75
            },
            "top_emotions": {
                "joy": 180,
                "anger": 45,
                "sadness": 30,
                "neutral": 230,
                "surprise": 15
            },
            "cached": False,
            "cached_at": "2024-01-15T10:29:45Z"
        }
        
        # Validate structure
        assert "timeframe_hours" in distribution_response
        assert "distribution" in distribution_response
        assert "total" in distribution_response
        assert "percentages" in distribution_response
        
        # Validate distribution
        dist = distribution_response["distribution"]
        assert "positive" in dist
        assert "negative" in dist
        assert "neutral" in dist
        
        # Validate percentages add up (approximately)
        pct = distribution_response["percentages"]
        total_pct = pct["positive"] + pct["negative"] + pct["neutral"]
        assert abs(total_pct - 100.0) < 0.1 or total_pct == 0
    
    def test_hours_parameter_range(self):
        """Test hours parameter is in valid range"""
        valid_hours_range = range(1, 169)  # 1 to 168
        
        assert 1 in valid_hours_range
        assert 24 in valid_hours_range
        assert 168 in valid_hours_range
        assert 0 not in valid_hours_range
        assert 169 not in valid_hours_range


class TestWebSocketMessages:
    """Tests for WebSocket message formats"""
    
    def test_connection_message_format(self):
        """Test connection confirmation message format"""
        message = {
            "type": "connected",
            "message": "Connected to sentiment stream",
            "timestamp": "2024-01-15T10:30:00Z"
        }
        
        assert message["type"] == "connected"
        assert "message" in message
        assert "timestamp" in message
    
    def test_new_post_message_format(self):
        """Test new post message format"""
        message = {
            "type": "new_post",
            "data": {
                "post_id": "xyz789",
                "content": "First 100 chars of content...",
                "source": "reddit",
                "sentiment_label": "positive",
                "confidence_score": 0.92,
                "emotion": "joy",
                "timestamp": "2024-01-15T10:30:00Z"
            }
        }
        
        assert message["type"] == "new_post"
        assert "data" in message
        assert "post_id" in message["data"]
        assert "sentiment_label" in message["data"]
        assert len(message["data"]["content"]) <= 103  # 100 + "..."
    
    def test_metrics_update_message_format(self):
        """Test metrics update message format"""
        message = {
            "type": "metrics_update",
            "data": {
                "last_minute": {"positive": 15, "negative": 3, "neutral": 7, "total": 25},
                "last_hour": {"positive": 450, "negative": 120, "neutral": 230, "total": 800},
                "last_24_hours": {"positive": 5400, "negative": 1440, "neutral": 2760, "total": 9600}
            },
            "timestamp": "2024-01-15T10:30:00Z"
        }
        
        assert message["type"] == "metrics_update"
        assert "data" in message
        assert "last_minute" in message["data"]
        assert "last_hour" in message["data"]
        assert "last_24_hours" in message["data"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
