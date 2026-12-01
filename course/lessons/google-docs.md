# Design Google Docs (Collaborative Editing)

Several people edit the same document at the same time and see each other's changes and cursors within milliseconds. Every replica must **converge** to the same text even though edits are concurrent. That's the core problem.

## Step 1: Requirements

### Functional

* Create, open and edit rich-text documents.
* **Real-time collaboration**: concurrent edits merge automatically; collaborators' cursors and presence are visible.
* Comments, sharing permissions (view/comment/edit), version history.
* Offline edits sync when the user reconnects.

### Non-functional

* Remote edits appear in **< 200 ms**.
* No lost edits; all clients converge to the same state.
* Highly available, and documents are durable.

### Estimation

* 100M DAU; most documents have 1–3 active editors at a time, a few have 100+.
* Each active editor sends a few ops/s while typing. Ops are tiny (~100 bytes).

## Step 2: Why naive approaches fail

* **Lock the document**: only one editor at a time. Unacceptable.
* **Last write wins on the whole document**: overwrites others' work.
* **Send raw positions**: Alice inserts "X" at 5 while Bob deletes at 2. Applied naively on Alice's copy, Bob's delete hits the wrong character, and the replicas diverge.

We need algorithms that **transform** or **identify** positions so concurrent ops commute.

## Step 3: Core component — OT vs CRDT

### Operational Transformation (OT) — used by Google Docs

Ops are `insert(pos, text)` and `delete(pos, len)`. When two ops are concurrent, a **transform function** adjusts one against the other:

```
A = insert(5, "X"), B = delete(2, 1)   (concurrent)
transform(A, B) → insert(4, "X")       # B removed a char before position 5
```

A **central server** puts all ops in a single order (revision numbers). A client sends ops tagged with the revision it was based on. The server transforms them against any ops committed since then, assigns the next revision, and broadcasts. Clients transform incoming ops against their own pending local ops.

* ✅ Compact ops, mature, and a server-ordered history makes versioning easy.
* ❌ Needs a central sequencer per document, and transform functions are subtle to get right.

### CRDTs — used by Figma (partly), Yjs and Automerge

Each character gets a **unique, ordered ID** (e.g. `(site_id, counter)` placed in a sequence such as RGA, Logoot or YATA). Inserts reference neighbour IDs and deletes mark tombstones. All operations commute, so replicas converge in any delivery order, without a central server.

* ✅ Works peer-to-peer and offline-first; merges are simple.
* ❌ Metadata overhead (IDs and tombstones) needs garbage collection.

| | OT | CRDT |
|---|---|---|
| Ordering | Central server | Any order |
| Offline / P2P | Harder | Natural |
| Metadata | Small | Larger |
| Used by | Google Docs, Etherpad | Yjs, Automerge, Figma-style |

**Interview default**: OT with a per-document server (what Google Docs does), or a CRDT if offline-first is a key requirement.

## Step 4: Architecture

```mermaid
flowchart LR
    C1[Client A] <-->|WebSocket| GW[WebSocket gateway]
    C2[Client B] <-->|WebSocket| GW
    GW --> R{Router<br/>doc_id → session server}
    R --> SS[Collaboration session server<br/>owns doc in memory, OT]
    SS --> OL[(Operation log<br/>append-only)]
    SS --> SN[(Snapshots)]
    SS --> PR[(Presence / cursors<br/>Redis pub/sub)]
    API[Doc API: list, share, comments] --> MDB[(Metadata DB)]
```

* **WebSocket gateway**: keeps persistent connections and routes by `doc_id`.
* **Session server**: exactly **one owner per active document** (consistent hashing on `doc_id`, with a lease in ZooKeeper/etcd). It holds the current state in memory, sequences and transforms ops, appends them to the **op log**, and broadcasts them.
* **Op log + snapshots**: the durable source of truth. To load a doc, read the latest snapshot and replay subsequent ops. Snapshot every N ops.
* **Presence/cursors**: ephemeral and lossy. Broadcast through pub/sub; they are never persisted.
* **Metadata service**: titles, ACLs, sharing, comments (anchored to text ranges that are transformed like ops).

## Deep dives

### Failover

If a session server dies, its lease expires and another server takes over the document. It rebuilds state from the snapshot plus the op log. Clients reconnect and resend unacknowledged ops, which are idempotent thanks to client op IDs.

### Offline editing

The client queues local ops with their base revision. On reconnect it sends them; the server transforms them against everything that happened in between. Long offline sessions with heavy edits are where CRDTs shine.

### Version history

The op log *is* the history. Group ops into versions per time window or author, and render diffs by replaying between snapshots.

### Permissions

Check ACLs when the WebSocket opens and re-check on changes. If access is revoked, push a message and close the session.

## Key takeaways

* Concurrent edits need **OT** (central ordering + transforms) or **CRDTs** (commutative ops with unique IDs).
* Route each document to **one session server** that sequences ops. Persist an **append-only op log + snapshots**.
* Presence is ephemeral (pub/sub). Document state is durable (op log).

## Check your understanding

<details><summary>Why does Google Docs need a single server per document under OT?</summary>

OT is easiest to get right when there's one total order of operations. The server assigns revision numbers and transforms each incoming op against ops committed since its base revision. Without a single sequencer, you'd need much more complex transform properties for convergence.
</details>

<details><summary>Why not persist cursor positions to the database?</summary>

They change constantly, are only meaningful while a user is connected, and losing one is harmless. Broadcasting them through in-memory pub/sub avoids heavy write load.
</details>
