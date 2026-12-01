# Design a Distributed Key-Value Store

A key-value store maps keys to opaque values with `put(key, value)` and `get(key)`. Amazon Dynamo, Cassandra, Riak and DynamoDB are the classic examples. This design shows most of distributed storage in one problem: partitioning, replication, consistency, failure detection and repair.

## Step 1: Requirements

### Functional

* `put(key, value)` and `get(key)`. Values are small (< 10 KB).
* Optional: `delete(key)`, TTL.

### Non-functional

* **Scales horizontally** to billions of keys and petabytes; nodes can be added or removed.
* **Highly available** for writes even during node or network failures ("always writable" shopping cart).
* **Tunable consistency**: callers choose between latency and freshness.
* Low latency: single-digit milliseconds at p99.

### CAP choice

Network partitions will happen, so we must pick between C and A during one. This design follows Dynamo: **AP with eventual consistency**, with tunable quorums that can approach strong consistency when needed.

## Step 2: High-level design

```mermaid
flowchart LR
    C[Client] --> CO[Coordinator node<br/>any node]
    CO -->|replica 1| N1[(Node A)]
    CO -->|replica 2| N2[(Node B)]
    CO -->|replica 3| N3[(Node C)]
    N1 <-. gossip .-> N2
    N2 <-. gossip .-> N3
```

Every node is identical (no leader). A client sends a request to any node, which acts as **coordinator** and forwards it to the replicas that own the key.

## Step 3: Core components

### Partitioning — consistent hashing

Hash keys onto a ring (`0 … 2^128`). Each node owns the range between its predecessor and itself. Adding or removing a node moves only ~`1/N` of the keys.

**Virtual nodes**: each physical node takes ~100–256 positions on the ring. This evens out load and lets more powerful machines own more ranges.

### Replication

Store each key on **N** nodes (typically N = 3): the owner plus the next N−1 *distinct physical* nodes clockwise, ideally in different racks or availability zones. This list is the key's **preference list**.

### Quorum consistency

With N replicas, a write waits for **W** acknowledgements and a read waits for **R** responses.

| Setting | Effect |
|---|---|
| `R + W > N` | Read and write sets overlap, so reads see the latest acknowledged write (assuming no sloppy quorum) |
| `W = 1` | Fast writes, weaker durability |
| `R = 1` | Fast reads, possibly stale |
| `N=3, R=2, W=2` | Common balanced default |

### Versioning and conflicts

Concurrent writes to different replicas can diverge. Options:

* **Last-write-wins (LWW)** using timestamps: simple, but can silently drop writes because of clock skew. Cassandra uses this.
* **Vector clocks**: each version carries `{node: counter}`. If neither clock dominates, the versions are **siblings**; return both to the client to merge (Dynamo's shopping cart unions items).
* **CRDTs**: data types that merge automatically (counters, sets).

### Storage engine (per node)

Write-heavy workloads favour an **LSM tree**:

1. Append writes to a **commit log** (durability), then insert them into an in-memory **memtable**.
2. When full, flush the memtable to an immutable sorted **SSTable** on disk.
3. Reads check memtable → **Bloom filters** → SSTables. Background **compaction** merges SSTables and drops overwritten or deleted (tombstoned) keys.

## Step 4: Handling failures and scale

### Failure detection — gossip

Each node periodically exchanges heartbeat tables with a few random peers. If a node's heartbeat hasn't increased for a while, peers mark it down. No central monitor is needed.

### Temporary failures — sloppy quorum and hinted handoff

If a replica is down, the coordinator writes to the next healthy node on the ring with a **hint** ("this belongs to node B"). When B recovers, the hint is handed back. Writes stay available at the cost of strict quorum overlap.

### Permanent failures — anti-entropy with Merkle trees

Replicas compare **Merkle trees** (hash trees over key ranges). Matching roots mean identical data. Otherwise they descend only into differing subtrees, so they exchange just the keys that differ.

### Read repair

When a read finds a stale replica among its R responses, the coordinator writes back the newest version.

### Adding nodes

A new node claims virtual-node positions and streams those ranges from their current owners. Membership changes spread by gossip.

```mermaid
flowchart TB
    W[Write path] --> CL[Commit log] --> MT[Memtable] -->|flush| SS[SSTables]
    R[Read path] --> MT
    R --> BF[Bloom filters] --> SS
    SS -->|compaction| SS
```

## Summary of techniques

| Problem | Technique |
|---|---|
| Partitioning | Consistent hashing with virtual nodes |
| High availability for writes | Sloppy quorum, hinted handoff |
| Tunable consistency | N / R / W quorums |
| Conflict resolution | Vector clocks, LWW or CRDTs |
| Temporary failures | Hinted handoff |
| Permanent failures | Merkle-tree anti-entropy |
| Failure detection, membership | Gossip protocol |
| Fast writes | LSM tree storage engine |

## Check your understanding

<details><summary>With N=3, which (R, W) settings guarantee that a read overlaps the latest write?</summary>

Any with R + W > 3: (2,2), (1,3), (3,1). (1,1) and (1,2) do not.
</details>

<details><summary>Why use virtual nodes instead of one ring position per server?</summary>

With few positions, the arcs between servers vary a lot in size, causing hot spots. When a node fails, its whole range lands on one neighbour. Many small virtual ranges spread load evenly and spread recovery across all nodes.
</details>

<details><summary>What does a Merkle tree save during anti-entropy?</summary>

Bandwidth. Replicas compare hashes from the root down and only transfer the key ranges whose hashes differ, instead of the whole dataset.
</details>
