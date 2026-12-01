# Design a Proximity Service (Yelp)

A proximity service answers "what's near me?": restaurants, gas stations, drivers. Yelp, Google Maps' nearby search and Uber's driver matching all depend on it. The challenge is **indexing 2D locations** so that radius queries are fast.

## Step 1: Requirements

### Functional

* Search businesses within a **radius** (500 m – 20 km) of a location, with filters (category, open now) and sorting by distance or rating.
* View business details, reviews and photos.
* Business owners add or update listings. Changes may take minutes to show up.

### Non-functional

* Low-latency search: **< 200 ms**.
* Read-heavy: searches far outnumber listing updates.
* Highly available; scales with peak traffic (lunch time, weekends).

### Estimation

* 100M DAU × 5 searches/day = 500M/day ≈ **6K QPS** (peak ~20K).
* 200M businesses × ~1 KB metadata = **200 GB**. The geospatial index (ID + lat/lng ≈ 24 bytes) is only ~5 GB and **fits in memory**.

## Step 2: APIs

```
GET /v1/search/nearby?lat=..&lng=..&radius=2000&category=cafe&cursor=   -> {businesses[], next}
GET /v1/businesses/{id}
POST/PUT/DELETE /v1/businesses/{id}            # owner updates
```

## Step 3: High-level design

```mermaid
flowchart LR
    U[User] --> LB[Load balancer]
    LB --> LBS[Location-based service<br/>stateless, read-only]
    LB --> BS[Business service]
    LBS --> GI[(Geo index<br/>in-memory / Redis replicas)]
    LBS --> BC[(Business cache)]
    BS --> DB[(Business DB<br/>primary + replicas)]
    DB -->|nightly / CDC| GI
```

* **Location-based service (LBS)**: stateless and read-only. It finds the business IDs near a point, then hydrates details from cache.
* **Business service**: CRUD on listings, written to the primary DB. The geo index is rebuilt or updated asynchronously.

## Step 4: Deep dive — geospatial indexing

A naive `WHERE lat BETWEEN … AND lng BETWEEN …` can only use an index on one dimension, so it scans a huge strip. We need a structure that maps 2D proximity to something indexable.

### Option 1: Geohash

Recursively split the world into a 32-way grid and encode each cell as a base32 string. Longer prefix = smaller cell.

| Length | Cell size |
|---|---|
| 4 | ~39 km × 20 km |
| 5 | ~4.9 km × 4.9 km |
| 6 | ~1.2 km × 0.6 km |

* Nearby points usually share a prefix, so `WHERE geohash LIKE '9q8yy%'` works on an ordinary B-tree index.
* **Edge problem**: two points close together across a cell boundary can have totally different prefixes. Always query the **cell plus its 8 neighbours**.
* Choose the precision from the radius. If too few results come back, drop a character to widen the search.

### Option 2: Quadtree

An in-memory tree that splits any cell with more than K businesses (e.g. 100) into 4 children. Dense cities get deep, small cells; oceans stay as single big cells.

* ✅ Adapts to density, and k-nearest queries are natural.
* ❌ Each server must build the tree at startup (minutes for 200M points), and updates are harder.

### Option 3: Google S2 / Uber H3

Project the sphere onto cells along a Hilbert curve (S2) or hexagons (H3). They give better region coverage and uniform neighbours. Used by Google Maps, Tinder and Uber.

### Comparison

| | Geohash | Quadtree | S2/H3 |
|---|---|---|---|
| Storage | DB column + index | In-memory tree | Cell IDs in DB/index |
| Density-adaptive | ❌ fixed grid | ✅ | ✅ (multi-resolution) |
| Updates | Easy | Harder | Easy |
| Complexity | Low | Medium | Medium–high |

**Interview default**: geohash stored in a `geohash_index(geohash, business_id)` table or Redis `GEOADD`/`GEOSEARCH` (which uses geohash internally), replicated for reads.

## Scaling

* The index (~5 GB) fits on one machine, so **replicate rather than shard** it. Add read replicas as QPS grows.
* Shard the business details DB by `business_id`, and cache hot businesses.
* Multi-region deployment puts data close to users, and laws may require keeping certain data in-region.
* Filtering ("open now", category): fetch candidates from the geo index, then filter and rank in the LBS. Or keep per-category indexes for very common filters.

### Moving objects (Uber drivers, friends nearby)

When points move every few seconds, rebuilding the index is too slow. Keep driver locations in an in-memory store keyed by cell (e.g. `cell → set of driver IDs` in Redis), update them on each location ping, and expire stale entries with TTLs.

## Key takeaways

* Turn 2D proximity into a 1D indexable key: **geohash, quadtree or S2/H3**.
* Always query **neighbouring cells** to handle boundaries.
* For static businesses, the index is small, so replicate it in memory. Moving objects need a separate fast-update store.

## Check your understanding

<details><summary>Why search the 8 neighbouring geohash cells as well as the user's own cell?</summary>

A user near the edge of a cell may be closer to businesses in the adjacent cell, whose geohash shares a shorter or even no common prefix. Searching only the current cell misses them.
</details>

<details><summary>Should the geospatial index be sharded?</summary>

Usually not for business search. At around 5 GB it fits in memory, so replicate it for read throughput. Sharding by geography creates hot shards (big cities) and makes queries that cross shard boundaries complex.
</details>
