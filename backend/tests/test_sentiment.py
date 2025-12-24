"""
Tests for Sentiment Analyzer
Tests local model sentiment analysis and emotion detection
"""
import pytest
import asyncio
from unittest.mock import patch, MagicMock


# Test data with expected sentiments
POSITIVE_TEST_CASES = [
    ("I absolutely love this product! Best purchase ever!", "positive"),
    ("This is amazing! Exceeded all my expectations!", "positive"),
    ("So happy with my purchase! Highly recommend!", "positive"),
    ("Fantastic quality and great customer service!", "positive"),
    ("Five stars! Will definitely buy again!", "positive"),
]

NEGATIVE_TEST_CASES = [
    ("Terrible experience. Would not recommend.", "negative"),
    ("Very disappointed with this product. Total waste of money.", "negative"),
    ("Awful quality. Broke after one day.", "negative"),
    ("Do not buy this! Complete scam!", "negative"),
    ("Worst purchase I've ever made. Returning immediately.", "negative"),
]

NEUTRAL_TEST_CASES = [
    ("Just received the package today.", "neutral"),
    ("Product arrived as described.", "neutral"),
    ("Using this for the first time.", "neutral"),
    ("Here's my unboxing video.", "neutral"),
    ("Ordered this last week.", "neutral"),
]

EMOTION_TEST_CASES = [
    ("I'm so happy and excited about this!", "joy"),
    ("This makes me so angry and frustrated!", "anger"),
    ("I feel really sad and disappointed.", "sadness"),
    ("I'm scared and worried about this.", "fear"),
    ("Wow, this is so surprising and unexpected!", "surprise"),
]


class TestSentimentAnalyzer:
    """Tests for sentiment analysis functionality"""
    
    @pytest.fixture
    def analyzer(self):
        """Create a sentiment analyzer instance"""
        # Import here to avoid initialization during test collection
        import sys
        import os
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from services.sentiment_analyzer import SentimentAnalyzer
        return SentimentAnalyzer(model_type='local')
    
    @pytest.mark.asyncio
    async def test_analyzer_initialization(self, analyzer):
        """Test analyzer can be initialized"""
        assert analyzer is not None
        assert analyzer.model_type == 'local'
    
    @pytest.mark.asyncio
    async def test_sentiment_returns_correct_structure(self, analyzer):
        """Test sentiment analysis returns correct structure"""
        result = await analyzer.analyze_sentiment("This is a test message")
        
        assert 'sentiment_label' in result
        assert 'confidence_score' in result
        assert 'model_name' in result
        
        assert result['sentiment_label'] in ['positive', 'negative', 'neutral']
        assert 0.0 <= result['confidence_score'] <= 1.0
        assert isinstance(result['model_name'], str)
    
    @pytest.mark.asyncio
    async def test_positive_sentiment_detection(self, analyzer):
        """Test positive sentiment detection accuracy"""
        correct = 0
        for text, expected in POSITIVE_TEST_CASES:
            result = await analyzer.analyze_sentiment(text)
            if result['sentiment_label'] == expected:
                correct += 1
        
        accuracy = correct / len(POSITIVE_TEST_CASES)
        assert accuracy >= 0.6, f"Positive detection accuracy {accuracy:.2%} below threshold"
    
    @pytest.mark.asyncio
    async def test_negative_sentiment_detection(self, analyzer):
        """Test negative sentiment detection accuracy"""
        correct = 0
        for text, expected in NEGATIVE_TEST_CASES:
            result = await analyzer.analyze_sentiment(text)
            if result['sentiment_label'] == expected:
                correct += 1
        
        accuracy = correct / len(NEGATIVE_TEST_CASES)
        assert accuracy >= 0.6, f"Negative detection accuracy {accuracy:.2%} below threshold"
    
    @pytest.mark.asyncio
    async def test_empty_text_handling(self, analyzer):
        """Test handling of empty text"""
        result = await analyzer.analyze_sentiment("")
        assert result['sentiment_label'] == 'neutral'
        assert result['confidence_score'] == 0.5
    
    @pytest.mark.asyncio
    async def test_none_text_handling(self, analyzer):
        """Test handling of None text"""
        result = await analyzer.analyze_sentiment(None)
        assert result['sentiment_label'] == 'neutral'
    
    @pytest.mark.asyncio
    async def test_long_text_handling(self, analyzer):
        """Test handling of very long text"""
        long_text = "This is a great product! " * 100
        result = await analyzer.analyze_sentiment(long_text)
        
        assert 'sentiment_label' in result
        assert result['sentiment_label'] in ['positive', 'negative', 'neutral']
    
    @pytest.mark.asyncio
    async def test_batch_analyze(self, analyzer):
        """Test batch analysis of multiple texts"""
        texts = [case[0] for case in POSITIVE_TEST_CASES[:3]]
        results = await analyzer.batch_analyze(texts)
        
        assert len(results) == len(texts)
        for result in results:
            assert 'sentiment_label' in result
            assert 'confidence_score' in result
    
    @pytest.mark.asyncio
    async def test_batch_analyze_empty_list(self, analyzer):
        """Test batch analysis with empty list"""
        results = await analyzer.batch_analyze([])
        assert results == []


class TestEmotionDetection:
    """Tests for emotion detection functionality"""
    
    @pytest.fixture
    def analyzer(self):
        """Create a sentiment analyzer instance"""
        import sys
        import os
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from services.sentiment_analyzer import SentimentAnalyzer
        return SentimentAnalyzer(model_type='local')
    
    @pytest.mark.asyncio
    async def test_emotion_returns_correct_structure(self, analyzer):
        """Test emotion detection returns correct structure"""
        result = await analyzer.analyze_emotion("I'm so happy today!")
        
        assert 'emotion' in result
        assert 'confidence_score' in result
        assert 'model_name' in result
        
        valid_emotions = ['joy', 'sadness', 'anger', 'fear', 'surprise', 'neutral', 'disgust', 'love']
        assert result['emotion'] in valid_emotions
        assert 0.0 <= result['confidence_score'] <= 1.0
    
    @pytest.mark.asyncio
    async def test_empty_text_raises_error(self, analyzer):
        """Test that empty text raises ValueError"""
        with pytest.raises(ValueError):
            await analyzer.analyze_emotion("")
    
    @pytest.mark.asyncio
    async def test_short_text_returns_neutral(self, analyzer):
        """Test that very short text returns neutral"""
        result = await analyzer.analyze_emotion("Hi")
        assert result['emotion'] == 'neutral'


class TestExternalAnalyzer:
    """Tests for external LLM analyzer"""
    
    @pytest.fixture
    def external_analyzer(self):
        """Create an external analyzer instance"""
        import sys
        import os
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from services.sentiment_analyzer import SentimentAnalyzer
        return SentimentAnalyzer(model_type='external')
    
    @pytest.mark.asyncio
    async def test_external_analyzer_initialization(self, external_analyzer):
        """Test external analyzer can be initialized"""
        assert external_analyzer is not None
        assert external_analyzer.model_type == 'external'
    
    @pytest.mark.asyncio
    async def test_external_without_api_key(self, external_analyzer):
        """Test external analyzer handles missing API key gracefully"""
        # Without API key, should return neutral
        result = await external_analyzer.analyze_sentiment("Test message")
        assert result['sentiment_label'] == 'neutral'
        assert 'no-api-key' in result['model_name'] or result['model_name'] == 'no-api-key'


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
