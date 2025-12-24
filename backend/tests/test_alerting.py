"""
Tests for Alert Service
Tests threshold checking, alert triggering, and alert persistence
"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock


class MockRow:
    """Mock database row"""
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


class MockAlert:
    """Mock alert object"""
    def __init__(self):
        self.id = 1
        self.alert_type = "high_negative_ratio"
        self.threshold_value = 2.0
        self.actual_value = 2.5
        self.window_start = datetime.utcnow() - timedelta(minutes=5)
        self.window_end = datetime.utcnow()
        self.post_count = 50
        self.triggered_at = datetime.utcnow()
        self.details = {"positive_count": 10, "negative_count": 25}
    
    def to_dict(self):
        return {
            "id": self.id,
            "alert_type": self.alert_type,
            "threshold_value": self.threshold_value,
            "actual_value": self.actual_value,
            "window_start": self.window_start.isoformat(),
            "window_end": self.window_end.isoformat(),
            "post_count": self.post_count,
            "details": self.details
        }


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
    return redis


class TestAlertService:
    """Tests for AlertService class"""
    
    def test_alert_service_initialization(self, mock_redis):
        """Test service initializes with correct defaults"""
        from services.alerting import AlertService
        
        service = AlertService(mock_redis)
        
        assert service.redis == mock_redis
        assert service.threshold == 2.0
        assert service.window_minutes == 5
        assert service.min_posts == 10
    
    def test_alert_service_custom_config(self, mock_redis):
        """Test service with custom configuration"""
        from services.alerting import AlertService
        
        service = AlertService(
            mock_redis,
            threshold=3.0,
            window_minutes=10,
            min_posts=20
        )
        
        assert service.threshold == 3.0
        assert service.window_minutes == 10
        assert service.min_posts == 20
    
    @pytest.mark.asyncio
    async def test_check_thresholds_not_enough_data(self, mock_db_session, mock_redis):
        """Test no alert when insufficient data"""
        from services.alerting import AlertService
        
        mock_result = MagicMock()
        mock_result.all.return_value = [
            MockRow(sentiment_label="positive", count=3),
            MockRow(sentiment_label="negative", count=2)
        ]
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        service = AlertService(mock_redis, min_posts=10)
        result = await service.check_thresholds(mock_db_session)
        
        # Total is 5, min_posts is 10, so no alert
        assert result is None
    
    @pytest.mark.asyncio
    async def test_check_thresholds_below_threshold(self, mock_db_session, mock_redis):
        """Test no alert when below threshold"""
        from services.alerting import AlertService
        
        mock_result = MagicMock()
        mock_result.all.return_value = [
            MockRow(sentiment_label="positive", count=30),
            MockRow(sentiment_label="negative", count=10),
            MockRow(sentiment_label="neutral", count=10)
        ]
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        service = AlertService(mock_redis, threshold=2.0, min_posts=10)
        result = await service.check_thresholds(mock_db_session)
        
        # Ratio is 10/30 = 0.33, below threshold of 2.0
        assert result is None
    
    @pytest.mark.asyncio
    async def test_check_thresholds_triggers_alert(self, mock_db_session, mock_redis):
        """Test alert triggers when ratio exceeds threshold"""
        from services.alerting import AlertService
        
        mock_result = MagicMock()
        mock_result.all.return_value = [
            MockRow(sentiment_label="positive", count=10),
            MockRow(sentiment_label="negative", count=30),
            MockRow(sentiment_label="neutral", count=10)
        ]
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        service = AlertService(mock_redis, threshold=2.0, min_posts=10)
        result = await service.check_thresholds(mock_db_session)
        
        # Ratio is 30/10 = 3.0, above threshold of 2.0
        assert result is not None
        assert result["alert_triggered"] is True
        assert result["alert_type"] == "high_negative_ratio"
        assert result["actual_ratio"] == 3.0
    
    @pytest.mark.asyncio
    async def test_check_thresholds_zero_positive(self, mock_db_session, mock_redis):
        """Test handles zero positive count gracefully"""
        from services.alerting import AlertService
        
        mock_result = MagicMock()
        mock_result.all.return_value = [
            MockRow(sentiment_label="positive", count=0),
            MockRow(sentiment_label="negative", count=20),
            MockRow(sentiment_label="neutral", count=10)
        ]
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        service = AlertService(mock_redis, threshold=2.0, min_posts=10)
        result = await service.check_thresholds(mock_db_session)
        
        # Should use max(0, 1) = 1 for division, so ratio = 20/1 = 20.0
        assert result is not None
        assert result["actual_ratio"] == 20.0
    
    @pytest.mark.asyncio
    async def test_save_alert(self, mock_db_session, mock_redis):
        """Test alert is saved to database"""
        from services.alerting import AlertService
        
        alert_data = {
            "alert_type": "high_negative_ratio",
            "threshold": 2.0,
            "actual_ratio": 3.0,
            "window_start": datetime.utcnow().isoformat(),
            "window_end": datetime.utcnow().isoformat(),
            "metrics": {
                "positive_count": 10,
                "negative_count": 30,
                "total_count": 50
            }
        }
        
        mock_alert = MagicMock()
        mock_alert.id = 1
        mock_db_session.refresh = AsyncMock()
        
        with patch('services.alerting.SentimentAlert') as MockAlertModel:
            mock_instance = MagicMock()
            mock_instance.id = 1
            MockAlertModel.return_value = mock_instance
            
            service = AlertService(mock_redis)
            result = await service.save_alert(mock_db_session, alert_data)
            
            assert mock_db_session.add.called
            assert mock_db_session.commit.called
    
    @pytest.mark.asyncio
    async def test_get_recent_alerts(self, mock_db_session, mock_redis):
        """Test retrieval of recent alerts"""
        from services.alerting import AlertService
        
        mock_alert = MockAlert()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_alert]
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        service = AlertService(mock_redis)
        result = await service.get_recent_alerts(mock_db_session, limit=10)
        
        assert len(result) == 1
        assert result[0]["alert_type"] == "high_negative_ratio"
    
    @pytest.mark.asyncio
    async def test_get_recent_alerts_empty(self, mock_db_session, mock_redis):
        """Test empty alerts list"""
        from services.alerting import AlertService
        
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db_session.execute = AsyncMock(return_value=mock_result)
        
        service = AlertService(mock_redis)
        result = await service.get_recent_alerts(mock_db_session, limit=10)
        
        assert result == []


class TestAlertCalculations:
    """Test alert calculation logic"""
    
    def test_ratio_calculation_normal(self):
        """Test ratio calculation with normal values"""
        positive_count = 20
        negative_count = 40
        
        ratio = negative_count / max(positive_count, 1)
        
        assert ratio == 2.0
    
    def test_ratio_calculation_zero_positive(self):
        """Test ratio calculation with zero positive"""
        positive_count = 0
        negative_count = 40
        
        ratio = negative_count / max(positive_count, 1)
        
        assert ratio == 40.0
    
    def test_threshold_check_above(self):
        """Test threshold check when above"""
        threshold = 2.0
        ratio = 3.0
        
        should_alert = ratio > threshold
        
        assert should_alert is True
    
    def test_threshold_check_below(self):
        """Test threshold check when below"""
        threshold = 2.0
        ratio = 1.5
        
        should_alert = ratio > threshold
        
        assert should_alert is False
    
    def test_min_posts_check(self):
        """Test minimum posts requirement"""
        min_posts = 10
        
        assert 15 >= min_posts  # Should check
        assert 5 < min_posts    # Should not check


class TestAlertDataStructure:
    """Test alert data structure and formatting"""
    
    def test_alert_data_structure(self):
        """Test alert data has required fields"""
        alert_data = {
            "alert_triggered": True,
            "alert_type": "high_negative_ratio",
            "threshold": 2.0,
            "actual_ratio": 2.5,
            "window_minutes": 5,
            "metrics": {
                "positive_count": 10,
                "negative_count": 25,
                "neutral_count": 15,
                "total_count": 50
            },
            "window_start": datetime.utcnow().isoformat(),
            "window_end": datetime.utcnow().isoformat(),
            "timestamp": datetime.utcnow().isoformat()
        }
        
        required_keys = ["alert_triggered", "alert_type", "threshold", "actual_ratio", "metrics"]
        for key in required_keys:
            assert key in alert_data
    
    def test_alert_to_dict(self):
        """Test alert serialization"""
        alert = MockAlert()
        alert_dict = alert.to_dict()
        
        assert "id" in alert_dict
        assert "alert_type" in alert_dict
        assert "threshold_value" in alert_dict
        assert "actual_value" in alert_dict


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
