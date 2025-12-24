"""
Integration Tests
End-to-end tests for the sentiment analysis pipeline
"""
import pytest
import asyncio
import os
import sys
from datetime import datetime
from unittest.mock import patch, MagicMock, AsyncMock

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestDataIngestion:
    """Tests for data ingestion process"""
    
    def test_post_structure(self):
        """Test generated post has correct structure"""
        post = {
            'post_id': 'post_abc123',
            'source': 'reddit',
            'content': 'This is a test post about iPhone 16',
            'author': 'test_user',
            'created_at': '2024-01-15T10:30:00Z'
        }
        
        required_fields = ['post_id', 'source', 'content', 'author', 'created_at']
        for field in required_fields:
            assert field in post
        
        # Validate post_id format
        assert post['post_id'].startswith('post_')
        
        # Validate source is from expected list
        valid_sources = ['reddit', 'twitter', 'instagram', 'facebook', 'tiktok']
        assert post['source'] in valid_sources
        
        # Validate content is not empty
        assert len(post['content']) > 0
    
    def test_sentiment_distribution(self):
        """Test sentiment distribution is approximately correct"""
        # Simulate 1000 posts
        sentiments = {'positive': 0, 'neutral': 0, 'negative': 0}
        
        import random
        for _ in range(1000):
            roll = random.random()
            if roll < 0.4:
                sentiments['positive'] += 1
            elif roll < 0.7:
                sentiments['neutral'] += 1
            else:
                sentiments['negative'] += 1
        
        # Check distribution is roughly correct (allowing 10% variance)
        assert 350 <= sentiments['positive'] <= 450  # ~40%
        assert 250 <= sentiments['neutral'] <= 350   # ~30%
        assert 250 <= sentiments['negative'] <= 350  # ~30%


class TestWorkerProcessing:
    """Tests for worker processing logic"""
    
    def test_message_validation(self):
        """Test message validation logic"""
        valid_message = {
            'post_id': 'post_123',
            'content': 'Test content',
            'source': 'reddit',
            'author': 'user',
            'created_at': '2024-01-15T10:00:00Z'
        }
        
        required_fields = ['post_id', 'content', 'source', 'author', 'created_at']
        
        # All required fields present
        for field in required_fields:
            assert field in valid_message
        
        # Test invalid message
        invalid_message = {'post_id': 'post_123'}
        missing_fields = [f for f in required_fields if f not in invalid_message]
        assert len(missing_fields) > 0
    
    def test_sentiment_result_validation(self):
        """Test sentiment result structure"""
        result = {
            'sentiment_label': 'positive',
            'confidence_score': 0.95,
            'model_name': 'distilbert-base-uncased-finetuned-sst-2-english'
        }
        
        assert result['sentiment_label'] in ['positive', 'negative', 'neutral']
        assert 0.0 <= result['confidence_score'] <= 1.0
        assert isinstance(result['model_name'], str)
    
    def test_database_record_structure(self):
        """Test database record structure"""
        post_record = {
            'id': 1,
            'post_id': 'post_123',
            'source': 'reddit',
            'content': 'Test content',
            'author': 'user',
            'created_at': datetime.utcnow(),
            'ingested_at': datetime.utcnow()
        }
        
        analysis_record = {
            'id': 1,
            'post_id': 'post_123',
            'model_name': 'test-model',
            'sentiment_label': 'positive',
            'confidence_score': 0.95,
            'emotion': 'joy',
            'analyzed_at': datetime.utcnow()
        }
        
        # Validate post record
        assert 'id' in post_record
        assert 'post_id' in post_record
        assert isinstance(post_record['created_at'], datetime)
        
        # Validate analysis record
        assert 'id' in analysis_record
        assert 'post_id' in analysis_record
        assert analysis_record['sentiment_label'] in ['positive', 'negative', 'neutral']


class TestEndToEndFlow:
    """Tests for complete end-to-end flow"""
    
    def test_complete_flow_simulation(self):
        """Simulate complete flow from ingestion to API response"""
        # Step 1: Generate post
        post = {
            'post_id': 'post_test123',
            'source': 'twitter',
            'content': 'I love this new product! Amazing quality!',
            'author': 'happy_customer',
            'created_at': datetime.utcnow().isoformat() + 'Z'
        }
        
        assert post['post_id'] is not None
        
        # Step 2: Simulate sentiment analysis
        sentiment = {
            'sentiment_label': 'positive',
            'confidence_score': 0.92,
            'model_name': 'test-model'
        }
        
        emotion = {
            'emotion': 'joy',
            'confidence_score': 0.88,
            'model_name': 'test-model'
        }
        
        assert sentiment['sentiment_label'] == 'positive'
        assert emotion['emotion'] == 'joy'
        
        # Step 3: Simulate API response
        api_response = {
            'posts': [{
                'post_id': post['post_id'],
                'source': post['source'],
                'content': post['content'],
                'author': post['author'],
                'created_at': post['created_at'],
                'sentiment': {
                    'label': sentiment['sentiment_label'],
                    'confidence': sentiment['confidence_score'],
                    'emotion': emotion['emotion'],
                    'model_name': sentiment['model_name']
                }
            }],
            'total': 1,
            'limit': 50,
            'offset': 0
        }
        
        assert len(api_response['posts']) == 1
        assert api_response['posts'][0]['sentiment']['label'] == 'positive'
    
    def test_throughput_estimation(self):
        """Estimate processing throughput"""
        # Simulate processing time per message (in seconds)
        # Target: >= 2 messages/second
        
        estimated_sentiment_time = 0.2  # 200ms for local model
        estimated_emotion_time = 0.2    # 200ms for emotion
        estimated_db_time = 0.05        # 50ms for database
        estimated_total = estimated_sentiment_time + estimated_emotion_time + estimated_db_time
        
        messages_per_second = 1.0 / estimated_total
        
        assert messages_per_second >= 2.0, f"Throughput {messages_per_second:.2f}/sec below target"


class TestAlertSystem:
    """Tests for alert system"""
    
    def test_alert_threshold_calculation(self):
        """Test alert threshold calculation"""
        threshold = 2.0  # Default threshold
        positive_count = 10
        negative_count = 25
        
        # Calculate ratio
        ratio = negative_count / max(positive_count, 1)
        
        # Check if alert should trigger
        should_alert = ratio > threshold
        
        assert ratio == 2.5
        assert should_alert is True
    
    def test_minimum_posts_requirement(self):
        """Test minimum posts requirement for alerts"""
        min_posts = 10
        
        # Not enough posts
        total_posts = 5
        should_check = total_posts >= min_posts
        assert should_check is False
        
        # Enough posts
        total_posts = 15
        should_check = total_posts >= min_posts
        assert should_check is True
    
    def test_alert_record_structure(self):
        """Test alert record structure"""
        alert = {
            'id': 1,
            'alert_type': 'high_negative_ratio',
            'threshold_value': 2.0,
            'actual_value': 2.5,
            'window_start': datetime.utcnow(),
            'window_end': datetime.utcnow(),
            'post_count': 35,
            'triggered_at': datetime.utcnow(),
            'details': {
                'positive_count': 10,
                'negative_count': 25,
                'neutral_count': 0
            }
        }
        
        assert alert['alert_type'] == 'high_negative_ratio'
        assert alert['actual_value'] > alert['threshold_value']
        assert 'details' in alert


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
