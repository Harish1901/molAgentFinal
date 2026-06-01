# Run Nodes Individually

This document describes how to run and test each node in `molAgent_wrk/unit_testing/node_tester.py` individually.

## Working directory

From the repository:
```bash
cd "/Users/hanandan/Projects/Molecular research/molAgent_wrk/unit_testing"
```

The default `NodeTester` working directory is the current folder when the script is imported or run.

## Full pipeline

To run all nodes in sequence from `node_tester.py`:
```bash
python node_tester.py
```

If you want to use a different working directory:
```bash
python node_tester.py /path/to/work_dir
```

## Run one node at a time

The easiest way to execute only one node is to import `NodeTester` and call the desired method.

### Node 1: `reinvent4_generate`

This node runs `reinvent -l iter.log iter1.toml`, reads the generated `summary.csv` (or `summary_*.csv`), filters valid candidates, and writes `node1_op/candidates.json`.

```bash
python -c "from node_tester import NodeTester; t = NodeTester(); t.reinvent4_generate(iteration=0)"
```

### Node 2: `acpype_forcefield`

This node reads `node1_op/candidates.json` if no candidates list is passed. It runs `acpype` for each SMILES string and copies the generated GROMACS files into `node2_op`.

```bash
python -c "from node_tester import NodeTester; t = NodeTester(); t.acpype_forcefield()"
```

### Node 3: `prepare_system`

This node reads `node2_op/candidates.json` if no candidates list is passed. It copies `sensor.gro`, `em.mdp`, and `md.mdp` into each candidate folder, then runs GROMACS preparation and energy minimization.

Run the node method directly:
```bash
python -c "from node_tester import NodeTester; t = NodeTester(); t.prepare_system()"
```

If you want to execute the internal Node 3 steps one at a time, use the generated candidate folder path like `iter_0_cand_1` and run these commands from that folder:

```bash
cd "/Users/hanandan/Projects/Molecular research/molAgent_wrk/unit_testing/iter_0_cand_1"

# 1. Ensure files copied into candidate folder:
ls sensor.gro em.mdp md.mdp linked_molecule_GMX.gro linked_molecule_GMX.top linked_molecule_GMX.itp

# 2. Create the boxed system file:
gmx editconf -f system.gro -o newbox.gro -bt dodecahedron -d 1.0   

# 3. Solvate the box:
gmx solvate -cp newbox.gro -cs spc216.gro -p topol.top -o solvated.gro

# 4. Build the ion placement tpr:
#might face errors and warnings
gmx grompp -f ions.mdp -c solvated.gro -p topol.top -o ions.tpr

# 5. Add ions:
echo SOL | gmx genion -s ions.tpr -o ionized.gro -p topol.top -pname NA -nname CL -neutral

# 6. Build the EM input file:
gmx grompp -f em.mdp -c ionized.gro -p topol.top -o em.tpr

# 7. Run energy minimization:
gmx mdrun -v -deffnm em
```

After these commands, the candidate folder should contain the Node 2 files plus new Node 3 outputs such as `new.gro`, `solvated.gro`, `ions.tpr`, `ionized.gro`, `em.tpr`, and `em.gro`.

### Node 4: `run_gromacs`

This node reads `node3_op/candidates.json` if no candidates list is passed. It runs production GROMACS MD for each candidate and copies `md.xtc`, `md.gro`, and `md.edr` into `node4_op`.

```bash
python -c "from node_tester import NodeTester; t = NodeTester(); t.run_gromacs()"
```

### Node 5: `analyze_outputs`

This node reads `node4_op/candidates.json` if no candidates list is passed. It runs `gmx rms` and `gmx hbond`, writes dummy analysis results, and saves outputs in `node5_op`.

```bash
python -c "from node_tester import NodeTester; t = NodeTester(); t.analyze_outputs()"
```

### Node 6: `evaluate_candidate`

This node reads `node5_op/candidates.json` if no candidates list is passed. It requires `ANTHROPIC_API_KEY` in the environment and optionally `GEMINI_API_KEY`.

```bash
export ANTHROPIC_API_KEY="your_api_key"
python -c "from node_tester import NodeTester; t = NodeTester(); t.evaluate_candidate()"
```

### Node 7: `rank_candidates`

This node reads `node6_op/candidates.json` if no candidates list is passed. It computes ranking, writes `node7_op/ranking.json`, `node7_op/dashboard_data.json`, and updates `node7_op/iteration_metrics.csv`.

```bash
python -c "from node_tester import NodeTester; t = NodeTester(); t.rank_candidates(history=[], iteration=0)"
```

### Node 8: `refine_design`

This node requires `ANTHROPIC_API_KEY` and uses the ranking list to generate refinement guidance. It writes `node8_op/refinement_guidance.txt` and optionally `node8_op/refinement_guidance_gemini.txt`.

```bash
export ANTHROPIC_API_KEY="your_api_key"
python -c "from node_tester import NodeTester; t = NodeTester(); import json; ranking = json.loads((t.out / 'node7_op' / 'ranking.json').read_text()); t.refine_design(ranking, iteration=0)"
```

## Notes

- Each node method can accept a `candidates` list directly, or it will load the prior node output automatically.
- If you run a later node alone, make sure the required previous output exists in the expected `nodeN_op/candidates.json` file.
- `node_tester.py` uses `config.json` values for `N_CANDS`, `N_WORKERS`, and the LLM model name if present.

## Example incremental workflow

```bash
python -c "from node_tester import NodeTester; t = NodeTester(); c = t.reinvent4_generate(); t.acpype_forcefield(c)"
python -c "from node_tester import NodeTester; t = NodeTester(); t.prepare_system()"
python -c "from node_tester import NodeTester; t = NodeTester(); t.run_gromacs()"
python -c "from node_tester import NodeTester; t = NodeTester(); t.analyze_outputs()"
export ANTHROPIC_API_KEY="your_api_key"
python -c "from node_tester import NodeTester; t = NodeTester(); t.evaluate_candidate()"
python -c "from node_tester import NodeTester; t = NodeTester(); t.rank_candidates(history=[], iteration=0)"
python -c "from node_tester import NodeTester; t = NodeTester(); import json; ranking = json.loads((t.out / 'node7_op' / 'ranking.json').read_text()); t.refine_design(ranking, iteration=0)"
```

#complete working list
  263  gmx editconf -f system.gro -o newbox.gro -bt dodecahedron -d 1.0  
  264  gmx solvate -cp newbox.gro -cs spc216.gro -p topol.top -o solvated.gro\n
  265  gmx grompp -f ions.mdp -c solvated.gro -p topol.top -o ions.tpr\n
  266  gmx grompp -f ions.mdp -c solvated.gro -p topol.top -o ions.tpr\n
  267  echo SOL | gmx genion -s ions.tpr -o ionized.gro -p topol.top -pname NA -nname CL -neutral\n
  268  gmx grompp -f em.mdp -c ionized.gro -p topol.top -o em.tpr\n
  269  gmx mdrun -v -deffnm em\n
  270  gmx grompp -f nvt.mdp -c em.gro -r em.gro -p topol.top -o nvt.tpr
  271  gmx mdrun -deffnm nvt
  272  gmx mdrun -deffnm nvt -nt 4\n
  273  gmx grompp -f npt.mdp -c nvt.gro -t nvt.cpt -r nvt.gro -p topol.top -o npt.tpr
  274  gmx mdrun -deffnm npt
  275  gmx mdrun -deffnm npt -nt 4
  276  gmx grompp -f md.mdp -c npt.gro -t npt.cpt -p topol.top -o md_0_10.tpr
  277  gmx mdrun -deffnm md_0_10 -nt 8\n