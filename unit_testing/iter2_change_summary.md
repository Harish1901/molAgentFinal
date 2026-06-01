# iter2.toml Change Summary
*Generated: 2026-05-29*

## Why iter2 was needed

Iteration 1 produced a single candidate (`iter_0_cand_1`) with the following results:

| Metric | iter1 result | Target |
|--------|-------------|--------|
| RMSD mean | 0.78 nm | < 0.30 nm |
| GB ΔTotal | 0.00 kJ/mol | < 0 kJ/mol |
| PB ΔTotal | +0.61 kJ/mol | < 0 kJ/mol |
| Claude score | 25 / 100 | > 60 / 100 |
| Gemini score | 5 / 100 | > 60 / 100 |

Root causes identified by both LLMs:
- Excessive steric bulk — polycyclic, heavily branched aliphatic core
- Too lipophilic — poor aqueous solubility and desolvation penalty
- No polar functional groups — missing H-bond donors and acceptors for specific binding

---

## Global parameter changes

| Parameter | iter1 | iter2 | Reason |
|-----------|-------|-------|--------|
| `use_checkpoint` | `false` | `true` | Continue learning from iter1 agent; don't discard prior training |
| `agent_file` | `linkinvent.prior` | `RL_calcImidazoleButane.chkpt` | Warm-start from iter1 final checkpoint |
| `tb_logdir` | `TensorBoard_RL` | `TensorBoard_RL_2` | Separate TensorBoard run for clean comparison |
| `json_out_config` | `candidates.json` | `iter2_candidates.json` | Avoid overwriting iter1 output |
| `sigma` | 64 | 192 | Sharper reward gradient — tighter constraints need steeper learning signal |

---

## Diversity filter changes

| Parameter | iter1 | iter2 | Reason |
|-----------|-------|-------|--------|
| `minscore` | 0.4 | 0.5 | Only memorise scaffolds with genuinely better quality |
| `bucket_size` | 25 | 20 | Fewer slots per scaffold → forces more chemically distinct linker exploration |

---

## Stage termination changes

| Parameter | iter1 | iter2 | Reason |
|-----------|-------|-------|--------|
| `chkpt_file` | `RL_calcImidazoleButane.chkpt` | `RL_iter2.chkpt` | New output checkpoint; feeds into iter3 as `agent_file` |
| `max_score` | 0.6 | 0.65 | Aim for slightly higher overall quality |
| `min_steps` | 25 | 30 | More warm-up before termination check |
| `max_steps` | 200 | 300 | More exploration needed with tighter scoring constraints |

---

## Scoring component changes

### 1. Rotatable Bonds

| Field | iter1 | iter2 | Reason |
|-------|-------|-------|--------|
| `weight` | 0.7 | 0.6 | Slightly de-emphasised; shape now handled by MW |
| `transform.high` | 8 | 6 | Tighter cutoff — penalise > 6 rotatable bonds earlier |

### 2. Molecular Weight

| Field | iter1 | iter2 | Reason |
|-------|-------|-------|--------|
| `weight` | 0.5 | 0.7 | MW is the best proxy for steric bulk — most critical structural issue |
| `transform.high` | 500.0 Da | 400.0 Da | Tighter upper bound; iter1 candidate was 344 Da but still too bulky volumetrically |
| `transform.low` | 200.0 Da | 180.0 Da | Allow slightly smaller polar molecules |
| `transform.coef_div` | 500.0 | 400.0 | Must match `transform.high` |

### 3. H-Bond Donors

| Field | iter1 | iter2 | Reason |
|-------|-------|-------|--------|
| `weight` | 0.8 | 0.9 | Most critical feedback item from both LLMs |

### 4. H-Bond Acceptors ← **NEW in iter2**

Not present in iter1 at all.

| Field | iter2 value | Reason |
|-------|-------------|--------|
| `weight` | 0.9 | Matches donor weight — equally important for polar binding |
| `transform.type` | `double_sigmoid` | Reward 1–7 acceptors; penalise zero (too lipophilic) or > 7 (too hydrophilic) |
| `transform.high` | 7.0 | Lipinski upper limit |
| `transform.low` | 1.0 | Require at least one acceptor |

### 5. Number of Rings

| Field | iter1 | iter2 | Reason |
|-------|-------|-------|--------|
| `weight` | 0.5 | 0.6 | Slightly raised to enforce ring count limit |
| `transform.high` | 4 | 3 | Fewer rings = less polycyclic bulk |
| `transform.k` | 0.4 | 0.5 | Steeper sigmoid = harder cutoff on ring count |

### 6. Aromatic Rings — **unchanged**

Kept identical to iter1. LLM feedback was to keep the imidazole motif and improve the linker, not remove the aromatic ring.

### 7. Heteroatom Count

| Field | iter1 | iter2 | Reason |
|-------|-------|-------|--------|
| `weight` | 0.4 | 0.8 | Major increase — directly addresses lipophilicity feedback |
| `transform.type` | `reverse_sigmoid` | `double_sigmoid` | Actively reward 2–6 heteroatoms instead of just penalising > 8 |
| `transform.high` | 8 | 6.0 | More than 6 heteroatoms → too polar |
| `transform.low` | — | 2.0 | Fewer than 2 → too lipophilic; enforces minimum polarity |

### 8. SA Score — **unchanged**

Kept as the anchor component at `weight = 1`. Ensures all generated molecules remain synthesisable.

### 9. QED (Drug-Likeness) ← **NEW in iter2**

Not present in iter1.

| Field | iter2 value | Reason |
|-------|-------------|--------|
| `weight` | 0.5 | Soft guide — avoids double-penalising properties already scored individually |
| Purpose | Combined MW, cLogP, HBD, HBA, PSA, rings, alerts | Gemini explicitly flagged poor overall drug-likeness |

---

## Components added vs removed

| Component | Status |
|-----------|--------|
| `HBondAcceptors` | **Added** — critical gap identified in iter1 |
| `QED` | **Added** — holistic drug-likeness signal |
| All iter1 components | **Retained** — no components removed |

---

## How to run iter2

```bash
cd /Users/hanandan/Projects/molResearch/unit_testing
reinvent -l iter2.log iter2.toml
```

Output files produced:
- `summary_*.csv` — candidate molecules with scores
- `RL_iter2.chkpt` — checkpoint to use as `agent_file` in iter3
- `iter2_candidates.json` — REINVENT JSON output config copy
- `TensorBoard_RL_2/` — TensorBoard logs

---

## What to feed into iter3

After running iter2 through the full NodeTester pipeline:

1. Set `agent_file = "RL_iter2.chkpt"` in iter3.toml
2. Review LLM composite scores — if still < 50, tighten MW or raise HBAcceptors `transform.low`
3. If GB/PB remain positive, consider adding a `TanimotoDistance` component seeded with known fentanyl-binding scaffolds
4. If RMSD remains > 0.30 nm, the issue is likely system preparation or simulation length, not the TOML scoring
