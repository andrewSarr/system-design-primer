# Design Quora

Quora is a question-and-answer platform. Users ask questions, write answers, upvote, follow topics and people, and read a personalized feed. It combines a **content store**, a **ranking problem** (which answer goes first?), **search** (find duplicates before asking), and a **feed**.

## Step 1: Requirements

### Functional

* Post questions (with topics) and answers (rich text, images).
* Upvote/downvote answers; comment.
* Follow topics, questions and users. A home feed shows relevant questions and answers.
* Search questions, and suggest **similar existing questions** while the user types a new one.

### Non-functional

* Read-heavy: about 1 write per 100+ reads. Page loads < 300 ms.
* Highly available, with eventual consistency for votes and counts.
* Good ranking quality: the best answer first.

### Estimation

* 300M MAU, 50M DAU; 1M questions and 3M answers/day.
* Reads: 50M × 30 page views ≈ 1.5B/day ≈ **17K QPS**.
* Storage: 4M posts/day × 5 KB ≈ 20 GB/day of text (media goes to object storage and the CDN).

## Step 2: APIs and data model

```
POST /v1/questions   {title, body, topic_ids[]}       -> {question_id}
GET  /v1/questions/{id}?answers_cursor=               -> question + ranked answers
POST /v1/questions/{id}/answers {body}
POST /v1/answers/{id}/vote {value: +1|-1|0}
GET  /v1/feed?cursor=
GET  /v1/search?q=     GET /v1/questions/similar?title=
```

* **questions**(`id, author_id, title, body, created_at, answer_count, follower_count`)
* **answers**(`id, question_id, author_id, body, upvotes, downvotes, score, created_at`), sharded by `question_id` so a question page reads one shard
* **votes**(`user_id, answer_id, value`), which stops double voting
* **topics**, **follows**(user → topic/user/question)

Quora famously runs on **sharded MySQL** with heavy **memcached** caching.

## Step 3: High-level design

```mermaid
flowchart LR
    U[User] --> CDN[CDN] --> LB[Load balancer] --> WEB[Web / API servers]
    WEB --> CACHE[(Memcached / Redis)]
    WEB --> QS[Q&A service] --> DB[(Sharded MySQL)]
    WEB --> FS[Feed service] --> FC[(Feed cache)]
    WEB --> SS[Search service] --> ES[(Search index)]
    DB -->|CDC events| K[[Kafka]]
    K --> IDX[Indexer] --> ES
    K --> RK[Ranking / ML jobs]
    K --> FO[Fan-out workers] --> FC
    K --> NS[Notification service]
```

Every write emits an event (via change data capture or an outbox table). Search indexing, feed fan-out, notifications and ranking updates all happen **asynchronously** from these events.

## Step 4: Deep dives

### Answer ranking

Sorting by raw upvotes favours old answers and is easy to game. A better score combines:

* **Vote quality**: the Wilson score lower bound of upvote ratio (handles few votes), and votes weighted by the voter's expertise in the topic.
* **Author credibility** in that topic.
* **Content features**: length, formatting, an ML quality model.
* **Freshness** decay, so new good answers can rise.

Recompute the score asynchronously when votes arrive (batched), store it in `answers.score`, and index `(question_id, score)` for ranked reads.

### Similar question detection

* As the user types a title, query the search index (BM25), plus a **semantic search** on sentence embeddings using an approximate nearest-neighbour index (FAISS/HNSW).
* Offline: cluster near-duplicates and let moderators merge them, with redirects to the canonical question.

### Feed

Candidates: new questions in followed topics, answers from followed people, answers to followed questions, and trending content. Use **pull + rank** per request (followed topics can be huge), with precomputed candidate lists cached per topic. An ML model ranks candidates by predicted engagement.

### Votes and counters at scale

* `votes` has a unique key on `(user_id, answer_id)`, so votes are idempotent.
* Increment counters asynchronously and in batches. Use cached counts for display.

### Caching

* Question pages are mostly the same for every viewer: cache the rendered fragments or data per question, and invalidate on new answers or edits.
* Personalized parts (whether *you* upvoted) are fetched separately and merged in.

### Spam and moderation

ML classifiers run on new content in the event pipeline. Rate-limit new accounts and collapse low-quality answers.

## Key takeaways

* Shard Q&A data by **question_id** so a question page hits one shard, and cache aggressively.
* Use an **event stream** to drive search indexing, feed, notifications and ranking asynchronously.
* Rank answers with vote quality, expertise and freshness, not raw vote counts.

## Check your understanding

<details><summary>Why shard answers by question_id rather than author_id?</summary>

The dominant query is "show question X with its ranked answers". Co-locating all answers to a question makes that a single-shard indexed read. Author profile pages ("all answers by user Y") are rarer and can use a secondary index or a separate denormalized table.
</details>

<details><summary>Why use the Wilson lower bound instead of the upvote ratio?</summary>

An answer with 1/1 upvotes has a 100% ratio but almost no evidence. The Wilson lower bound estimates the true ratio conservatively given the sample size, so 90/100 ranks above 1/1.
</details>
