import { PieChart, Pie, Cell, Tooltip, Legend, ResponsiveContainer } from 'recharts';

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

const CustomTooltip = ({ active, payload }) => {
    if (active && payload && payload.length) {
        const data = payload[0].payload;
        return (
            <div style={{
                backgroundColor: 'var(--color-bg-primary)',
                border: '1px solid var(--color-bg-tertiary)',
                borderRadius: 'var(--radius-sm)',
                padding: 'var(--spacing-sm) var(--spacing-md)',
                color: 'var(--color-text-primary)',
            }}>
                <p style={{ fontWeight: '600', color: data.color }}>{data.name}</p>
                <p>Count: {data.value.toLocaleString()}</p>
                <p>Percentage: {data.percentage}%</p>
            </div>
        );
    }
    return null;
};

export default function DistributionChart({ data }) {
    // Handle empty data
    if (!data || (data.positive === 0 && data.negative === 0 && data.neutral === 0)) {
        return (
            <div style={styles.container}>
                <h3 style={styles.title}>Sentiment Distribution</h3>
                <div style={styles.noData}>No data available</div>
            </div>
        );
    }

    const total = data.positive + data.negative + data.neutral;

    // Transform data for pie chart
    const chartData = [
        {
            name: 'Positive',
            value: data.positive,
            color: COLORS.positive,
            percentage: total > 0 ? ((data.positive / total) * 100).toFixed(1) : 0
        },
        {
            name: 'Negative',
            value: data.negative,
            color: COLORS.negative,
            percentage: total > 0 ? ((data.negative / total) * 100).toFixed(1) : 0
        },
        {
            name: 'Neutral',
            value: data.neutral,
            color: COLORS.neutral,
            percentage: total > 0 ? ((data.neutral / total) * 100).toFixed(1) : 0
        },
    ].filter(item => item.value > 0); // Exclude zero values

    return (
        <div style={styles.container}>
            <h3 style={styles.title}>Sentiment Distribution</h3>
            <ResponsiveContainer width="100%" height={300}>
                <PieChart>
                    <Pie
                        data={chartData}
                        cx="50%"
                        cy="50%"
                        innerRadius={60}
                        outerRadius={100}
                        paddingAngle={2}
                        dataKey="value"
                        label={({ name, percentage }) => `${name}: ${percentage}%`}
                        labelLine={{ stroke: 'var(--color-text-muted)', strokeWidth: 1 }}
                    >
                        {chartData.map((entry, index) => (
                            <Cell
                                key={`cell-${index}`}
                                fill={entry.color}
                                stroke="var(--color-bg-primary)"
                                strokeWidth={2}
                            />
                        ))}
                    </Pie>
                    <Tooltip content={<CustomTooltip />} />
                    <Legend
                        verticalAlign="bottom"
                        height={36}
                        formatter={(value, entry) => (
                            <span style={{ color: 'var(--color-text-primary)' }}>{value}</span>
                        )}
                    />
                </PieChart>
            </ResponsiveContainer>
        </div>
    );
}
