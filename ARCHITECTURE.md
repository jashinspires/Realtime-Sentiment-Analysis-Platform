# System Architecture

Technical architecture of the Real-Time Sentiment Analysis Platform.

## Overview

```mermaid
graph TB
    subgraph "Data Layer"
        PG[(PostgreSQL)]
        RD[(Redis)]
    end
    
    subgraph "Processing Layer"
        ING[Ingester Service]
        WRK[Worker Service]
    end
    
    subgraph "API Layer"
        API[Backend API]
    end
    
    subgraph "Presentation Layer"
        FE[Frontend Dashboard]
    end
    
    ING -->|XADD| RD
    RD -->|XREADGROUP| WRK
    WRK -->|INSERT| PG
    API -->|SELECT| PG
    API <-->|Cache/Pub| RD
    FE -->|HTTP/WS| API
    
    style PG fill:#336791
    style RD fill:#dc382d
    style ING fill:#3498db
    style WRK fill:#2ecc71
    style API fill:#9b59b6
    style FE fill:#e74c3c
```

## Services

### 1. PostgreSQL (Database)

Stores posts, analysis results, and alerts with indexed timestamp columns for efficient time-range queries.

- **Driver**: asyncpg for non-blocking database access
- **Schema**: Three tables with foreign key relationships (see [Database Schema](#database-schema))

### 2. Redis (Message Queue)

Provides stream-based message passing between ingester and workers. Redis Streams were chosen over pub/sub for their persistence and consumer group support—messages survive restarts and can be reprocessed on failure.

- **XADD**: Ingester appends posts to `social_posts_stream`
- **XREADGROUP**: Workers read via consumer groups for load distribution
- **XACK**: Workers acknowledge after successful database commit
- **Caching**: API responses cached to reduce database load

### 3. Ingester Service

Generates synthetic social media posts at a configurable rate (default: 60/min). Posts are published to Redis Streams, not directly to the database—this decoupling allows workers to scale independently.

**Content distribution**:
- ~40% positive, ~30% neutral, ~30% negative
- Randomized products, usernames, and timestamps for realistic variation

### 4. Worker Service

Consumes posts from Redis Streams and runs ML inference. Uses Hugging Face Transformers for local CPU-based analysis—no GPU required, no API costs.

**Why local models?**
- Predictable latency (no network calls)
- Zero per-request cost
- Works offline / in air-gapped environments

**Processing flow**:
1. Read batch from stream via `XREADGROUP`
2. Run sentiment + emotion analysis in parallel (`asyncio.gather`)
3. Commit results to PostgreSQL
4. Acknowledge messages to Redis

**Throughput**: ~2-5 messages/second on CPU, depending on hardware. Horizontal scaling: add more worker containers to the same consumer group.

### 5. Backend API

FastAPI service exposing REST endpoints and WebSocket connections.

| Endpoint | Purpose |
|----------|---------|
| `GET /api/health` | Readiness probe |
| `GET /api/posts` | Paginated post retrieval |
| `GET /api/sentiment/aggregate` | Time-bucketed counts for trend charts |
| `GET /api/sentiment/distribution` | Current sentiment percentages |
| `WS /ws/sentiment` | Real-time updates |

### 6. Frontend Dashboard

React 18 SPA with Recharts for visualization. Connects via WebSocket for live updates.

**Components**:
- Sentiment distribution (pie chart)
- 24-hour trend (line chart)
- Live post feed
- Metrics cards

## Data Flow

```
1. INGESTION
   Ingester → generate synthetic post → XADD to Redis Stream

2. PROCESSING
   Worker → XREADGROUP → sentiment analysis → emotion analysis →
   INSERT to PostgreSQL → XACK message

3. SERVING
   Frontend → HTTP request → Backend → SELECT from PostgreSQL → JSON response

4. REAL-TIME UPDATES
   Backend → poll for new data → WebSocket broadcast → Frontend re-renders
```

## Database Schema

### social_media_posts

| Column | Type | Notes |
|--------|------|-------|
| id | SERIAL | Primary key |
| post_id | VARCHAR(255) | Unique, indexed for lookups |
| source | VARCHAR(50) | Platform (twitter, reddit, etc.) |
| content | TEXT | Post text |
| author | VARCHAR(255) | Username |
| created_at | TIMESTAMP | Indexed for time-range queries |
| ingested_at | TIMESTAMP | Defaults to insertion time |

### sentiment_analysis

| Column | Type | Notes |
|--------|------|-------|
| id | SERIAL | Primary key |
| post_id | VARCHAR(255) | Foreign key → posts.post_id |
| model_name | VARCHAR(100) | Which model produced this result |
| sentiment_label | VARCHAR(20) | positive / negative / neutral |
| confidence_score | FLOAT | 0.0 to 1.0 |
| emotion | VARCHAR(50) | Optional secondary classification |
| analyzed_at | TIMESTAMP | Indexed for aggregation |

### sentiment_alerts

| Column | Type | Notes |
|--------|------|-------|
| id | SERIAL | Primary key |
| alert_type | VARCHAR(50) | e.g., "high_negative_ratio" |
| threshold_value | FLOAT | Configured trigger threshold |
| actual_value | FLOAT | Observed value at trigger time |
| window_start/end | TIMESTAMP | Time window analyzed |
| post_count | INTEGER | Posts in window |
| triggered_at | TIMESTAMP | Indexed for retrieval |
| details | JSONB | Additional context |

## Technology Choices

| Technology | Rationale |
|------------|-----------|
| **PostgreSQL** | ACID guarantees, `date_trunc()` for time-series aggregation, JSONB for flexible metadata |
| **Redis Streams** | At-least-once delivery via consumer groups, message persistence, backpressure handling |
| **FastAPI** | Native async/await, automatic OpenAPI docs, built-in WebSocket support |
| **Hugging Face Transformers** | Industry-standard models, no API costs, deterministic results |
| **React + Vite** | Fast HMR during development, small production bundles |
| **Docker Compose** | Single-command deployment, reproducible across environments |

## Scaling

### Horizontal

- **Workers**: Add containers to the same consumer group—Redis distributes messages automatically
- **Backend**: Deploy multiple instances behind a load balancer
- **Frontend**: Serve static build from CDN

### Vertical

- Increase `batch_size` in worker for higher throughput at the cost of latency
- Use GPU-enabled containers for ~10x faster inference
- Tune PostgreSQL `max_connections` and connection pool size

## Security Notes

- **Secrets**: Credentials passed via environment variables, never hardcoded
- **CORS**: Currently open (`*`); restrict origins in production
- **SQL Injection**: Prevented via SQLAlchemy ORM (parameterized queries)
- **Input Validation**: FastAPI Pydantic models enforce schema
- **Rate Limiting**: Not implemented; add at API gateway level for production
