# NodeTester Input Flow (Up to Node 4)

This document describes the input file flow and processing steps for the NodeTester pipeline up to Node 4 (`run_gromacs`).

## Overview
The pipeline processes molecular candidates through several steps, preparing each for molecular dynamics simulation. The main steps up to Node 4 are:

1. **reinvent4_generate**: Generates candidate molecules and selects those meeting criteria.
2. **acpype_forcefield**: Parameterizes each candidate using ACPYPE.
3. **prepare_system**: Sets up the simulation system for each candidate, merging structures and preparing input files.
4. **run_gromacs**: Runs energy minimization and equilibration for each candidate.

---

## Input Files and Flow

### 1. `reinvent4_generate`
- **Inputs:**
  - `iter1.toml` (configuration for REINVENT)
  - `summary.csv` (output from REINVENT, filtered for valid candidates)
- **Outputs:**
  - Candidate folders: `iter_0_cand_1`, `iter_0_cand_2`, ...
  - `node1_op/candidates.json` (list of selected candidates)

### 2. `acpype_forcefield`
- **Inputs:**
  - Each candidate's SMILES string
- **Process:**
  - Runs ACPYPE to generate GROMACS topology and structure files for each candidate
- **Outputs:**
  - `FirstSensorStructure_GMX.gro`, `FirstSensorStructure_GMX.top`, `FirstSensorStructure_GMX.itp` in each candidate folder
  - Copies of these files in `node2_op/`


### 3. `prepare_system`
- **Inputs:**
  - `FirstSensorStructure_GMX.gro` (candidate ligand structure from ACPYPE)
  - `em.mdp`, `md.mdp` (MD parameter files, copied into each candidate folder)
  - `mergeGro.py` (merges candidate ligand with reference structure)
  - `resources/fentanyl_GMX.gro` (reference structure for merging and atom count)
- **Process:**
  - Uses `mergeGro.py` to merge the candidate ligand (`FirstSensorStructure_GMX.gro`) with the reference structure (`fentanyl_GMX.gro`) to create `system.gro`
  - Calculates minimum distance between candidate and reference, logs to `node3_op/system_distance_log.csv`
  - Prepares simulation box and topology
  - Solvates, adds ions, and prepares for minimization
- **Outputs:**
  - `system.gro`, `newbox.gro`, `topol.top`, `solvated.gro`, etc. in each candidate folder
  - `node3_op/system_distance_log.csv` (distance log)

### 4. `run_gromacs`
- **Inputs:**
  - All prepared files from previous step
  - `resources/md.mdp` (MD parameter file)
- **Process:**
  - Runs GROMACS energy minimization and equilibration
- **Outputs:**
  - `md_0_10.trr`, `md_0_10.gro`, `md_0_10.edr` in each candidate folder
  - Copies in `node4_op/`

---


## Flow Diagram

```
flowchart TD
  A[iter1.toml, summary.csv] --> B[reinvent4_generate]\n(Candidates selected)
  B --> C[acpype_forcefield]\n(ACPYPE parameterization)
  C --> D[prepare_system]\n(Merge ligand with reference, distance log)
  D --> E[run_gromacs]\n(MD simulation)
  subgraph Candidate Folder
    C
    D
    E
  end
  D --> F[system_distance_log.csv]
```

---

## Notes
- All intermediate files are organized per candidate for traceability.
- The minimum sensor-ligand distance is logged for each candidate in `node3_op/system_distance_log.csv`.
- The pipeline expects all required input files to be present in the `resources/` folder, including (but not limited to):
  - `em.mdp`, `md.mdp`, `nvt.mdp`, `npt.mdp`, `ions.mdp` (MD parameter files)
  - `fentanyl_GMX.gro`, `fentanyl_GMX.itp` (reference structure and topology)
  - Any other files referenced by the pipeline steps

---

For further steps, see the full pipeline documentation.
