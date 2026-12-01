# Design a Rate Limiter

A rate limiter caps how many requests a client can make in a time window. It protects services from abuse and traffic spikes, keeps costs predictable, and enforces fair use between tenants. Examples: "100 requests per minute per API key", "5 login attempts per 15 minutes per IP".

## Step 1: Requirements

### Functional requirements

* Limit requests per **key** (user ID, API key, IP, or a combination) using configurable rules such as `POST /login: 5/15min per IP`.
* Reject excess requests with **HTTP 429 Too Many Requests**, plus headers that tell the client when to retry.
* Support **multiple rules** per request (per-second burst limit *and* per-day quota).
* Rules can change without redeploying.

### Non-functional requirements

* **Low latency**: the check sits on the hot path of every request, so it must add under ~1 ms.
* **Highly available**: if the limiter fails, the system should **fail open** (allow traffic) rather than take down the API.
* **Accurate enough** across many API servers. Small over-admission during races is acceptable.
* **Scalable** to millions of keys and hundreds of thousands of requests per second.

### Back-of-the-envelope

* 1M active keys × ~100 bytes of counter state ≈ **100 MB**, which easily fits in memory (Redis).
* 200K requests/s × 1 counter operation each = 200K ops/s. A small Redis cluster handles this.

## Step 2: Where does the limiter live?

| Placement | Pros | Cons |
|---|---|---|
| Client side | Cheap | Untrusted, easily bypassed |
| Inside each service (middleware) | Full context about the request | Every team reimplements it |
| **API gateway / sidecar** | Central, language-agnostic, blocks traffic early | One more hop, needs shared state |

Most production systems put coarse limits at the **gateway** (per IP, per API key) and finer business limits (e.g. "3 password resets per day") inside the service.

```mermaid
flowchart LR
    C[Clients] --> LB[Load balancer]
    LB --> G1[API gateway + limiter]
    LB --> G2[API gateway + limiter]
    G1 <--> R[(Redis cluster<br/>counters)]
    G2 <--> R
    G1 --> S[Backend services]
    G2 --> S
    RC[(Rules config)] -.cached.-> G1
    RC -.cached.-> G2
```

## Step 3: Core components — the algorithms

### Token bucket

A bucket holds up to `capacity` tokens and refills at `rate` tokens per second. Each request removes one token; an empty bucket means reject.

* ✅ Allows short **bursts** up to capacity while enforcing the average rate. Memory is tiny: `(tokens, last_refill_ts)`.
* ✅ Used by AWS API Gateway and Stripe.
* ❌ Two parameters to tune.

```python
def allow(bucket, now, rate, capacity):
    elapsed = now - bucket.last_refill
    bucket.tokens = min(capacity, bucket.tokens + elapsed * rate)
    bucket.last_refill = now
    if bucket.tokens >= 1:
        bucket.tokens -= 1
        return True
    return False
```

### Leaky bucket

Requests enter a FIFO queue that drains at a constant rate; when the queue is full, new requests are dropped.

* ✅ Smooth, constant output rate, which is good for protecting a fragile downstream system.
* ❌ Bursts fill the queue with old requests and starve new ones.

### Fixed window counter

Count requests in `INCR key:{window_start}` with a TTL; reject when count > limit.

* ✅ Simplest and cheapest: one counter per window.
* ❌ **Boundary burst**: a client can send `limit` requests at 0:59 and another `limit` at 1:00, which is 2× the limit within one second.

### Sliding window log

Store a timestamp for every request (Redis sorted set), evict those older than the window, and count the rest.

* ✅ Exact.
* ❌ Memory grows with the request count, which is expensive at high limits.

### Sliding window counter (recommended default)

Approximate the sliding window by weighting the previous fixed window:

```
estimate = current_count + previous_count × (1 − elapsed_in_current / window)
```

* ✅ Smooths the boundary burst, needs only two counters, and is accurate to within a few percent (Cloudflare reported 0.003% error in production).

### Choosing

| Need | Algorithm |
|---|---|
| Allow bursts, simple | Token bucket |
| Constant outflow to protect a downstream | Leaky bucket |
| Cheap, approximate | Fixed window |
| Accurate, low memory | Sliding window counter |
| Exact, low volume (e.g. login attempts) | Sliding window log |

## Step 4: Scale the design

### Shared state and race conditions

With many gateway nodes, a counter must be shared. A naive read-check-write in Redis races: two nodes both read 99, both allow, and the counter ends at 100 with 101 requests admitted. Fixes:

* Use **atomic operations**: `INCR` + `EXPIRE` for fixed windows.
* Run a **Lua script** in Redis so read-modify-write for a token bucket is atomic.

### Latency

* Keep Redis in the same region or zone as the gateways. Use pipelining and connection pools.
* For very high throughput, use **local counters with periodic sync**: each node keeps an in-memory count and pushes deltas to Redis every ~100 ms. This trades accuracy for latency.

### Rules

Store rules in a config service or database. Gateways cache them in memory and refresh on change (push via pub/sub or poll).

```yaml
- domain: api
  key: api_key
  path: /v1/search
  limit: 100
  window: 60s
```

### Multi-region

Global exact limits need cross-region coordination, which is slow. Usual answer: enforce limits **per region** (split the quota) or replicate counters asynchronously and accept slight over-admission.

### Failure handling

* Redis down: **fail open** (allow) for most APIs and alert. **Fail closed** only for security-sensitive limits such as login attempts.
* Return headers so well-behaved clients back off:

```
HTTP/1.1 429 Too Many Requests
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1735689600
Retry-After: 30
```

### Beyond HTTP 429

* Drop vs queue: rejected requests may be enqueued for later processing (e.g. webhooks).
* Layered defence: network-level (L3/L4 DDoS protection) → gateway (L7) → application business rules.

## Key takeaways

* The algorithm is the easy part. **Shared atomic state, latency on the hot path, and failure mode** are the real design problems.
* The sliding window counter or token bucket in Redis with Lua is a strong default answer.
* Fail open for availability, except for security limits.

## Check your understanding

<details><summary>Why does a fixed window allow up to 2× the limit?</summary>

Counters reset at window boundaries, so a client can use the full limit at the end of one window and again at the start of the next. That puts 2× the limit within a span shorter than one window.
</details>

<details><summary>Two gateway nodes both see a counter at 99 with limit 100. What goes wrong, and how do you fix it?</summary>

Both admit a request, so 101 requests get through. Make the check-and-increment atomic: `INCR` then compare the returned value, or run the whole token-bucket update as a Redis Lua script.
</details>

<details><summary>The Redis cluster backing the limiter is unreachable. What should the gateway do?</summary>

Usually fail open (allow traffic, alert loudly) so that a limiter outage doesn't become an API outage. Security-sensitive limits, such as login brute-force protection, can fail closed.
</details>
