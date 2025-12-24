"""
Sentiment and emotion analysis via Hugging Face Transformers or external LLM API.
"""
import os
import asyncio
import logging
from typing import Optional, List, Dict, Any
import httpx

logger = logging.getLogger(__name__)

# Pipelines are initialized once on first use
_sentiment_pipeline = None
_emotion_pipeline = None


def get_sentiment_pipeline():
    """Return cached sentiment pipeline, loading on first call."""
    global _sentiment_pipeline
    if _sentiment_pipeline is None:
        from transformers import pipeline
        model_name = os.getenv("HUGGINGFACE_MODEL", "distilbert-base-uncased-finetuned-sst-2-english")
        logger.info(f"Loading sentiment model: {model_name}")
        _sentiment_pipeline = pipeline(
            "text-classification",
            model=model_name,
            device=-1
        )
    return _sentiment_pipeline


def get_emotion_pipeline():
    """Return cached emotion pipeline, loading on first call."""
    global _emotion_pipeline
    if _emotion_pipeline is None:
        from transformers import pipeline
        model_name = os.getenv("EMOTION_MODEL", "j-hartmann/emotion-english-distilroberta-base")
        logger.info(f"Loading emotion model: {model_name}")
        _emotion_pipeline = pipeline(
            "text-classification",
            model=model_name,
            device=-1,
            top_k=1
        )
    return _emotion_pipeline


class SentimentAnalyzer:
    """Unified interface for sentiment analysis"""
    
    def __init__(self, model_type: str = 'local', model_name: str = None):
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
            self.api_key = os.getenv("EXTERNAL_LLM_API_KEY", "")
            self.provider = os.getenv("EXTERNAL_LLM_PROVIDER", "groq")
            self.external_model = model_name or os.getenv("EXTERNAL_LLM_MODEL", "llama-3.1-8b-instant")
            self.api_urls = {
                "groq": "https://api.groq.com/openai/v1/chat/completions",
                "openai": "https://api.openai.com/v1/chat/completions",
                "anthropic": "https://api.anthropic.com/v1/messages"
            }
    
    def _normalize_sentiment_label(self, label: str) -> str:
        label = label.lower().strip()
        if label in ['positive', 'pos', 'label_1', '1']:
            return 'positive'
        elif label in ['negative', 'neg', 'label_0', '0']:
            return 'negative'
        return 'neutral'
    
    def _normalize_emotion_label(self, label: str) -> str:
        label = label.lower().strip()
        valid_emotions = ['joy', 'sadness', 'anger', 'fear', 'surprise', 'neutral', 'disgust', 'love']
        return label if label in valid_emotions else 'neutral'
    
    async def analyze_sentiment(self, text: str) -> Dict[str, Any]:
        if not text or not text.strip():
            return {
                'sentiment_label': 'neutral',
                'confidence_score': 0.5,
                'model_name': self.sentiment_model_name if self.model_type == 'local' else self.external_model
            }
        
        text = text[:512]
        
        try:
            if self.model_type == 'local':
                return await self._analyze_local(text)
            else:
                return await self._analyze_external(text)
        except Exception as e:
            logger.error(f"Sentiment analysis failed: {e}")
            return {
                'sentiment_label': 'neutral',
                'confidence_score': 0.5,
                'model_name': 'fallback'
            }
    
    async def _analyze_local(self, text: str) -> Dict[str, Any]:
        loop = asyncio.get_event_loop()
        pipeline = get_sentiment_pipeline()
        result = await loop.run_in_executor(None, pipeline, text)
        
        if result and len(result) > 0:
            label = self._normalize_sentiment_label(result[0]['label'])
            score = float(result[0]['score'])
            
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
        if not self.api_key:
            return {
                'sentiment_label': 'neutral',
                'confidence_score': 0.5,
                'model_name': 'no-api-key'
            }
        
        prompt = f"""Analyze the sentiment of the following text and respond with ONLY a JSON object.
Text: "{text}"
Respond with exactly this JSON format:
{{"sentiment": "positive" or "negative" or "neutral", "confidence": 0.0 to 1.0}}"""

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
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
                content = data["choices"][0]["message"]["content"]
                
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
        if not text or not text.strip():
            raise ValueError("Text cannot be empty")
        
        if len(text.strip()) < 10:
            return {
                'emotion': 'neutral',
                'confidence_score': 0.5,
                'model_name': self.emotion_model_name if self.model_type == 'local' else self.external_model
            }
        
        text = text[:512]
        
        try:
            if self.model_type == 'local':
                loop = asyncio.get_event_loop()
                pipeline = get_emotion_pipeline()
                result = await loop.run_in_executor(None, pipeline, text)
                
                if result and len(result) > 0:
                    if isinstance(result[0], list):
                        result = result[0]
                    
                    return {
                        'emotion': self._normalize_emotion_label(result[0]['label']),
                        'confidence_score': min(1.0, max(0.0, float(result[0]['score']))),
                        'model_name': self.emotion_model_name
                    }
            else:
                return {
                    'emotion': 'neutral',
                    'confidence_score': 0.5,
                    'model_name': self.external_model
                }
        except Exception as e:
            logger.error(f"Emotion detection failed: {e}")
        
        return {
            'emotion': 'neutral',
            'confidence_score': 0.5,
            'model_name': 'fallback'
        }
