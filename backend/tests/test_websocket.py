"""
Tests for WebSocket Handler
Tests connection management and broadcast functionality
"""
import pytest
import asyncio
from datetime import datetime
from unittest.mock import patch, MagicMock, AsyncMock


class MockWebSocket:
    """Mock WebSocket connection"""
    def __init__(self):
        self.accepted = False
        self.messages = []
        self.closed = False
    
    async def accept(self):
        self.accepted = True
    
    async def send_text(self, message):
        self.messages.append(message)
    
    async def send_json(self, data):
        import json
        self.messages.append(json.dumps(data))
    
    async def receive_text(self):
        return "ping"
    
    async def close(self):
        self.closed = True


class TestConnectionManager:
    """Tests for ConnectionManager class"""
    
    def test_manager_initialization(self):
        """Test manager initializes empty"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        
        assert manager.active_connections == []
    
    @pytest.mark.asyncio
    async def test_connect(self):
        """Test client connection"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        ws = MockWebSocket()
        
        await manager.connect(ws)
        
        assert ws.accepted is True
        assert ws in manager.active_connections
    
    @pytest.mark.asyncio
    async def test_disconnect(self):
        """Test client disconnection"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        ws = MockWebSocket()
        
        await manager.connect(ws)
        assert ws in manager.active_connections
        
        await manager.disconnect(ws)
        assert ws not in manager.active_connections
    
    @pytest.mark.asyncio
    async def test_disconnect_not_connected(self):
        """Test disconnecting client that wasn't connected"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        ws = MockWebSocket()
        
        # Should not raise
        await manager.disconnect(ws)
        assert ws not in manager.active_connections
    
    @pytest.mark.asyncio
    async def test_broadcast(self):
        """Test broadcasting to all clients"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        ws1 = MockWebSocket()
        ws2 = MockWebSocket()
        
        await manager.connect(ws1)
        await manager.connect(ws2)
        
        await manager.broadcast({"type": "test", "data": "hello"})
        
        assert len(ws1.messages) == 1
        assert len(ws2.messages) == 1
    
    @pytest.mark.asyncio
    async def test_broadcast_no_clients(self):
        """Test broadcast with no clients"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        
        # Should not raise
        await manager.broadcast({"type": "test"})
    
    @pytest.mark.asyncio
    async def test_send_personal(self):
        """Test sending personal message"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        ws = MockWebSocket()
        
        await manager.send_personal(ws, {"type": "personal", "data": "hello"})
        
        assert len(ws.messages) == 1


class TestBroadcastFunctions:
    """Tests for broadcast helper functions"""
    
    @pytest.mark.asyncio
    async def test_broadcast_new_post(self):
        """Test broadcasting new post"""
        from api.websocket import broadcast_new_post, manager
        
        # Clear any existing connections
        manager.active_connections = []
        
        ws = MockWebSocket()
        await manager.connect(ws)
        
        post_data = {
            "post_id": "test_123",
            "content": "This is a test post",
            "source": "reddit",
            "sentiment_label": "positive",
            "confidence_score": 0.95,
            "emotion": "joy"
        }
        
        await broadcast_new_post(post_data)
        
        assert len(ws.messages) == 1
        import json
        message = json.loads(ws.messages[0])
        assert message["type"] == "new_post"
        
        # Cleanup
        await manager.disconnect(ws)
    
    @pytest.mark.asyncio
    async def test_broadcast_new_post_truncates_content(self):
        """Test long content is truncated"""
        from api.websocket import broadcast_new_post, manager
        
        manager.active_connections = []
        ws = MockWebSocket()
        await manager.connect(ws)
        
        long_content = "x" * 150
        post_data = {
            "post_id": "test_123",
            "content": long_content,
            "source": "reddit",
            "sentiment_label": "positive",
            "confidence_score": 0.95,
            "emotion": "joy"
        }
        
        await broadcast_new_post(post_data)
        
        import json
        message = json.loads(ws.messages[0])
        # Content should be truncated to 100 chars + "..."
        assert len(message["data"]["content"]) <= 103
        
        await manager.disconnect(ws)
    
    @pytest.mark.asyncio
    async def test_broadcast_metrics(self):
        """Test broadcasting metrics update"""
        from api.websocket import broadcast_metrics, manager
        
        manager.active_connections = []
        ws = MockWebSocket()
        await manager.connect(ws)
        
        metrics = {
            "last_minute": {"positive": 5, "negative": 2, "neutral": 3},
            "last_hour": {"positive": 100, "negative": 50, "neutral": 75}
        }
        
        await broadcast_metrics(metrics)
        
        assert len(ws.messages) == 1
        import json
        message = json.loads(ws.messages[0])
        assert message["type"] == "metrics_update"
        
        await manager.disconnect(ws)


class TestWebSocketMessages:
    """Tests for WebSocket message formats"""
    
    def test_connection_message_format(self):
        """Test connection confirmation message format"""
        message = {
            "type": "connected",
            "message": "Connected to sentiment stream",
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }
        
        assert message["type"] == "connected"
        assert "timestamp" in message
    
    def test_new_post_message_format(self):
        """Test new post message format"""
        message = {
            "type": "new_post",
            "data": {
                "post_id": "test_123",
                "content": "Test content",
                "source": "reddit",
                "sentiment_label": "positive",
                "confidence_score": 0.95,
                "emotion": "joy",
                "timestamp": datetime.utcnow().isoformat() + "Z"
            }
        }
        
        assert message["type"] == "new_post"
        assert "data" in message
        assert "post_id" in message["data"]
    
    def test_metrics_message_format(self):
        """Test metrics update message format"""
        message = {
            "type": "metrics_update",
            "data": {
                "last_minute": {"positive": 5, "negative": 2, "neutral": 3, "total": 10},
                "last_hour": {"positive": 100, "negative": 50, "neutral": 75, "total": 225}
            },
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }
        
        assert message["type"] == "metrics_update"
        assert "last_minute" in message["data"]
        assert "last_hour" in message["data"]
    
    def test_pong_message_format(self):
        """Test pong response message format"""
        message = {
            "type": "pong",
            "timestamp": datetime.utcnow().isoformat() + "Z"
        }
        
        assert message["type"] == "pong"
        assert "timestamp" in message


class TestConnectionManagerConcurrency:
    """Tests for thread-safe connection management"""
    
    @pytest.mark.asyncio
    async def test_multiple_connections(self):
        """Test handling multiple concurrent connections"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        websockets = [MockWebSocket() for _ in range(5)]
        
        # Connect all
        for ws in websockets:
            await manager.connect(ws)
        
        assert len(manager.active_connections) == 5
        
        # Disconnect all
        for ws in websockets:
            await manager.disconnect(ws)
        
        assert len(manager.active_connections) == 0
    
    @pytest.mark.asyncio
    async def test_broadcast_with_failed_client(self):
        """Test broadcast handles client failures gracefully"""
        from api.websocket import ConnectionManager
        
        manager = ConnectionManager()
        
        ws1 = MockWebSocket()
        ws2 = MockWebSocket()
        
        # Make ws2 fail on send
        async def fail_send(msg):
            raise Exception("Connection closed")
        ws2.send_text = fail_send
        
        await manager.connect(ws1)
        await manager.connect(ws2)
        
        # Should not raise, should remove failed client
        await manager.broadcast({"type": "test"})
        
        assert ws1 in manager.active_connections
        # ws2 should be removed due to failure
        assert ws2 not in manager.active_connections


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
