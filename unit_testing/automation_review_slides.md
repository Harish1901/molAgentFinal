# Agent Automation Review — Phase 1
*Prepared from `node_tester.py` codebase · Date: 2026-05-25*

---

## SECTION 1 — CURRENT STATE: What Have We Actually Automated?

---

### Slide 1-A — Pipeline Architecture Overview

**9 sequential nodes; fully orchestrated in Python (`NodeTester`)**

| Node | Name | Tool |
|------|------|------|
| 1 | `reinvent4_generate` | REINVENT4 + CSV filtering |
| 2 | `acpype_forcefield` | ACPYPE (GROMACS topology) |
| 3 | `prepare_system` | mergeGro.py + topologyPrep.py + GROMACS prep |
| 4 | `run_gromacs` | GROMACS MD (EM → NVT → NPT → Production) |
| 5 | `analyze_outputs` | gmx make_ndx + gmx_MMPBSA |
| 6 | `parse_results` | Custom `parse_results.py` (MD_RESULTS.dat parser) |
| 7 | `evaluate_candidate` | Claude (Anthropic) + Gemini (Google) LLM scoring |
| 8 | `rank_candidates` | Weighted composite score; CSV metrics log |
| 9 | `refine_design` | Claude/Gemini generates next-round guidance text |

**Key properties:**
- Nodes pass `candidates` list in-memory; each writes to `nodeN_op/` for auditability.
- Parallel execution via `ThreadPoolExecutor` (configurable `max_concurrent_workers`).
- Full pipeline can be triggered with a single `python node_tester.py` invocation.
- `config.json` controls candidate count, worker count, and LLM model selection.

---

### Slide 1-B — What Is End-to-End Automated

**Fully automated (no human touch required once started):**

1. **Molecule generation** — REINVENT4 runs via subprocess, `summary.csv` is parsed, candidates filtered by MW (200–700 Da), rotatable bonds (≤10), and validity flag; top-N selected by score.
2. **Force-field parameterization** — ACPYPE runs per SMILES, GMX files (`.gro`, `.top`, `.itp`) copied to candidate directories; runs in parallel.
3. **System preparation** — Full 7-sub-step sequence per candidate:
   - Ligand–sensor merge (`mergeGro.py`)
   - Sensor–ligand distance calculation and logging to CSV
   - Box creation (`editconf`)
   - Topology assembly (`topologyPrep.py`)
   - Solvation, ion addition, EM `.tpr` build, energy minimization, NVT, NPT
4. **Production MD** — `grompp` + `mdrun` for production run (`md_0_10`); `.xtc` conversion; RMSD calculation; per-candidate **and** combined RMSD plots saved automatically.
5. **Binding-energy analysis** — Index file generated (`make_ndx`), `gmx_MMPBSA` run; results written to `MD_RESULTS.dat` / `FINAL_RESULTS.csv`.
6. **Result parsing** — Structured extraction of GB/PB ΔG totals from MMPBSA output.
7. **LLM evaluation** — Claude and Gemini prompted with SMILES + RMSD + ΔG; return structured JSON (`composite_score`, `strengths`, `weaknesses`, `suggestions`).
8. **Ranking** — All-history ranking sorted by composite score; `iteration_metrics.csv` updated.
9. **Guidance generation** — LLM writes natural-language next-round design guidance to file.

---

### Slide 1-C — What Still Requires Manual Intervention

| Step | Manual Action Required | Reason |
|------|----------------------|--------|
| **Input preparation** | Hand-craft `iter1.toml`, `em.mdp`, `nvt.mdp`, `npt.mdp`, `md.mdp`, `ions.mdp`; place `sensor.gro`, `fentanyl_GMX.gro/.itp` in `resources/` | No automated parameter generation; files must pre-exist |
| **Sensor structure** | Provide validated `FirstSensorStructure_GMX.gro/.itp` (the bio-sensor protein) | Protein preparation (protonation, disulfide bonds) not automated |
| **ACPYPE charge assignment** | Default net charge assumed; explicit charge flag not set | May require manual override for charged ligands |
| **MMPBSA `.in` input** | Auto-generated via `--create_input gb pb` but uses defaults | Real runs need expert-tuned GB/PB parameters |
| **Post-MMPBSA parsing** | `gmx_MMPBSA_ana` (post-analysis/plots) skipped with a `[WARNING]` | Binary not present in environment; results readable but no visual |
| **Environment setup** | Two separate conda envs required (`mmpbsa_env` for gmx_MMPBSA; default env for REINVENT4) | Hard-coded absolute paths (`/Users/hanandan/miniconda3/...`) |
| **Guidance → next iteration** | LLM guidance text output to file but NOT automatically fed back into `iter1.toml` | The feedback loop is not closed; human must translate guidance into REINVENT TOML |
| **Candidate review** | Results in `node6_candidates_review.md` are human-written | No automated decision criterion to stop or continue the loop |

**Current bottlenecks (top 3):**
1. **Closed-loop gap** — Guidance from Node 9 does not automatically update the REINVENT config for iteration N+1. Human edits `iter1.toml` by hand.
2. **Environment fragility** — Hard-coded conda paths; pipeline breaks if run on any machine other than the development laptop.
3. **gmx_MMPBSA_ana missing** — Post-analysis binary absent; binding energy plots and error estimates require manual re-run.

---

## SECTION 2 — TARGET STATE: What Automation Do We Want?

---

### Slide 2-A — Definition of "Done" for Phase 1

**Agreed target: Semi-autonomous with human-in-the-loop checkpoints at key decision gates.**

We are NOT targeting fully dark-pipeline execution. The rationale:

- Molecular validity and binding-quality decisions carry scientific accountability.
- Simulation parameters (timestep, ensemble, box size) are experiment-specific; blind defaults are high-risk.
- Regulatory and publication requirements mandate reproducible, audited runs.

**Phase 1 "Done" criteria (proposed):**

| # | Criterion | Automation Level |
|---|-----------|-----------------|
| 1 | Single-command full-cycle execution (gen → MD → score → guidance) | **Fully automated** |
| 2 | Candidate ranking and score history persisted across iterations | **Fully automated** |
| 3 | LLM guidance auto-translated into updated `iter1.toml` for next round | **Fully automated** |
| 4 | Human checkpoint after each iteration to approve top-N candidates | **Human-in-the-loop** |
| 5 | Human approval of MDP parameter changes before MD runs | **Human-in-the-loop** |
| 6 | Environment resolved via Docker/container (no hard-coded paths) | **Fully automated** |
| 7 | Summary report (PDF/Markdown) auto-generated per iteration | **Fully automated** |

---

### Slide 2-B — Target Workflow with Checkpoints

```
┌─────────────────────────────────────────────────────────┐
│  REINVENT4 generates N candidates  (Node 1)              │
│  ACPYPE parameterizes each         (Node 2)              │
│  System prep + MD (EM/NVT/NPT/prod)(Nodes 3–4)          │
│  MMPBSA + RMSD analysis            (Node 5–6)           │
│  LLM scoring + ranking             (Nodes 7–8)           │
└───────────────────┬─────────────────────────────────────┘
                    │
           ┌────────▼────────┐     ← CHECKPOINT A
           │  Human reviews  │       Top candidates pass/fail
           │  iteration N    │       Score threshold met?
           └────────┬────────┘
                    │  Approved
           ┌────────▼────────┐
           │ LLM refine_design│  (Node 9)
           │ auto-updates     │  → writes updated iter(N+1).toml
           │ next TOML config │  ← CHECKPOINT B (optional audit)
           └────────┬────────┘
                    │
           ┌────────▼────────┐
           │  Next iteration │
           └─────────────────┘
```

**Checkpoints that MUST stay manual (and why):**

| Checkpoint | Reason |
|-----------|--------|
| A — Candidate approval | Scientific accountability; human judgement on chemical safety, novelty, synthesizability |
| B — MDP parameter changes | Incorrect simulation parameters produce invalid data; irreversible compute cost |
| C — Publication/submission | Final data requires PI sign-off |

---

### Slide 2-C — Autonomy Level by Pipeline Stage

| Stage | Current | Target Phase 1 |
|-------|---------|---------------|
| Input prep (TOML, MDP files) | Manual | Semi-auto: template library + LLM-assisted parameter suggestions |
| Molecule generation | Auto | Auto |
| Force-field parameterization | Auto (parallel) | Auto |
| System prep | Auto (full GROMACS chain) | Auto |
| MD production | Auto | Auto (+ runtime health monitoring) |
| Post-processing (RMSD, MMPBSA) | Auto | Auto (+ `gmx_MMPBSA_ana` enabled) |
| Result parsing | Auto | Auto |
| LLM scoring | Auto | Auto |
| Ranking & history | Auto | Auto |
| Feedback loop (guidance → next iter TOML) | **Manual** | **Auto** |
| Iteration stop/continue decision | Manual | Semi-auto: threshold-based suggestion + human override |
| Report generation | Manual | Auto (Markdown/HTML report per iteration) |

---

## SECTION 3 — GAP ANALYSIS

---

### Slide 3-A — Technical Gaps

| # | Gap | Severity | Notes |
|---|-----|----------|-------|
| T-1 | **Closed feedback loop** — Node 9 guidance not parsed back into `iter1.toml` | **Critical** | REINVENT TOML must be auto-updated with new scaffold hints and scoring weights |
| T-2 | **Hard-coded paths** — `/Users/hanandan/miniconda3/...` in Node 5 | **High** | Will fail on any other machine; blocks collaboration and CI |
| T-3 | **`gmx_MMPBSA_ana` not available** — post-analysis skipped silently | **High** | Binding-energy error bars and plots missing; results less defensible |
| T-4 | **No iteration counter / orchestration loop** — currently one-shot | **High** | Must add outer loop with history accumulation across N iterations |
| T-5 | **ACPYPE charge flag** — no net-charge specification for charged ligands | **Medium** | Incorrect topologies for cationic/anionic candidates |
| T-6 | **No runtime MD health checks** — failed `mdrun` silently passes | **Medium** | Add energy/temperature/pressure convergence checks post-NVT/NPT |
| T-7 | **`sensor.gro` not shipped with pipeline** — `WARNING: sensor.gro missing` | **Medium** | Sensor structure must be pre-placed; no validation step |

---

### Slide 3-B — Data, Tooling & Integration Gaps

| # | Gap | Severity | Notes |
|---|-----|----------|-------|
| D-1 | **No persistent candidate database** — each run re-creates JSON files | **High** | Cross-iteration history is manual; no deduplication of SMILES |
| D-2 | **LLM prompt not versioned** — prompt strings are inline in `evaluate_candidate` | **Medium** | Any prompt change silently invalidates score comparability across iterations |
| D-3 | **No SMILES deduplication** — same molecule could be re-run in later iterations | **Medium** | Wastes compute; obscures convergence signal |
| D-4 | **Two separate conda environments** — no container/env spec shipped | **High** | `mmpbsa_env` vs default env; no `environment.yml` or Dockerfile in repo |
| D-5 | **`gmx_MMPBSA` input uses defaults** — `--create_input gb pb` only | **Medium** | Dielectric constants, salt concentration, and cutoffs should be project-specific |
| D-6 | **No test suite for Node logic** — `NodeTester` has no unit tests for its own methods | **Low** | Hard to catch regressions after code changes |

---

### Slide 3-C — Process & Documentation Gaps

| # | Gap | Owner (TBD) | Rough Timeline |
|---|-----|-------------|---------------|
| P-1 | Define score threshold for "acceptable candidate" — currently all candidates pass regardless of GB/PB sign | Science lead | Sprint 1 |
| P-2 | Write runbook for environment setup (conda, GROMACS version, gmx_MMPBSA version) | Dev | Sprint 1 |
| P-3 | Decide canonical MDP parameters (timestep, ensemble, production length) — currently community copies from tutorials | Science lead + Dev | Sprint 1 |
| P-4 | Agree on cross-iteration stopping criteria (max iterations, convergence on score plateau) | Science lead | Sprint 2 |
| P-5 | Add validation step: confirm `sensor.gro` atom types compatible with chosen force field | Dev | Sprint 2 |
| P-6 | Version-control LLM evaluation prompts and track prompt-hash alongside scores | Dev | Sprint 2 |
| P-7 | Automate per-iteration Markdown/HTML summary report for human checkpoint review | Dev | Sprint 3 |

---

### Slide 3-D — Summary Table (Consolidation for Action List)

| ID | Gap | Type | Priority | Suggested Owner |
|----|-----|------|----------|----------------|
| T-1 | Closed feedback loop (guidance → TOML) | Technical | P0 | Dev |
| T-2 | Hard-coded env paths → containerise | Technical/Infra | P0 | Dev/Ops |
| T-4 | Multi-iteration outer loop | Technical | P0 | Dev |
| T-3 | gmx_MMPBSA_ana missing | Tooling | P1 | Dev/Ops |
| D-4 | Env spec (environment.yml or Dockerfile) | Infra | P1 | Dev/Ops |
| D-1 | Persistent candidate database | Data | P1 | Dev |
| P-1 | Score threshold definition | Process | P1 | Science lead |
| P-3 | Canonical MDP parameters | Process | P1 | Science lead |
| T-5 | ACPYPE charge flag for ionic ligands | Technical | P2 | Dev |
| T-6 | MD health checks (energy convergence) | Technical | P2 | Dev |
| D-2 | LLM prompt versioning | Data/Process | P2 | Dev |
| D-3 | SMILES deduplication across iterations | Data | P2 | Dev |
| P-4 | Stopping criteria for iteration loop | Process | P2 | Science lead |
| P-6 | Prompt-hash tracking alongside scores | Process | P2 | Dev |
| T-7 | Sensor.gro validation step | Technical | P3 | Dev |
| D-5 | Expert-tuned MMPBSA `.in` parameters | Data | P3 | Science lead |
| D-6 | Unit tests for NodeTester methods | Technical | P3 | Dev |
| P-5 | Force-field compatibility validation | Process | P3 | Dev |
| P-7 | Auto-generated iteration report | Process | P3 | Dev |
