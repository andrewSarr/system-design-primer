# Design Instagram

Instagram is a photo and video sharing service: users upload media, follow others, and browse a feed. It combines a **media pipeline** (upload, process, store, deliver) with a **social feed** (see the News Feed lesson).

## Step 1: Requirements

### Functional

* Upload photos and short videos with captions.
* Follow and unfollow users.
* Home feed of posts from followed users; profile page with a user's posts.
* Like and comment.

### Non-functional

* Highly available; feed load < 300 ms; images appear quickly worldwide.
* Uploads must be **durable**: never lose a photo.
* Read-heavy: views far outnumber uploads.

### Estimation

* 500M DAU, 100M uploads/day ≈ **1,200 uploads/s**.
* Average photo 2 MB original plus resized variants ≈ 3 MB → **300 TB/day** of new storage, ~110 PB/year (before replication).
* Feed views: 500M × 20/day = 10B/day ≈ **115K/s**. Image fetches are much higher and are served by the CDN.

## Step 2: APIs

```
POST /v1/media/upload-url        -> {upload_url, media_id}     # pre-signed URL
POST /v1/posts  {media_ids[], caption}                         -> {post_id}
GET  /v1/feed?cursor=            -> {posts[], next_cursor}
GET  /v1/users/{id}/posts?cursor=
POST /v1/posts/{id}/like
```

## Step 3: High-level design

```mermaid
flowchart LR
    App[Mobile app] -->|1 get upload URL| API[API servers]
    App -->|2 upload bytes| OS[(Object storage<br/>originals)]
    OS -->|3 event| MP[Media processing<br/>resize / transcode]
    MP --> OS2[(Object storage<br/>variants)]
    OS2 --> CDN[CDN]
    App -->|4 create post| API
    API --> MDB[(Metadata DB)]
    API --> Q[[Fan-out queue]] --> FC[(Feed cache)]
    App -->|view images| CDN
```

### Upload flow

1. The client asks the API for a **pre-signed upload URL**.
2. The client uploads directly to object storage (S3/GCS). Large files bypass the app servers and uploads can resume.
3. An object-created event triggers **media processing**: strip EXIF location data, produce sizes (150 px thumbnail, 640 px, 1080 px), convert to WebP/AVIF, transcode video to HLS renditions, and run content moderation.
4. The client creates the post. The post becomes visible once processing reaches `ready`.

### Data model

* **users**, **posts** (`post_id, user_id, caption, media[], created_at`), **follows**, **likes**, **comments**.
* Use a relational DB sharded by `user_id` for users and posts. The profile page is "all posts by user X", so co-locating a user's posts on one shard makes it a single-shard query.
* Store likes and comments in a wide-column store (Cassandra) keyed by `post_id`. Keep **like counts** as separate counters, cached in Redis.

## Step 4: Deep dives

### Feed

Same hybrid fan-out as the News Feed lesson: push post IDs into followers' feed caches, and pull posts from celebrities at read time. Rank the candidates.

### Serving images fast

* All media is served by a **CDN** with long cache TTLs. Media is immutable: a new edit gets a new URL.
* The client requests the right size for the screen. Use progressive loading: show a tiny blurred placeholder (BlurHash) first.
* Prefetch the next few feed images.

### Storage tiers

Recent media is hot; old media is rarely viewed. Move originals and old variants to cheaper tiers (S3 Infrequent Access or Glacier). Recompute rarely used sizes on demand.

### Counters at scale

A viral post can get millions of likes per minute. Don't `UPDATE posts SET likes = likes + 1` on one row. Instead:

* Write like events to a log or queue and aggregate them in batches.
* Use **sharded counters**: N sub-counters summed on read, cached.

### Search and explore

Index users, hashtags and captions in Elasticsearch. Explore is a recommendation system: candidate generation from embeddings and engagement, then ranking.

### Reliability

* Replicate object storage across zones; it's the source of truth for media.
* Idempotent upload and post creation (client-generated request IDs) prevent duplicate posts when retries happen.

## Key takeaways

* Separate the **media plane** (pre-signed upload → async processing → CDN) from the **metadata plane** (posts, graph, feed).
* Shard by `user_id` for profile queries, fan out post IDs for the feed, and use sharded counters for likes.

## Check your understanding

<details><summary>Why upload to object storage with a pre-signed URL instead of through the API servers?</summary>

It keeps large binary transfers off the app servers, so they don't tie up threads or bandwidth. Storage handles scaling, resumable and multipart uploads, and durability. The API only issues short-lived signed URLs.
</details>

<details><summary>How do you count likes for a post receiving 50K likes/second?</summary>

Avoid a single hot row. Buffer like events and apply aggregated increments, or use sharded counters (e.g. 100 sub-counters chosen at random, summed on read) with a cached total.
</details>
