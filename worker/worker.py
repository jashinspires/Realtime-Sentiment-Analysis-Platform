"""
Sentiment Worker Service
Consumes posts from Redis Stream and processes them through sentiment analysis
"""
import asyncio
import logging
import os
import sys
import socket
from datetime import datetime
from typing import Optional, Dict, Any

import redis.asyncio as redis
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from processor import save_post_and_analysis
from sentiment_analyzer import SentimentAnalyzer

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class SentimentWorker:
    """
    Consumes posts from Redis Stream and processes them through sentiment analysis
    """
    
    def __init__(
        self,
        redis_client: redis.Redis,
        db_session_maker: async_sessionmaker,
        stream_name: str,
        consumer_group: str,
        consumer_name: str = None
    ):
        """Initialize with Redis client, database session factory, and stream config."""
        self.redis = redis_client
        self.db_session_maker = db_session_maker
        self.stream_name = stream_name
        self.consumer_group = consumer_group
        self.consumer_name = consumer_name or f"worker-{socket.gethostname()}-{os.getpid()}"
        
        self.local_analyzer = SentimentAnalyzer(model_type='local')
        self.external_analyzer = SentimentAnalyzer(model_type='external')
        
        self.stats = {
            'processed': 0,
            'errors': 0,
            'start_time': None
        }
        
        logger.info(f"Worker initialized: consumer={self.consumer_name}, group={consumer_group}")
    
    async def setup_consumer_group(self):
        """Create consumer group if it doesn't exist"""
        try:
            await self.redis.xgroup_create(
                self.stream_name,
                self.consumer_group,
                id='0',
                mkstream=True
            )
            logger.info(f"Created consumer group: {self.consumer_group}")
        except redis.ResponseError as e:
            if "BUSYGROUP" in str(e):
                logger.info(f"Consumer group already exists: {self.consumer_group}")
            else:
                raise
    
    async def process_message(self, message_id: str, message_data: Dict[str, Any]) -> bool:
        """Analyze a single post and persist results. Returns True on success."""
        try:
            required_fields = ['post_id', 'content', 'source', 'author', 'created_at']
            for field in required_fields:
                if field not in message_data:
                    logger.warning(f"Invalid message - missing {field}: {message_id}")
                    # ACK malformed messages to prevent infinite retry loops
                    await self.redis.xack(self.stream_name, self.consumer_group, message_id)
                    return False
            
            content = message_data['content']
            
            # Run both analyses concurrently to maximize throughput
            sentiment_result = None
            emotion_result = None
            
            try:
                results = await asyncio.gather(
                    self.local_analyzer.analyze_sentiment(content),
                    self.local_analyzer.analyze_emotion(content),
                    return_exceptions=True
                )

                if isinstance(results[0], Exception):
                    logger.warning(f"Local sentiment failed: {results[0]}")
                    try:
                        sentiment_result = await self.external_analyzer.analyze_sentiment(content)
                    except Exception as e2:
                        logger.error(f"All sentiment analysis failed: {e2}")
                        sentiment_result = {
                            'sentiment_label': 'neutral',
                            'confidence_score': 0.5,
                            'model_name': 'fallback'
                        }
                else:
                    sentiment_result = results[0]

                if isinstance(results[1], Exception):
                    if isinstance(results[1], ValueError):
                        emotion_result = {'emotion': 'neutral', 'confidence_score': 0.5, 'model_name': 'fallback'}
                    else:
                        logger.warning(f"Emotion detection failed: {results[1]}")
                        emotion_result = {'emotion': 'neutral', 'confidence_score': 0.5, 'model_name': 'fallback'}
                else:
                    emotion_result = results[1]
            except Exception as e:
                logger.error(f"Parallel analysis failed: {e}")
                sentiment_result = {'sentiment_label': 'neutral', 'confidence_score': 0.5, 'model_name': 'fallback'}
                emotion_result = {'emotion': 'neutral', 'confidence_score': 0.5, 'model_name': 'fallback'}

            async with self.db_session_maker() as session:
                try:
                    post_id, analysis_id = await save_post_and_analysis(
                        session,
                        message_data,
                        sentiment_result,
                        emotion_result
                    )
                    logger.debug(f"Saved post {post_id}, analysis {analysis_id}")
                except Exception as e:
                    logger.error(f"Database save failed: {e}")
                    # Leave unacknowledged so Redis retries delivery
                    return False

            await self.redis.xack(self.stream_name, self.consumer_group, message_id)
            
            self.stats['processed'] += 1
            
            if self.stats['processed'] % 10 == 0:
                elapsed = (datetime.utcnow() - self.stats['start_time']).total_seconds()
                rate = self.stats['processed'] / elapsed if elapsed > 0 else 0
                logger.info(f"Processed {self.stats['processed']} messages ({rate:.2f}/sec)")
            
            return True
            
        except Exception as e:
            logger.error(f"Error processing message {message_id}: {e}")
            self.stats['errors'] += 1
            return False
    
    async def run(self, batch_size: int = 20, block_ms: int = 5000):
        """Main loop: consume from stream, process, acknowledge. Runs until cancelled."""
        logger.info(f"Starting worker loop: batch_size={batch_size}, block_ms={block_ms}")
        
        await self.setup_consumer_group()
        
        self.stats['start_time'] = datetime.utcnow()
        
        # Recover any pending messages from previous crashes before reading new ones
        await self._process_pending()
        
        while True:
            try:
                messages = await self.redis.xreadgroup(
                    groupname=self.consumer_group,
                    consumername=self.consumer_name,
                    streams={self.stream_name: '>'},
                    count=batch_size,
                    block=block_ms
                )
                
                if not messages:
                    continue
                
                for stream_name, stream_messages in messages:
                    tasks = []
                    for message_id, message_data in stream_messages:
                        tasks.append(self.process_message(message_id, message_data))
                    
                    if tasks:
                        await asyncio.gather(*tasks, return_exceptions=True)
                        
            except asyncio.CancelledError:
                logger.info("Worker loop cancelled")
                break
            except redis.ConnectionError as e:
                logger.error(f"Redis connection error: {e}")
                await asyncio.sleep(5)
            except Exception as e:
                logger.error(f"Worker error: {e}")
                await asyncio.sleep(1)
    
    async def _process_pending(self):
        """Process any pending messages from previous runs"""
        logger.info("Checking for pending messages...")
        
        try:
            pending = await self.redis.xpending(
                self.stream_name,
                self.consumer_group
            )
            
            if pending and pending['pending'] > 0:
                logger.info(f"Found {pending['pending']} pending messages")

                messages = await self.redis.xreadgroup(
                    groupname=self.consumer_group,
                    consumername=self.consumer_name,
                    streams={self.stream_name: '0'},
                    count=100
                )
                
                if messages:
                    for stream_name, stream_messages in messages:
                        for message_id, message_data in stream_messages:
                            await self.process_message(message_id, message_data)
                            
        except Exception as e:
            logger.warning(f"Error processing pending messages: {e}")


async def main():
    """Entry point: connect to Redis and PostgreSQL, then run the worker loop."""
    redis_host = os.getenv("REDIS_HOST", "redis")
    redis_port = int(os.getenv("REDIS_PORT", "6379"))
    stream_name = os.getenv("REDIS_STREAM_NAME", "social_posts_stream")
    consumer_group = os.getenv("REDIS_CONSUMER_GROUP", "sentiment_workers")
    
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        db_user = os.getenv("POSTGRES_USER", "sentiment_user")
        db_pass = os.getenv("POSTGRES_PASSWORD", "sentiment_pass")
        db_host = os.getenv("POSTGRES_HOST", "postgres")
        db_port = os.getenv("POSTGRES_PORT", "5432")
        db_name = os.getenv("POSTGRES_DB", "sentiment_db")
        database_url = f"postgresql+asyncpg://{db_user}:{db_pass}@{db_host}:{db_port}/{db_name}"
    
    logger.info("Initializing connections...")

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

    engine = create_async_engine(database_url, echo=False)
    db_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    for i in range(30):
        try:
            async with engine.begin() as conn:
                await conn.execute(text("SELECT 1"))
            logger.info("Database connection established")
            break
        except Exception:
            logger.info(f"Waiting for database... ({i+1}/30)")
            await asyncio.sleep(2)
    else:
        logger.error("Failed to connect to database")
        return

    worker = SentimentWorker(
        redis_client=redis_client,
        db_session_maker=db_session_maker,
        stream_name=stream_name,
        consumer_group=consumer_group
    )
    
    try:
        await worker.run()
    except KeyboardInterrupt:
        logger.info("Worker stopped by user")
    finally:
        await redis_client.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
