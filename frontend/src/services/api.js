/**
 * API Service
 * Handles REST API calls and WebSocket connections
 */

// Get API URL from environment or default
const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const WS_BASE = import.meta.env.VITE_WS_URL || 'ws://localhost:8000';

/**
 * Fetch posts with pagination and filtering
 */
export async function fetchPosts(limit = 50, offset = 0, filters = {}) {
    const params = new URLSearchParams({
        limit: limit.toString(),
        offset: offset.toString()
    });

    if (filters.source) params.append('source', filters.source);
    if (filters.sentiment) params.append('sentiment', filters.sentiment);
    if (filters.start_date) params.append('start_date', filters.start_date);
    if (filters.end_date) params.append('end_date', filters.end_date);

    const response = await fetch(`${API_BASE}/api/posts?${params}`);
    if (!response.ok) throw new Error('Failed to fetch posts');
    return response.json();
}

/**
 * Fetch sentiment distribution
 */
export async function fetchDistribution(hours = 24, source = null) {
    const params = new URLSearchParams({ hours: hours.toString() });
    if (source) params.append('source', source);

    const response = await fetch(`${API_BASE}/api/sentiment/distribution?${params}`);
    if (!response.ok) throw new Error('Failed to fetch distribution');
    return response.json();
}

/**
 * Fetch aggregated sentiment data
 */
export async function fetchAggregateData(period = 'hour', startDate = null, endDate = null) {
    const params = new URLSearchParams({ period });
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);

    const response = await fetch(`${API_BASE}/api/sentiment/aggregate?${params}`);
    if (!response.ok) throw new Error('Failed to fetch aggregate data');
    return response.json();
}

/**
 * Fetch health status
 */
export async function fetchHealth() {
    const response = await fetch(`${API_BASE}/api/health`);
    return response.json();
}

/**
 * Connect to WebSocket for real-time updates
 */
export function connectWebSocket(onMessage, onError, onClose) {
    const ws = new WebSocket(`${WS_BASE}/ws/sentiment`);

    ws.onopen = () => {
        console.log('WebSocket connected');
    };

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            onMessage(data);
        } catch (err) {
            console.error('Failed to parse WebSocket message:', err);
        }
    };

    ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        if (onError) onError(error);
    };

    ws.onclose = (event) => {
        console.log('WebSocket closed:', event.code, event.reason);
        if (onClose) onClose(event);
    };

    return ws;
}
