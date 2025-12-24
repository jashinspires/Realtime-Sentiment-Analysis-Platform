<div align="center">

# Real-Time Sentiment Analysis Platform

[![Docker](https://img.shields.io/badge/Docker-6%20Services-2496ED?style=for-the-badge&logo=docker&logoColor=white)](docker-compose.yml)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white)](backend/)
[![React](https://img.shields.io/badge/React-Frontend-61DAFB?style=for-the-badge&logo=react&logoColor=black)](frontend/)
[![Redis](https://img.shields.io/badge/Redis-Streams-DC382D?style=for-the-badge&logo=redis&logoColor=white)](https://redis.io/docs/data-types/streams/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Storage-336791?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)

*A distributed system that processes social media posts through local ML models and serves results via a live dashboard.*

</div>

---

## The Problem

Sentiment analysis sounds straightforward: take text, classify it as positive, negative, or neutral. But doing this in real-time at scale introduces constraints that aren't obvious until you try.

**Why can't you just poll an API for each post?**

Every external API call introduces network latency (100-500ms), per-request costs, and a rate limit. At 60 posts per minute, you'd make 86,400 API calls per day. At $0.001 per call, that's $86/day—and you're entirely dependent on external service availability.

**Why can't you process posts synchronously in your web server?**

ML inference is CPU-intensive. A single sentiment classification takes 50-200ms on CPU. If your web server handles both HTTP requests and ML inference, a burst of posts would block API responses, making your dashboard unresponsive.

**Why can't you use a simple message queue like Redis Pub/Sub?**

Pub/Sub is fire-and-forget. If your worker crashes mid-processing, the message is lost. If you deploy a new worker version, messages published during the restart window vanish. For analytics, you need at-least-once delivery guarantees.

These constraints shape the architecture.

---

## The Solution: Component by Component

Each component exists because a simpler approach failed. Here's why each piece is necessary.

### 1. The Ingester → Why Decouple Generation from Processing?

<table>
<tr>
<td width="120"><strong>Constraint</strong></td>
<td>Post generation rate and processing rate are independent. Bursts happen.</td>
</tr>
<tr>
<td><strong>Alternative</strong></td>
<td>Direct HTTP calls from ingester to worker.</td>
</tr>
<tr>
<td><strong>Problem</strong></td>
<td>If the worker is slow or down, the ingester blocks or loses data.</td>
</tr>
<tr>
<td><strong>Solution</strong></td>
<td>Publish to a durable queue. The ingester never waits for consumers.</td>
</tr>
</table>

The ingester generates synthetic posts at a configurable rate (default: 60/min) and appends them to a Redis Stream via `XADD`. It has no knowledge of downstream consumers.

### 2. Redis Streams → Why Not Pub/Sub or a Database Queue?

<table>
<tr>
<td width="120"><strong>Constraint</strong></td>
<td>Messages must survive restarts and support multiple parallel consumers.</td>
</tr>
<tr>
<td><strong>Alternative</strong></td>
<td>Redis Pub/Sub (no persistence) or polling a database table (high latency).</td>
</tr>
<tr>
<td><strong>Problem</strong></td>
<td>Pub/Sub loses messages on disconnect. Database polling adds 100ms+ latency per check.</td>
</tr>
<tr>
<td><strong>Solution</strong></td>
<td>Redis Streams with consumer groups. Messages persist until acknowledged (`XACK`).</td>
</tr>
</table>

Consumer groups enable horizontal scaling: add more workers, and Redis distributes messages automatically. Each message is delivered to exactly one consumer in the group.

### 3. The Worker → Why Local ML Instead of Cloud APIs?

<table>
<tr>
<td width="120"><strong>Constraint</strong></td>
<td>Inference must be fast, cheap, and work without internet access.</td>
</tr>
<tr>
<td><strong>Alternative</strong></td>
<td>Call OpenAI/Anthropic/Groq for each post.</td>
</tr>
<tr>
<td><strong>Problem</strong></td>
<td>Network latency, per-request costs, rate limits, and external dependency.</td>
</tr>
<tr>
<td><strong>Solution</strong></td>
<td>Hugging Face Transformers running locally on CPU. Zero API costs, predictable latency.</td>
</tr>
</table>

The worker reads batches via `XREADGROUP`, runs sentiment + emotion classification, commits to PostgreSQL, then acknowledges with `XACK`. Throughput: ~2-5 messages/second on CPU.

**Why CPU instead of GPU?**

GPU inference is ~10x faster, but requires CUDA drivers, nvidia-docker, and compatible hardware. CPU-only deployment works on any machine—including CI runners and low-cost VMs. For throughput beyond CPU limits, scale horizontally (more workers) or vertically (add GPU support).

### 4. PostgreSQL → Why Not Just Keep Everything in Redis?

<table>
<tr>
<td width="120"><strong>Constraint</strong></td>
<td>Need complex time-series aggregations and reliable persistence.</td>
</tr>
<tr>
<td><strong>Alternative</strong></td>
<td>Store everything in Redis hashes or sorted sets.</td>
</tr>
<tr>
<td><strong>Problem</strong></td>
<td>Redis lacks native aggregation functions. Memory is expensive at scale.</td>
</tr>
<tr>
<td><strong>Solution</strong></td>
<td>PostgreSQL with indexed timestamp columns and <code>date_trunc()</code> for efficient bucketing.</td>
</tr>
</table>

### 5. The Backend → Why WebSockets for Live Updates?

<table>
<tr>
<td width="120"><strong>Constraint</strong></td>
<td>Dashboard must update in real-time without user refresh.</td>
</tr>
<tr>
<td><strong>Alternative</strong></td>
<td>Polling the REST API every N seconds.</td>
</tr>
<tr>
<td><strong>Problem</strong></td>
<td>Polling creates N×clients requests/second. Latency = poll interval.</td>
</tr>
<tr>
<td><strong>Solution</strong></td>
<td>WebSocket connection. Server pushes updates when data changes.</td>
</tr>
</table>

### 6. The Frontend → Why a Dedicated Dashboard Service?

The React frontend is a static build served by nginx. Separating it from the API allows independent caching, CDN deployment, and avoids consuming API server resources for static assets.

---

## Architecture

See **[ARCHITECTURE.md](./ARCHITECTURE.md)** for detailed system design and technology justification.

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   Ingester  │───▶│    Redis    │◀───│   Worker    │
│  (Generate) │    │  (Streams)  │    │  (Analyze)  │
└─────────────┘    └─────────────┘    └──────┬──────┘
                                             │
                   ┌─────────────┐    ┌──────▼──────┐
                   │   Backend   │───▶│  PostgreSQL │
                   │    (API)    │    │   (Store)   │
                   └──────┬──────┘    └─────────────┘
                          │
                   ┌──────▼──────┐
                   │  Frontend   │
                   │ (Dashboard) │
                   └─────────────┘
```

**Six Docker services**, each with a single responsibility. No service directly depends on another's implementation—only on the interfaces between them (Redis Streams, PostgreSQL, HTTP/WebSocket).

---

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| **Docker** 20.10+ | With Docker Compose 2.0+ |
| **4GB RAM** | ML models load into memory (~1.5GB total) |
| **Port 3000** | Frontend dashboard |
| **Port 8000** | Backend API |
| *(Optional)* API key | External LLM fallback (Groq/OpenAI/Anthropic) |

---

## Quick Start

```bash
# Clone repository
git clone https://github.com/jashinspires/Realtime-Sentiment-Analysis-Platform.git
cd Realtime-Sentiment-Analysis-Platform

# Copy environment template
cp .env.example .env

# (Optional) Add external LLM API key for fallback analysis
# nano .env

# Start all services
docker-compose up -d

# Wait for model loading (30-60 seconds)
docker-compose ps

# Access dashboard
# http://localhost:3000
```

All six services start automatically. The worker downloads ML models on first run (~500MB). Subsequent starts use cached models.

---

## Configuration

All settings are environment variables. Copy `.env.example` to `.env` and adjust as needed.

| Variable | Purpose | Default |
|----------|---------|---------|
| `POSTGRES_PASSWORD` | Database credential | `sentiment_pass` |
| `POSTS_PER_MINUTE` | Ingestion rate | `60` |
| `HUGGINGFACE_MODEL` | Sentiment classifier | `distilbert-base-uncased-finetuned-sst-2-english` |
| `EMOTION_MODEL` | Emotion detector | `j-hartmann/emotion-english-distilroberta-base` |
| `EXTERNAL_LLM_API_KEY` | Fallback API (optional) | *empty* |
| `ALERT_NEGATIVE_RATIO_THRESHOLD` | Alert trigger ratio | `2.0` |

---

## API Reference

### REST Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | System health status |
| `/api/posts` | GET | Paginated post retrieval with filters |
| `/api/sentiment/aggregate` | GET | Time-bucketed sentiment counts |
| `/api/sentiment/distribution` | GET | Current sentiment breakdown |
| `/api/alerts` | GET | Recently triggered alerts |

### WebSocket

Connect to `ws://localhost:8000/ws/sentiment` for push-based updates:

| Event | Payload |
|-------|---------|
| `connected` | Connection acknowledgment |
| `new_post` | Newly analyzed post data |
| `metrics_update` | Aggregated metrics (every 30 seconds) |

---

## Testing

```bash
# Run test suite with coverage
docker-compose exec backend pytest -v --cov=. --cov-report=term-missing

# Run specific test module
docker-compose exec backend pytest tests/test_sentiment.py -v
```

---

## Project Structure

```
├── docker-compose.yml      # Service orchestration (6 services)
├── .env.example            # Environment template
├── README.md               # This file
├── ARCHITECTURE.md         # System design documentation
├── backend/                # FastAPI service
│   ├── main.py             # Application entrypoint
│   ├── api/                # REST and WebSocket handlers
│   ├── models/             # SQLAlchemy models
│   ├── services/           # Business logic
│   └── tests/              # pytest test suite
├── worker/                 # Sentiment analysis worker
│   ├── worker.py           # Consumer group processing loop
│   ├── sentiment_analyzer.py # ML model wrapper
│   └── processor.py        # Database persistence
├── ingester/               # Post generation service
│   └── ingester.py         # Redis Stream publisher
└── frontend/               # React dashboard (Vite + Recharts)
    ├── src/components/     # UI components
    └── src/services/       # API client
```

---

## Troubleshooting

<details>
<summary><strong>Services not starting</strong></summary>

```bash
docker-compose logs <service-name>
```
</details>

<details>
<summary><strong>Database connection issues</strong></summary>

```bash
docker-compose exec postgres pg_isready
```
</details>

<details>
<summary><strong>Redis connection issues</strong></summary>

```bash
docker-compose exec redis redis-cli ping
```
</details>

<details>
<summary><strong>Worker not processing messages</strong></summary>

```bash
# Check stream length
docker-compose exec redis redis-cli XLEN social_posts_stream

# Check consumer group status
docker-compose exec redis redis-cli XINFO GROUPS social_posts_stream
```
</details>

---

## License

MIT License — See [LICENSE](./LICENSE) file for details.

---

<div align="center">

**Built with** &nbsp;🐳 Docker &nbsp;•&nbsp; ⚡ FastAPI &nbsp;•&nbsp; 🔴 Redis &nbsp;•&nbsp; 🐘 PostgreSQL &nbsp;•&nbsp; ⚛️ React

</div>
