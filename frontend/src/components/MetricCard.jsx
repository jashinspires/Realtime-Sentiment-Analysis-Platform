const styles = {
    card: {
        backgroundColor: 'var(--color-bg-secondary)',
        borderRadius: 'var(--radius-lg)',
        padding: 'var(--spacing-lg)',
        border: '1px solid var(--color-bg-tertiary)',
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--spacing-md)',
        transition: 'transform var(--transition-fast), box-shadow var(--transition-fast)',
    },
    icon: {
        fontSize: '2rem',
        width: '48px',
        height: '48px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        borderRadius: 'var(--radius-md)',
    },
    content: {
        flex: 1,
    },
    title: {
        fontSize: '0.875rem',
        color: 'var(--color-text-secondary)',
        marginBottom: 'var(--spacing-xs)',
        fontWeight: '500',
    },
    valueRow: {
        display: 'flex',
        alignItems: 'baseline',
        gap: 'var(--spacing-sm)',
    },
    value: {
        fontSize: '1.75rem',
        fontWeight: '700',
        color: 'var(--color-text-primary)',
    },
    percentage: {
        fontSize: '0.875rem',
        fontWeight: '500',
    },
};

export default function MetricCard({ title, value, icon, color, percentage }) {
    return (
        <div style={styles.card}>
            <div style={{
                ...styles.icon,
                backgroundColor: `${color}20`,
            }}>
                {icon}
            </div>
            <div style={styles.content}>
                <p style={styles.title}>{title}</p>
                <div style={styles.valueRow}>
                    <span style={{ ...styles.value, color }}>{value}</span>
                    {percentage !== undefined && (
                        <span style={{ ...styles.percentage, color }}>
                            ({percentage}%)
                        </span>
                    )}
                </div>
            </div>
        </div>
    );
}
