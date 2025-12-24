"""
WebSocket Handler for Real-Time Sentiment Updates
Broadcasts new posts and periodic metrics to connected clients
"""
import asyncio
import json
import logging
from datetime import datetime
from typing import List, Set
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from services.aggregator import AggregatorService

logger = logging.getLogger(__name__)
router = APIRouter()


class ConnectionManager:
    """
    Manages WebSocket connections and broadcasts
    """
    
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self._lock = asyncio.Lock()
    
    async def connect(self, websocket: WebSocket):
        """Accept and register a new connection"""
        await websocket.accept()
        async with self._lock:
            self.active_connections.append(websocket)
        logger.info(f"Client connected. Total connections: {len(self.active_connections)}")
    
    async def disconnect(self, websocket: WebSocket):
        """Remove a connection"""
        async with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)
        logger.info(f"Client disconnected. Total connections: {len(self.active_connections)}")
    
    async def broadcast(self, message: dict):
        """Send message to all connected clients"""
        if not self.active_connections:
            return
        
        message_json = json.dumps(message)
        disconnected = []
        
        async with self._lock:
            for connection in self.active_connections:
                try:
                    await connection.send_text(message_json)
                except Exception as e:
                    logger.warning(f"Failed to send to client: {e}")
                    disconnected.append(connection)
        
        # Clean up disconnected clients
        for conn in disconnected:
            await self.disconnect(conn)
    
    async def send_personal(self, websocket: WebSocket, message: dict):
        """Send message to a specific client"""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.warning(f"Failed to send personal message: {e}")


# Global connection manager
manager = ConnectionManager()


async def broadcast_new_post(post_data: dict):
    """
    Broadcast a new post to all connected clients
    Called by the worker or API when a new post is analyzed
    """
    message = {
        "type": "new_post",
        "data": {
            "post_id": post_data.get("post_id"),
            "content": post_data.get("content", "")[:100] + "..." if len(post_data.get("content", "")) > 100 else post_data.get("content", ""),
            "source": post_data.get("source"),
            "sentiment_label": post_data.get("sentiment_label"),
            "confidence_score": post_data.get("confidence_score"),
            "emotion": post_data.get("emotion"),
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }
    }
    await manager.broadcast(message)


async def broadcast_metrics(metrics: dict):
    """
    Broadcast metrics update to all connected clients
    """
    message = {
        "type": "metrics_update",
        "data": metrics,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
    await manager.broadcast(message)


@router.websocket("/ws/sentiment")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time sentiment updates
    
    Connection flow:
    1. Client connects
    2. Server sends initial connection confirmation
    3. Server pushes updates when:
       - New post is analyzed (pushed externally via broadcast_new_post)
       - Metrics update (every 30 seconds)
    4. Client can disconnect anytime
    """
    await manager.connect(websocket)
    
    # Send connection confirmation
    try:
        await manager.send_personal(websocket, {
            "type": "connected",
            "message": "Connected to sentiment stream",
            "timestamp": datetime.utcnow().isoformat() + "Z"
        })
    except Exception as e:
        logger.error(f"Failed to send connection confirmation: {e}")
        await manager.disconnect(websocket)
        return
    
    # Start metrics broadcast task for this connection
    metrics_task = None
    
    try:
        # Create metrics broadcast task
        async def send_periodic_metrics():
            from main import db as database, redis_client
            
            while True:
                await asyncio.sleep(30)  # Every 30 seconds
                
                try:
                    if database and redis_client:
                        async with database.async_session() as session:
                            aggregator = AggregatorService(redis_client)
                            metrics = await aggregator.get_recent_metrics(session)
                            await broadcast_metrics(metrics)
                except Exception as e:
                    logger.error(f"Failed to broadcast metrics: {e}")
        
        metrics_task = asyncio.create_task(send_periodic_metrics())
        
        # Keep connection alive and handle incoming messages
        while True:
            try:
                # Wait for any incoming messages (ping/pong, etc.)
                data = await websocket.receive_text()
                
                # Handle ping
                if data == "ping":
                    await manager.send_personal(websocket, {
                        "type": "pong",
                        "timestamp": datetime.utcnow().isoformat() + "Z"
                    })
            except WebSocketDisconnect:
                break
                
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        if metrics_task:
            metrics_task.cancel()
        await manager.disconnect(websocket)
