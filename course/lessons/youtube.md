# Design YouTube

A video platform lets creators upload videos and lets viewers stream them smoothly on any device and network. The hard parts are the **upload and transcoding pipeline** and **delivering petabytes of video** cheaply with fast start times.

## Step 1: Requirements

### Functional

* Upload videos (up to several GB).
* Stream videos on web, mobile and TV, with quality that adapts to bandwidth.
* Search, view counts, likes and comments, recommendations (briefly).

### Non-functional

* Highly available, with **fast start** (< 2 s to first frame) and minimal rebuffering.
* Uploads are durable and processed within minutes.
* Massively read-heavy: views vastly outnumber uploads.

### Estimation

* 2B monthly users, 1B views/day ≈ **12K view starts/s**.
* 500 hours of video uploaded per minute ≈ 720K hours/day.
* Storage: 1 hour ≈ 1 GB original + ~2 GB of encoded renditions ≈ **2 PB/day** before replication.
* Egress: 12K concurrent starts × average 3 Mbps × average 10-minute watch time → tens of **Tbps**. This must come from **CDNs and edge caches**.

## Step 2: APIs

```
POST /v1/videos/uploads           {title, size}  -> {upload_id, part_urls[]}   # resumable, multipart
POST /v1/videos/uploads/{id}/complete            -> {video_id}
GET  /v1/videos/{id}                             -> {metadata, manifest_url}
GET  /v1/search?q=
```

## Step 3: High-level design

```mermaid
flowchart LR
    Cr[Creator] -->|multipart upload| RAW[(Object storage<br/>raw)]
    RAW --> TQ[[Transcode queue]]
    TQ --> TW[Transcoding workers<br/>DAG]
    TW --> ENC[(Object storage<br/>segments + manifests)]
    ENC --> CDN[CDN / edge caches]
    TW --> MD[(Metadata DB)]
    V[Viewer] --> API[API] --> MD
    V -->|HLS/DASH segments| CDN
```

### Upload pipeline

1. **Resumable multipart upload** straight to object storage (chunks of ~5–10 MB, each retryable).
2. On completion, a job enters the transcode queue.
3. **Transcoding DAG**:
   * Split the video into ~2–10 s chunks at keyframes and transcode them **in parallel** across workers.
   * Produce a **bitrate ladder**: 144p … 1080p … 4K in H.264, VP9 and AV1, depending on popularity.
   * Package segments as **HLS/DASH** with manifests. Extract audio tracks, thumbnails and captions (speech-to-text).
   * Run moderation and copyright (fingerprint) checks.
4. Metadata status becomes `ready` and the video is published.

### Playback — adaptive bitrate streaming

The player downloads a **manifest** listing renditions, then fetches short segments one at a time. It measures throughput and buffer level and switches quality per segment. Start low for a fast start, then ramp up.

## Step 4: Deep dives

### Video delivery and CDN strategy

* **Popular videos** (a small fraction of the catalog gets most views) are cached at edge PoPs, often in appliances placed inside ISPs (Google Global Cache, Netflix Open Connect).
* **Long-tail videos** are served from regional origin caches or directly from storage.
* Pre-position trending videos to the edge before peak hours.
* Encode only popular videos in expensive codecs (AV1). Long-tail videos get H.264 only, which saves compute.

### Metadata storage

* Video metadata (title, owner, status, renditions) lives in a sharded relational DB or Vitess (YouTube built Vitess for this) and is heavily cached.
* Comments go in a wide-column store keyed by `video_id`.

### View counts

Counting billions of views exactly in real time is expensive. Stream view events into Kafka, aggregate them in windows (Flink/Spark), and write periodic counts. Display approximate counts, and filter bots before counting.

### Search and recommendations

* Search: index titles, descriptions, captions and tags in a search engine. Rank by relevance and engagement.
* Recommendations: candidate generation (embeddings, co-watch) → ranking model → home page and "Up next". This is its own large system.

### Cost and reliability

* Transcoding is the largest compute cost. Use spot/preemptible instances, because chunk jobs are idempotent and retryable.
* Keep raw originals in cold storage for re-encoding with future codecs.
* Multi-region object storage; the CDN fails over between PoPs.

## Key takeaways

* Upload: **resumable multipart → queue → parallel chunked transcoding DAG → HLS/DASH segments**.
* Playback: **adaptive bitrate streaming over a CDN**. Video bytes never touch app servers.
* Popularity drives everything: edge caching, codec choice and storage tier.

## Check your understanding

<details><summary>Why split a video into chunks before transcoding?</summary>

Chunks can be transcoded in parallel on many workers, which cuts processing time from hours to minutes. A failed chunk can be retried alone, which makes cheap preemptible machines safe to use.
</details>

<details><summary>How does a player decide which quality to play?</summary>

It reads the manifest's rendition list, then estimates bandwidth from recent segment download times and checks its buffer level. Before each segment it picks the highest bitrate it can sustain without draining the buffer.
</details>
