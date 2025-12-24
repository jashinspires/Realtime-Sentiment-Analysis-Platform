const styles = {
    container: {
        backgroundColor: 'var(--color-bg-secondary)',
        borderRadius: 'var(--radius-lg)',
        padding: 'var(--spacing-lg)',
        border: '1px solid var(--color-bg-tertiary)',
        height: '100%',
        minHeight: '350px',
        display: 'flex',
        flexDirection: 'column',
    },
    header: {
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: 'var(--spacing-md)',
    },
    title: {
        fontSize: '1.125rem',
        fontWeight: '600',
        color: 'var(--color-text-primary)',
    },
    badge: {
        backgroundColor: 'var(--color-accent)',
        color: 'white',
        padding: '2px 8px',
        borderRadius: 'var(--radius-sm)',
        fontSize: '0.75rem',
        fontWeight: '600',
    },
    feed: {
        flex: 1,
        overflowY: 'auto',
        display: 'flex',
        flexDirection: 'column',
        gap: 'var(--spacing-sm)',
    },
    post: {
        padding: 'var(--spacing-md)',
        borderRadius: 'var(--radius-md)',
        backgroundColor: 'var(--color-bg-tertiary)',
        borderLeft: '3px solid',
    },
    postHeader: {
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: 'var(--spacing-xs)',
        fontSize: '0.75rem',
    },
    author: {
        color: 'var(--color-text-secondary)',
        fontWeight: '500',
    },
    source: {
        color: 'var(--color-text-muted)',
        textTransform: 'capitalize',
    },
    content: {
        color: 'var(--color-text-primary)',
        fontSize: '0.875rem',
        lineHeight: '1.4',
        wordBreak: 'break-word',
    },
    sentiment: {
        display: 'inline-flex',
        alignItems: 'center',
        gap: '4px',
        fontSize: '0.75rem',
        fontWeight: '500',
        marginTop: 'var(--spacing-xs)',
    },
    noData: {
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        flex: 1,
        color: 'var(--color-text-muted)',
    },
};

const SENTIMENT_COLORS = {
    positive: '#10b981',
    negative: '#ef4444',
    neutral: '#6b7280',
};

const SENTIMENT_ICONS = {
    positive: '😊',
    negative: '😞',
    neutral: '😐',
};

export default function LiveFeed({ posts }) {
    if (!posts || posts.length === 0) {
        return (
            <div style={styles.container}>
                <div style={styles.header}>
                    <h3 style={styles.title}>Live Feed</h3>
                </div>
                <div style={styles.noData}>Waiting for posts...</div>
            </div>
        );
    }

    return (
        <div style={styles.container}>
            <div style={styles.header}>
                <h3 style={styles.title}>Live Feed</h3>
                <span style={styles.badge}>{posts.length} posts</span>
            </div>
            <div style={styles.feed}>
                {posts.map((post, index) => {
                    const sentiment = post.sentiment?.label || post.sentiment_label || 'neutral';
                    const borderColor = SENTIMENT_COLORS[sentiment] || SENTIMENT_COLORS.neutral;

                    return (
                        <div
                            key={post.post_id || index}
                            style={{
                                ...styles.post,
                                borderLeftColor: borderColor,
                            }}
                        >
                            <div style={styles.postHeader}>
                                <span style={styles.author}>@{post.author}</span>
                                <span style={styles.source}>{post.source}</span>
                            </div>
                            <p style={styles.content}>
                                {post.content?.length > 150
                                    ? post.content.substring(0, 150) + '...'
                                    : post.content}
                            </p>
                            <div style={{
                                ...styles.sentiment,
                                color: borderColor,
                            }}>
                                {SENTIMENT_ICONS[sentiment]} {sentiment}
                                {post.sentiment?.emotion || post.emotion ?
                                    ` • ${post.sentiment?.emotion || post.emotion}` : ''}
                            </div>
                        </div>
                    );
                })}
            </div>
        </div>
    );
}
