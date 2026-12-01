# Design a News Feed

A news feed shows each user a continuously updated, ranked list of posts from the people and pages they follow, like Facebook's News Feed or LinkedIn's home feed. The central problem is **fan-out**: one post must appear in up to millions of feeds.

## Step 1: Requirements

### Functional

* Users **publish** posts (text, images, video links).
* Users see a **feed** of posts from friends and followed accounts, ranked, with **pagination** (infinite scroll).
* New posts appear within a few seconds to a minute.

### Non-functional

* Feed reads are latency-critical: **< 200 ms p99**.
* Read-heavy: feed loads outnumber posts by ~100:1.
* Highly available. Eventual consistency is fine (a post may appear a few seconds late).

### Estimation

* 1B monthly users, 300M daily active; each loads the feed ~10×/day → **3B feed reads/day ≈ 35K/s** (peak ~100K/s).
* 50M new posts/day ≈ 600/s.
* Average 300 friends/followees → 600 posts/s × 300 = **~180K feed inserts/s** under fan-out on write.
* Feed cache: 300M users × 500 post IDs × 8 bytes ≈ **1.2 TB**, which fits in a Redis cluster.

## Step 2: APIs and data model

```
POST /v1/posts            {text, media_ids[]}            -> {post_id}
GET  /v1/feed?cursor=...&limit=20                         -> {posts[], next_cursor}
```

* **posts** (sharded by `post_id`): `post_id, author_id, text, media_refs, created_at`
* **follows** (graph store): `follower_id → followee_id`
* **feed cache** (Redis): `feed:{user_id}` = list of `(post_id, score)`, capped at ~500 entries

## Step 3: High-level design

```mermaid
flowchart LR
    U[User] --> API[API gateway]
    API --> PS[Post service] --> PDB[(Posts DB)]
    PS --> Q[[Fan-out queue]]
    Q --> FW[Fan-out workers]
    FW --> G[(Social graph)]
    FW --> FC[(Feed cache<br/>Redis)]
    API --> FS[Feed service]
    FS --> FC
    FS --> PC[(Post cache)]
    FS --> RK[Ranking service]
```

### Publishing

1. The post service stores the post and enqueues a `PostCreated` event.
2. Fan-out workers look up the author's followers and push `post_id` into each follower's feed cache list.

### Reading

1. The feed service reads the post IDs from `feed:{user_id}`.
2. It **hydrates** them: batch-gets post bodies, author profiles and like counts from caches.
3. It optionally re-ranks, then returns a page plus a cursor.

## Step 4: Deep dives

### Fan-out on write vs on read

| | Fan-out on **write** (push) | Fan-out on **read** (pull) |
|---|---|---|
| How | Insert into every follower's feed at post time | Merge followees' recent posts at read time |
| Read latency | ⚡ Fast: precomputed | Slow: N queries and a merge |
| Write cost | High; huge for celebrities | Low |
| Wasted work | Feeds of inactive users get computed | None |

**Hybrid (what Facebook and Twitter do):**

* Normal users → **push** to followers' feeds.
* **Celebrities** (followers > ~10K) → **don't fan out**. At read time, merge the user's precomputed feed with recent posts from the celebrities they follow.
* Skip pushing to inactive users; rebuild their feed on their next login.

### Ranking

Chronological order is simple. Engagement ranking scores each candidate post:

```
score = P(like) × w1 + P(comment) × w2 + P(share) × w3 − P(hide) × w4,  decayed by age
```

The usual pipeline is **candidate generation** (~1,000 posts from the feed cache and celebrity pulls) → **lightweight ranking** → **heavy ML ranking** of the top ~200 → **re-ranking** for diversity (don't show 5 posts in a row from one author) and policy.

### Pagination

Use **cursor-based** pagination (`post_id`/score of the last item), not offsets. New posts arriving at the top would otherwise shift pages and cause duplicates or gaps.

### Media

Store images and videos in object storage and serve them through a **CDN**. Posts hold only media references.

### Scaling and reliability

* Shard posts by `post_id` (Snowflake IDs give time order). Shard feed caches by `user_id`.
* The fan-out queue absorbs spikes. Workers scale horizontally and process idempotently, so duplicate events don't insert twice.
* Cache post bodies and counters. Hot posts (viral) should be replicated across cache nodes or cached locally.
* Deletes and privacy changes: filter at **hydration** time (check that the post still exists and is visible) instead of trying to purge millions of feeds.

## Key takeaways

* The core trade-off is **push vs pull fan-out**. The hybrid model, with celebrities pulled at read time, is the expected answer.
* Store **IDs** in feeds and hydrate at read time. Use cursors for pagination and a multi-stage pipeline for ranking.

## Check your understanding

<details><summary>Why not fan out on write for an account with 100M followers?</summary>

One post would cause 100M cache writes. That takes minutes to finish, delays every other fan-out job in the queue, and wastes work on inactive followers. Pull celebrity posts at read time instead.
</details>

<details><summary>A user deletes a post. How do you make sure it disappears from feeds?</summary>

Mark it deleted in the posts store and invalidate its cache entry. During hydration, the feed service drops IDs whose post is missing or invisible, so stale IDs in feed caches don't matter.
</details>
