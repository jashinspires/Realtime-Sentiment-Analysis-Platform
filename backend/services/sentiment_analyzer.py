"""
Sentiment Analysis Service
Unified interface for sentiment analysis using multiple model backends:
- Local: Hugging Face Transformers
- External: Groq/OpenAI/Anthropic LLM APIs
"""
import os
import asyncio
import logging
from typing import Optional, List, Dict, Any
import httpx

logger = logging.getLogger(__name__)

# Lazy loading for transformers to speed up imports
_sentiment_pipeline = None
_emotion_pipeline = None


def get_sentiment_pipeline():
    """Lazy load sentiment analysis pipeline"""
    global _sentiment_pipeline
    if _sentiment_pipeline is None:
        from transformers import pipeline
        model_name = os.getenv("HUGGINGFACE_MODEL", "distilbert-base-uncased-finetuned-sst-2-english")
        logger.info(f"Loading sentiment model: {model_name}")
        _sentiment_pipeline = pipeline(
            "text-classification",
            model=model_name,
            device=-1  # CPU
        )
    return _sentiment_pipeline


def get_emotion_pipeline():
    """Lazy load emotion detection pipeline"""
    global _emotion_pipeline
    if _emotion_pipeline is None:
        from transformers import pipeline
        model_name = os.getenv("EMOTION_MODEL", "j-hartmann/emotion-english-distilroberta-base")
        logger.info(f"Loading emotion model: {model_name}")
        _emotion_pipeline = pipeline(
            "text-classification",
            model=model_name,
            device=-1,  # CPU
            top_k=1
        )
    return _emotion_pipeline


class SentimentAnalyzer:
    """
    Unified interface for sentiment analysis using multiple model backends
    """
    
    def __init__(self, model_type: str = 'local', model_name: str = None):
        """
        Initialize analyzer with specified backend
        
        Args:
            model_type: 'local' for Hugging Face or 'external' for LLM API
            model_name: Specific model to use (uses env var if None)
        """
        self.model_type = model_type
        self.model_name = model_name
        
        if model_type == 'local':
            self.sentiment_model_name = model_name or os.getenv(
                "HUGGINGFACE_MODEL", 
                "distilbert-base-uncased-finetuned-sst-2-english"
            )
            self.emotion_model_name = os.getenv(
                "EMOTION_MODEL",
                "j-hartmann/emotion-english-distilroberta-base"
            )
        else:
            # External LLM configuration
            self.api_key = os.getenv("EXTERNAL_LLM_API_KEY", "")
            self.provider = os.getenv("EXTERNAL_LLM_PROVIDER", "groq")
            self.external_model = model_name or os.getenv("EXTERNAL_LLM_MODEL", "llama-3.1-8b-instant")
            
            # Provider-specific API URLs
            self.api_urls = {
                "groq": "https://api.groq.com/openai/v1/chat/completions",
                "openai": "https://api.openai.com/v1/chat/completions",
                "anthropic": "https://api.anthropic.com/v1/messages"
            }
        
        logger.info(f"Initialized SentimentAnalyzer with model_type={model_type}")
    
    def _normalize_sentiment_label(self, label: str) -> str:
        """Normalize model output to standard labels"""
        label = label.lower().strip()
        
        # Map common variations
        if label in ['positive', 'pos', 'label_1', '1']:
            return 'positive'
        elif label in ['negative', 'neg', 'label_0', '0']:
            return 'negative'
        else:
            return 'neutral'
    
    def _normalize_emotion_label(self, label: str) -> str:
        """Normalize emotion labels"""
        label = label.lower().strip()
        valid_emotions = ['joy', 'sadness', 'anger', 'fear', 'surprise', 'neutral', 'disgust', 'love']
        
        if label in valid_emotions:
            return label
        return 'neutral'
    
    async def analyze_sentiment(self, text: str) -> Dict[str, Any]:
        """
        Analyze sentiment of input text
        
        Args:
            text: Input text to analyze (up to 512 tokens for local model)
            
        Returns:
            dict with structure:
            {
                'sentiment_label': str,  # 'positive', 'negative', or 'neutral'
                'confidence_score': float,  # 0.0 to 1.0
                'model_name': str
            }
        """
        # Handle empty or None text
        if not text or not text.strip():
            return {
                'sentiment_label': 'neutral',
                'confidence_score': 0.5,
                'model_name': self.sentiment_model_name if self.model_type == 'local' else self.external_model
            }
        
        # Truncate very long text
        text = text[:512]
        
        try:
            if self.model_type == 'local':
                return await self._analyze_local(text)
            else:
                return await self._analyze_external(text)
        except Exception as e:
            logger.error(f"Sentiment analysis failed: {e}")
            # Return neutral on error
            return {
                'sentiment_label': 'neutral',
                'confidence_score': 0.5,
                'model_name': 'fallback'
            }
    
    async def _analyze_local(self, text: str) -> Dict[str, Any]:
        """Analyze using local Hugging Face model"""
        # Run in executor to avoid blocking
        loop = asyncio.get_event_loop()
        pipeline = get_sentiment_pipeline()
        
        result = await loop.run_in_executor(None, pipeline, text)
        
        if result and len(result) > 0:
            label = self._normalize_sentiment_label(result[0]['label'])
            score = float(result[0]['score'])
            
            # If model only outputs positive/negative, infer neutral from low confidence
            if score < 0.6 and label != 'neutral':
                label = 'neutral'
                score = 1.0 - score
            
            return {
                'sentiment_label': label,
                'confidence_score': min(1.0, max(0.0, score)),
                'model_name': self.sentiment_model_name
            }
        
        return {
            'sentiment_label': 'neutral',
            'confidence_score': 0.5,
            'model_name': self.sentiment_model_name
        }
    
    async def _analyze_external(self, text: str) -> Dict[str, Any]:
        """Analyze using external LLM API"""
        if not self.api_key:
            logger.warning("No API key configured for external LLM")
            return {
                'sentiment_label': 'neutral',
                'confidence_score': 0.5,
                'model_name': 'no-api-key'
            }
        
        prompt = f"""Analyze the sentiment of the following text and respond with ONLY a JSON object.
Do not include any other text or explanation.

Text: "{text}"

Respond with exactly this JSON format:
{{"sentiment": "positive" or "negative" or "neutral", "confidence": 0.0 to 1.0}}"""

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                if self.provider == "anthropic":
                    response = await client.post(
                        self.api_urls[self.provider],
                        headers={
                            "x-api-key": self.api_key,
                            "anthropic-version": "2023-06-01",
                            "content-type": "application/json"
                        },
                        json={
                            "model": self.external_model,
                            "max_tokens": 100,
                            "messages": [{"role": "user", "content": prompt}]
                        }
                    )
                else:
                    # OpenAI/Groq compatible API
                    response = await client.post(
                        self.api_urls[self.provider],
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json"
                        },
                        json={
                            "model": self.external_model,
                            "messages": [{"role": "user", "content": prompt}],
                            "max_tokens": 100,
                            "temperature": 0.1
                        }
                    )
                
                response.raise_for_status()
                data = response.json()
                
                # Parse response based on provider
                if self.provider == "anthropic":
                    content = data["content"][0]["text"]
                else:
                    content = data["choices"][0]["message"]["content"]
                
                # Parse JSON from response
                import json
                result = json.loads(content.strip())
                
                return {
                    'sentiment_label': self._normalize_sentiment_label(result.get('sentiment', 'neutral')),
                    'confidence_score': min(1.0, max(0.0, float(result.get('confidence', 0.5)))),
                    'model_name': self.external_model
                }
                
        except Exception as e:
            logger.error(f"External API error: {e}")
            return {
                'sentiment_label': 'neutral',
                'confidence_score': 0.5,
                'model_name': f'{self.external_model}-error'
            }
    
    async def analyze_emotion(self, text: str) -> Dict[str, Any]:
        """
        Detect primary emotion in text
        
        Args:
            text: Input text to analyze
            
        Returns:
            dict with structure:
            {
                'emotion': str,  # 'joy', 'sadness', 'anger', 'fear', 'surprise', 'neutral'
                'confidence_score': float,  # 0.0 to 1.0
                'model_name': str
            }
        """
        # Handle empty or None text
        if not text or not text.strip():
            raise ValueError("Text cannot be empty")
        
        # Very short text defaults to neutral
        if len(text.strip()) < 10:
            return {
                'emotion': 'neutral',
                'confidence_score': 0.5,
                'model_name': self.emotion_model_name if self.model_type == 'local' else self.external_model
            }
        
        text = text[:512]
        
        try:
            if self.model_type == 'local':
                return await self._analyze_emotion_local(text)
            else:
                return await self._analyze_emotion_external(text)
        except Exception as e:
            logger.error(f"Emotion detection failed: {e}")
            return {
                'emotion': 'neutral',
                'confidence_score': 0.5,
                'model_name': 'fallback'
            }
    
    async def _analyze_emotion_local(self, text: str) -> Dict[str, Any]:
        """Analyze emotion using local model"""
        loop = asyncio.get_event_loop()
        pipeline = get_emotion_pipeline()
        
        result = await loop.run_in_executor(None, pipeline, text)
        
        if result and len(result) > 0:
            # Handle nested list structure
            if isinstance(result[0], list):
                result = result[0]
            
            emotion = self._normalize_emotion_label(result[0]['label'])
            score = float(result[0]['score'])
            
            return {
                'emotion': emotion,
                'confidence_score': min(1.0, max(0.0, score)),
                'model_name': self.emotion_model_name
            }
        
        return {
            'emotion': 'neutral',
            'confidence_score': 0.5,
            'model_name': self.emotion_model_name
        }
    
    async def _analyze_emotion_external(self, text: str) -> Dict[str, Any]:
        """Analyze emotion using external LLM"""
        if not self.api_key:
            return {
                'emotion': 'neutral',
                'confidence_score': 0.5,
                'model_name': 'no-api-key'
            }
        
        prompt = f"""Analyze the emotion in the following text. Choose exactly one emotion from: joy, sadness, anger, fear, surprise, neutral.

Text: "{text}"

Respond with ONLY a JSON object:
{{"emotion": "one of the emotions listed", "confidence": 0.0 to 1.0}}"""

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                if self.provider == "anthropic":
                    response = await client.post(
                        self.api_urls[self.provider],
                        headers={
                            "x-api-key": self.api_key,
                            "anthropic-version": "2023-06-01",
                            "content-type": "application/json"
                        },
                        json={
                            "model": self.external_model,
                            "max_tokens": 100,
                            "messages": [{"role": "user", "content": prompt}]
                        }
                    )
                else:
                    response = await client.post(
                        self.api_urls[self.provider],
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json"
                        },
                        json={
                            "model": self.external_model,
                            "messages": [{"role": "user", "content": prompt}],
                            "max_tokens": 100,
                            "temperature": 0.1
                        }
                    )
                
                response.raise_for_status()
                data = response.json()
                
                if self.provider == "anthropic":
                    content = data["content"][0]["text"]
                else:
                    content = data["choices"][0]["message"]["content"]
                
                import json
                result = json.loads(content.strip())
                
                return {
                    'emotion': self._normalize_emotion_label(result.get('emotion', 'neutral')),
                    'confidence_score': min(1.0, max(0.0, float(result.get('confidence', 0.5)))),
                    'model_name': self.external_model
                }
                
        except Exception as e:
            logger.error(f"External emotion API error: {e}")
            return {
                'emotion': 'neutral',
                'confidence_score': 0.5,
                'model_name': f'{self.external_model}-error'
            }
    
    async def batch_analyze(self, texts: List[str]) -> List[Dict[str, Any]]:
        """
        Analyze multiple texts efficiently
        
        Args:
            texts: List of text strings
            
        Returns:
            list[dict]: List of sentiment results in same order as input
        """
        if not texts:
            return []
        
        # Use asyncio.gather for concurrent processing
        tasks = [self.analyze_sentiment(text) for text in texts]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle any exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Batch analysis error for text {i}: {result}")
                processed_results.append({
                    'sentiment_label': 'neutral',
                    'confidence_score': 0.5,
                    'model_name': 'error',
                    'error': str(result)
                })
            else:
                processed_results.append(result)
        
        return processed_results
