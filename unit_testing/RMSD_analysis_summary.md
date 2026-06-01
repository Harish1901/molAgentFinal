# RMSD Analysis of 10 Candidates

This document summarizes the analysis and interpretation of RMSD (Root Mean Square Deviation) plots for 10 molecular dynamics simulation candidates.

## Overview
- **RMSD** is a measure of the average distance between atoms of superimposed proteins or molecules over time.
- It is commonly used to assess the stability of a molecular system during simulation.
- Lower, plateaued RMSD values generally indicate a stable system, while high or fluctuating RMSD values may indicate instability or significant conformational changes.

## Plot Summary
- The plot `rmsd10plot.png` shows RMSD vs. time for all 10 candidates (iter_0_cand_1 to iter_0_cand_10).
- Each line represents the RMSD trajectory of a single candidate.

## Observations
- **Stable Candidates:**
  - Most candidates (e.g., iter_0_cand_1, 2, 4, 6, 7, 8, 9, 10) show RMSD values that rise quickly at the start and then plateau or fluctuate gently between 0.1 and 0.3 nm.
  - This behavior suggests these systems are stabilizing after initial relaxation and are likely well-behaved.
- **Unstable/Outlier Candidates:**
  - Some candidates (notably iter_0_cand_3 and iter_0_cand_5) show much higher RMSD values (0.4–0.6 nm) and/or sharp jumps or spikes.
  - These features may indicate instability, large conformational changes, or possible artifacts in the simulation or analysis.
  - Spikes or vertical jumps may be due to trajectory artifacts, group selection mismatches, or simulation instabilities.

## Recommendations
- **Focus on stable candidates** (low, plateaued RMSD) for further analysis.
- **Investigate outliers** (high or spiking RMSD):
  - Check simulation logs for warnings or errors.
  - Ensure correct group selection for RMSD calculation.
  - Visualize trajectories to identify possible disruptions or ligand unbinding.
- **Optional:** Calculate and compare average/final RMSD for each candidate to quantitatively rank stability.

## How to Visualize RMSD Data
- **Grace (xmgrace):**
  - `xmgrace iter_0_cand_1/rmsd.xvg`
- **Python (matplotlib):**
  - Use the provided `plot_all_rmsd.py` script to plot all RMSD curves together.
- **Excel/LibreOffice:**
  - Remove comment lines from `.xvg` files and import as CSV for plotting.

---

*This document was generated to help interpret and document the RMSD analysis for your molecular dynamics candidates.*
