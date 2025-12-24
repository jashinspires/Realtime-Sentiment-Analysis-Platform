"""
Data Ingester Service
Generates and publishes realistic social media posts to Redis Stream
"""
import asyncio
import logging
import os
import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

import redis.asyncio as redis

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class DataIngester:
    """
    Publishes simulated social media posts to Redis Stream
    """
    
    POSITIVE_TEMPLATES = [
        "I absolutely love {product}! Best purchase ever! 🎉",
        "This is amazing! {product} exceeded all my expectations!",
        "{product} is incredible, highly recommend to everyone!",
        "So happy with my new {product}! Worth every penny! ❤️",
        "Just got {product} and I'm blown away by the quality!",
        "Can't stop using {product}! It's a game changer!",
        "Five stars for {product}! Absolutely fantastic experience!",
        "{product} made my day so much better! Thank you!",
        "Everyone should try {product}! You won't regret it!",
        "Best decision I made was getting {product}! So good!"
    ]
    
    NEGATIVE_TEMPLATES = [
        "Very disappointed with {product}. Total waste of money.",
        "Terrible experience with {product}. Would not recommend.",
        "{product} is awful. Completely regret this purchase.",
        "Stay away from {product}! Worst product I've ever used.",
        "Can't believe how bad {product} is. Returning it ASAP.",
        "{product} broke after one day. Unacceptable quality!",
        "Frustrated with {product}. Customer service is no help.",
        "Don't buy {product}! It's a complete scam!",
        "{product} is overpriced garbage. Very unhappy. 😤",
        "Horrible! {product} didn't work at all. Want my money back!"
    ]
    
    NEUTRAL_TEMPLATES = [
        "Just received {product} today. Will test it out.",
        "Using {product} for the first time. Here's my experience.",
        "Ordered {product} last week. Arrived yesterday.",
        "Trying out {product}. Not sure what to think yet.",
        "{product} seems okay. Nothing special so far.",
        "Here's my unboxing of {product}. First impressions inside.",
        "Day 1 with {product}. Will update with more thoughts.",
        "Got {product} as a gift. Testing it now.",
        "Comparing {product} to other options in the market.",
        "Setting up my new {product}. Will share results later."
    ]
    
    PRODUCTS = [
        "iPhone 16", "Tesla Model 3", "ChatGPT Plus", "Netflix",
        "Amazon Prime", "Spotify Premium", "MacBook Pro", "PlayStation 5",
        "Nintendo Switch", "AirPods Pro", "Samsung Galaxy", "Google Pixel",
        "Xbox Series X", "Disney+", "YouTube Premium", "Microsoft 365",
        "Adobe Creative Cloud", "Notion", "Slack", "Zoom"
    ]
    
    SOURCES = ["reddit", "twitter", "instagram", "facebook", "tiktok"]
    
    USERNAMES = [
        "tech_enthusiast", "daily_reviewer", "gadget_guru", "product_fan",
        "honest_feedback", "user_{n}", "reviewer_{n}", "consumer_{n}",
        "happy_customer", "angry_buyer", "neutral_observer", "just_browsing"
    ]
    
    def __init__(
        self,
        redis_client: redis.Redis,
        stream_name: str,
        posts_per_minute: int = 60
    ):
        """Initialize with Redis client, stream name, and publication rate."""
        self.redis = redis_client
        self.stream_name = stream_name
        self.posts_per_minute = posts_per_minute
        self.interval = 60.0 / posts_per_minute
        
        self.stats = {
            'published': 0,
            'failed': 0,
            'start_time': None
        }
        
        logger.info(f"Ingester initialized: stream={stream_name}, rate={posts_per_minute}/min")
    
    def generate_post(self) -> Dict[str, Any]:
        """
        Generate a synthetic post. Distribution: ~40% positive, ~30% neutral, ~30% negative.
        """
        sentiment_roll = random.random()
        if sentiment_roll < 0.4:
            template = random.choice(self.POSITIVE_TEMPLATES)
        elif sentiment_roll < 0.7:
            template = random.choice(self.NEUTRAL_TEMPLATES)
        else:
            template = random.choice(self.NEGATIVE_TEMPLATES)
        
        product = random.choice(self.PRODUCTS)
        content = template.format(product=product)
        
        post_id = f"post_{uuid.uuid4().hex[:12]}"
        source = random.choice(self.SOURCES)
        
        username = random.choice(self.USERNAMES)
        if "{n}" in username:
            username = username.format(n=random.randint(1000, 9999))
        
        time_offset = random.randint(0, 3600)
        created_at = datetime.utcnow() - timedelta(seconds=time_offset)
        
        return {
            'post_id': post_id,
            'source': source,
            'content': content,
            'author': username,
            'created_at': created_at.isoformat() + 'Z'
        }
    
    async def publish_post(self, post_data: Dict[str, Any]) -> bool:
        """Publish a post to Redis Stream. Returns True on success."""
        try:
            message_id = await self.redis.xadd(
                self.stream_name,
                post_data,
                maxlen=10000  # Keep last 10000 messages
            )
            
            logger.debug(f"Published post {post_data['post_id']} with message_id {message_id}")
            return True
            
        except redis.ConnectionError as e:
            logger.error(f"Redis connection error: {e}")
            return False
        except Exception as e:
            logger.error(f"Failed to publish post: {e}")
            return False
    
    async def start(self, duration_seconds: Optional[int] = None):
        """Generate and publish posts continuously. Runs until duration elapsed or cancelled."""
        logger.info(f"Starting ingester (duration={duration_seconds}s)")
        
        self.stats['start_time'] = datetime.utcnow()
        start_time = datetime.utcnow()
        
        try:
            while True:
                if duration_seconds:
                    elapsed = (datetime.utcnow() - start_time).total_seconds()
                    if elapsed >= duration_seconds:
                        logger.info(f"Duration reached ({duration_seconds}s)")
                        break
                
                post = self.generate_post()
                success = await self.publish_post(post)
                
                if success:
                    self.stats['published'] += 1
                    
                    if self.stats['published'] % 10 == 0:
                        elapsed = (datetime.utcnow() - self.stats['start_time']).total_seconds()
                        rate = self.stats['published'] / elapsed * 60 if elapsed > 0 else 0
                        logger.info(f"Published {self.stats['published']} posts ({rate:.1f}/min)")
                else:
                    self.stats['failed'] += 1
                
                await asyncio.sleep(self.interval)
                
        except asyncio.CancelledError:
            logger.info("Ingester cancelled")
        except KeyboardInterrupt:
            logger.info("Ingester stopped by user")
        
        elapsed = (datetime.utcnow() - self.stats['start_time']).total_seconds()
        logger.info(f"Ingester stopped. Published: {self.stats['published']}, Failed: {self.stats['failed']}, Duration: {elapsed:.1f}s")


async def main():
    """Entry point: connect to Redis and start generating posts."""
    redis_host = os.getenv("REDIS_HOST", "redis")
    redis_port = int(os.getenv("REDIS_PORT", "6379"))
    stream_name = os.getenv("REDIS_STREAM_NAME", "social_posts_stream")
    posts_per_minute = int(os.getenv("POSTS_PER_MINUTE", "60"))
    
    logger.info(f"Connecting to Redis at {redis_host}:{redis_port}")

    redis_client = redis.Redis(
        host=redis_host,
        port=redis_port,
        decode_responses=True
    )

    for i in range(30):
        try:
            await redis_client.ping()
            logger.info("Redis connection established")
            break
        except Exception:
            logger.info(f"Waiting for Redis... ({i+1}/30)")
            await asyncio.sleep(2)
    else:
        logger.error("Failed to connect to Redis")
        return

    ingester = DataIngester(
        redis_client=redis_client,
        stream_name=stream_name,
        posts_per_minute=posts_per_minute
    )
    
    try:
        await ingester.start()
    finally:
        await redis_client.close()


if __name__ == "__main__":
    asyncio.run(main())
