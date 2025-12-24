import { useState, useEffect, useCallback, useRef } from 'react';
import DistributionChart from './DistributionChart';
import SentimentChart from './SentimentChart';
import LiveFeed from './LiveFeed';
import MetricCard from './MetricCard';
import { fetchDistribution, fetchAggregateData, fetchPosts, fetchHealth, connectWebSocket } from '../services/api';

const styles = {
    container: {
        minHeight: '100vh',
        backgroundColor: 'var(--color-bg-primary)',
        padding: 'var(--spacing-lg)',
    },
    header: {
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: 'var(--spacing-xl)',
        flexWrap: 'wrap',
        gap: 'var(--spacing-md)',
    },
    title: {
        fontSize: '1.75rem',
        fontWeight: '700',
        color: 'var(--color-text-primary)',
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--spacing-md)',
    },
    statusContainer: {
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--spacing-lg)',
        fontSize: '0.875rem',
        color: 'var(--color-text-secondary)',
    },
    status: {
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--spacing-xs)',
    },
    grid: {
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
        gap: 'var(--spacing-lg)',
        marginBottom: 'var(--spacing-xl)',
    },
    chartRow: {
        display: 'grid',
        gridTemplateColumns: '1fr 1fr',
        gap: 'var(--spacing-lg)',
        marginBottom: 'var(--spacing-xl)',
    },
    fullWidth: {
        gridColumn: '1 / -1',
    },
    '@media (max-width: 1024px)': {
        chartRow: {
            gridTemplateColumns: '1fr',
        },
    },
};

export default function Dashboard() {
    // State
    const [distribution, setDistribution] = useState({ positive: 0, negative: 0, neutral: 0 });
    const [trendData, setTrendData] = useState([]);
    const [recentPosts, setRecentPosts] = useState([]);
    const [metrics, setMetrics] = useState({
        total: 0,
        positive: 0,
        negative: 0,
        neutral: 0,
    });
    const [connectionStatus, setConnectionStatus] = useState('connecting');
    const [lastUpdate, setLastUpdate] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);

    // WebSocket ref
    const wsRef = useRef(null);
    const reconnectTimeoutRef = useRef(null);

    // Fetch initial data
    const fetchInitialData = useCallback(async () => {
        try {
            setLoading(true);
            setError(null);

            // Fetch distribution
            const distData = await fetchDistribution(24);
            setDistribution(distData.distribution || { positive: 0, negative: 0, neutral: 0 });

            // Set metrics from distribution
            const total = (distData.distribution?.positive || 0) +
                (distData.distribution?.negative || 0) +
                (distData.distribution?.neutral || 0);
            setMetrics({
                total,
                positive: distData.distribution?.positive || 0,
                negative: distData.distribution?.negative || 0,
                neutral: distData.distribution?.neutral || 0,
            });

            // Fetch trend data
            const aggData = await fetchAggregateData('hour');
            setTrendData(aggData.data || []);

            // Fetch recent posts
            const postsData = await fetchPosts(20, 0);
            setRecentPosts(postsData.posts || []);

            setLastUpdate(new Date());
            setLoading(false);
        } catch (err) {
            console.error('Failed to fetch initial data:', err);
            setError(err.message);
            setLoading(false);
        }
    }, []);

    // Handle WebSocket messages
    const handleWebSocketMessage = useCallback((data) => {
        switch (data.type) {
            case 'connected':
                setConnectionStatus('connected');
                break;

            case 'new_post':
                // Add new post to feed
                setRecentPosts((prev) => {
                    const newPosts = [data.data, ...prev].slice(0, 50);
                    return newPosts;
                });

                // Update metrics
                const sentiment = data.data.sentiment_label;
                setMetrics((prev) => ({
                    ...prev,
                    total: prev.total + 1,
                    [sentiment]: (prev[sentiment] || 0) + 1,
                }));

                // Update distribution
                setDistribution((prev) => ({
                    ...prev,
                    [sentiment]: (prev[sentiment] || 0) + 1,
                }));

                setLastUpdate(new Date());
                break;

            case 'metrics_update':
                // Update metrics from periodic update
                if (data.data.last_24_hours) {
                    setMetrics({
                        total: data.data.last_24_hours.total,
                        positive: data.data.last_24_hours.positive,
                        negative: data.data.last_24_hours.negative,
                        neutral: data.data.last_24_hours.neutral,
                    });
                }
                setLastUpdate(new Date());
                break;

            default:
                console.log('Unknown message type:', data.type);
        }
    }, []);

    // Connect WebSocket
    const connect = useCallback(() => {
        if (wsRef.current) {
            wsRef.current.close();
        }

        setConnectionStatus('connecting');

        wsRef.current = connectWebSocket(
            handleWebSocketMessage,
            () => setConnectionStatus('disconnected'),
            () => {
                setConnectionStatus('disconnected');
                // Reconnect after 5 seconds
                reconnectTimeoutRef.current = setTimeout(connect, 5000);
            }
        );
    }, [handleWebSocketMessage]);

    // Initialize on mount
    useEffect(() => {
        fetchInitialData();
        connect();

        // Cleanup
        return () => {
            if (wsRef.current) {
                wsRef.current.close();
            }
            if (reconnectTimeoutRef.current) {
                clearTimeout(reconnectTimeoutRef.current);
            }
        };
    }, [fetchInitialData, connect]);

    // Refresh data periodically
    useEffect(() => {
        const interval = setInterval(() => {
            fetchInitialData();
        }, 60000); // Every minute

        return () => clearInterval(interval);
    }, [fetchInitialData]);

    if (loading && !recentPosts.length) {
        return (
            <div style={{
                ...styles.container,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
            }}>
                <div className="loading-spinner"></div>
            </div>
        );
    }

    return (
        <div style={styles.container}>
            {/* Header */}
            <header style={styles.header}>
                <h1 style={styles.title}>
                    📊 Real-Time Sentiment Analysis Dashboard
                </h1>
                <div style={styles.statusContainer}>
                    <div style={styles.status}>
                        <span className={`status-dot ${connectionStatus}`}></span>
                        {connectionStatus === 'connected' ? 'Live' :
                            connectionStatus === 'connecting' ? 'Connecting...' : 'Disconnected'}
                    </div>
                    {lastUpdate && (
                        <span>Last update: {lastUpdate.toLocaleTimeString()}</span>
                    )}
                </div>
            </header>

            {error && (
                <div style={{
                    backgroundColor: 'rgba(239, 68, 68, 0.1)',
                    border: '1px solid var(--color-negative)',
                    borderRadius: 'var(--radius-md)',
                    padding: 'var(--spacing-md)',
                    marginBottom: 'var(--spacing-lg)',
                    color: 'var(--color-negative)',
                }}>
                    Error: {error}
                </div>
            )}

            {/* Metrics Cards */}
            <div style={styles.grid}>
                <MetricCard
                    title="Total Posts"
                    value={metrics.total.toLocaleString()}
                    icon="📝"
                    color="var(--color-accent)"
                />
                <MetricCard
                    title="Positive"
                    value={metrics.positive.toLocaleString()}
                    icon="😊"
                    color="var(--color-positive)"
                    percentage={metrics.total > 0 ? ((metrics.positive / metrics.total) * 100).toFixed(1) : 0}
                />
                <MetricCard
                    title="Negative"
                    value={metrics.negative.toLocaleString()}
                    icon="😞"
                    color="var(--color-negative)"
                    percentage={metrics.total > 0 ? ((metrics.negative / metrics.total) * 100).toFixed(1) : 0}
                />
                <MetricCard
                    title="Neutral"
                    value={metrics.neutral.toLocaleString()}
                    icon="😐"
                    color="var(--color-neutral)"
                    percentage={metrics.total > 0 ? ((metrics.neutral / metrics.total) * 100).toFixed(1) : 0}
                />
            </div>

            {/* Charts Row */}
            <div style={{
                display: 'grid',
                gridTemplateColumns: window.innerWidth > 1024 ? '1fr 1fr' : '1fr',
                gap: 'var(--spacing-lg)',
                marginBottom: 'var(--spacing-xl)',
            }}>
                <DistributionChart data={distribution} />
                <LiveFeed posts={recentPosts} />
            </div>

            {/* Trend Chart */}
            <div style={{ marginBottom: 'var(--spacing-xl)' }}>
                <SentimentChart data={trendData} />
            </div>
        </div>
    );
}
