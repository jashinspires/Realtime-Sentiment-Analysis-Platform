import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';

const COLORS = {
    positive: '#10b981',
    negative: '#ef4444',
    neutral: '#6b7280',
};

const styles = {
    container: {
        backgroundColor: 'var(--color-bg-secondary)',
        borderRadius: 'var(--radius-lg)',
        padding: 'var(--spacing-lg)',
        border: '1px solid var(--color-bg-tertiary)',
    },
    title: {
        fontSize: '1.125rem',
        fontWeight: '600',
        color: 'var(--color-text-primary)',
        marginBottom: 'var(--spacing-lg)',
    },
    noData: {
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        height: '300px',
        color: 'var(--color-text-muted)',
    },
};

const formatTime = (timestamp) => {
    if (!timestamp) return '';
    try {
        const date = new Date(timestamp);
        return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    } catch {
        return timestamp;
    }
};

const CustomTooltip = ({ active, payload, label }) => {
    if (active && payload && payload.length) {
        return (
            <div style={{
                backgroundColor: 'var(--color-bg-primary)',
                border: '1px solid var(--color-bg-tertiary)',
                borderRadius: 'var(--radius-sm)',
                padding: 'var(--spacing-md)',
                color: 'var(--color-text-primary)',
            }}>
                <p style={{ fontWeight: '600', marginBottom: 'var(--spacing-sm)' }}>
                    {formatTime(label)}
                </p>
                {payload.map((entry, index) => (
                    <p key={index} style={{ color: entry.color, margin: '4px 0' }}>
                        {entry.name}: {entry.value.toLocaleString()}
                    </p>
                ))}
            </div>
        );
    }
    return null;
};

export default function SentimentChart({ data }) {
    // Handle empty data
    if (!data || data.length === 0) {
        return (
            <div style={styles.container}>
                <h3 style={styles.title}>Sentiment Trend (Last 24 Hours)</h3>
                <div style={styles.noData}>No data available</div>
            </div>
        );
    }

    // Transform data for chart
    const chartData = data.map(item => ({
        ...item,
        time: formatTime(item.timestamp),
        positive: item.positive_count || 0,
        negative: item.negative_count || 0,
        neutral: item.neutral_count || 0,
    }));

    return (
        <div style={styles.container}>
            <h3 style={styles.title}>Sentiment Trend (Last 24 Hours)</h3>
            <ResponsiveContainer width="100%" height={350}>
                <LineChart data={chartData} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--color-bg-tertiary)" />
                    <XAxis
                        dataKey="timestamp"
                        tickFormatter={formatTime}
                        stroke="var(--color-text-muted)"
                        tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }}
                        interval="preserveStartEnd"
                    />
                    <YAxis
                        stroke="var(--color-text-muted)"
                        tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }}
                    />
                    <Tooltip content={<CustomTooltip />} />
                    <Legend
                        verticalAlign="bottom"
                        formatter={(value) => (
                            <span style={{ color: 'var(--color-text-primary)' }}>{value}</span>
                        )}
                    />
                    <Line
                        type="monotone"
                        dataKey="positive"
                        name="Positive"
                        stroke={COLORS.positive}
                        strokeWidth={2}
                        dot={false}
                        activeDot={{ r: 4, fill: COLORS.positive }}
                    />
                    <Line
                        type="monotone"
                        dataKey="negative"
                        name="Negative"
                        stroke={COLORS.negative}
                        strokeWidth={2}
                        dot={false}
                        activeDot={{ r: 4, fill: COLORS.negative }}
                    />
                    <Line
                        type="monotone"
                        dataKey="neutral"
                        name="Neutral"
                        stroke={COLORS.neutral}
                        strokeWidth={2}
                        dot={false}
                        activeDot={{ r: 4, fill: COLORS.neutral }}
                    />
                </LineChart>
            </ResponsiveContainer>
        </div>
    );
}
