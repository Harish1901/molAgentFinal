#!/usr/bin/env python3
"""
Helper run script: generate candidates, ACPYPE, create system.gro via mergeGro,
and log min sensor-ligand distance per candidate.

This script intentionally stops before editconf/topologyPrep/solvation/MD.
"""

import argparse
import csv
import json
import re
import shutil
from pathlib import Path

from node_tester import NodeTester, run_cmd


def save_json(path: Path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def clean_previous_outputs(work_dir: Path, iteration: int):
    patt = re.compile(rf"^iter_{iteration}_cand_[0-9]+$")
    for d in work_dir.iterdir():
        if d.is_dir() and patt.match(d.name):
            shutil.rmtree(d)

    for name in ["node1_op", "node2_op", "node3_op"]:
        p = work_dir / name
        if p.exists():
            shutil.rmtree(p)


def main():
    parser = argparse.ArgumentParser(
        description="Run only until system.gro and write distance CSV log"
    )
    parser.add_argument("--work-dir", default=".", help="Path to unit_testing folder")
    parser.add_argument("--iteration", type=int, default=0, help="Iteration id")
    parser.add_argument(
        "--max-cands",
        type=int,
        default=None,
        help="Optional cap on number of candidates (after Node 2)",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Delete existing iter_<iteration>_cand_* and node1/2/3 outputs first",
    )
    args = parser.parse_args()

    work_dir = Path(args.work_dir).resolve()
    if args.clean:
        clean_previous_outputs(work_dir, args.iteration)

    t = NodeTester(work_dir=str(work_dir))
    candidates = t.reinvent4_generate(iteration=args.iteration)
    candidates = t.acpype_forcefield(candidates)

    if args.max_cands is not None:
        candidates = candidates[: args.max_cands]

    op = work_dir / "node3_op"
    op.mkdir(parents=True, exist_ok=True)

    distance_log = op / "system_distance_log.csv"
    with open(distance_log, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["candidate_id", "min_distance_nm", "comment"])

    merge_script = work_dir / "mergeGro.py"
    if not merge_script.exists():
        raise FileNotFoundError(f"mergeGro.py not found at {merge_script}")

    fentanyl_gro = work_dir / "resources" / "fentanyl_GMX.gro"
    if not fentanyl_gro.exists():
        raise FileNotFoundError(f"fentanyl_GMX.gro not found at {fentanyl_gro}")

    successful = []
    failed = []

    for c in candidates:
        try:
            cand_dir = Path(c["cand_dir"])
            sensor_gmx = cand_dir / "FirstSensorStructure_GMX.gro"
            if not sensor_gmx.exists():
                raise FileNotFoundError(f"FirstSensorStructure_GMX.gro not found at {sensor_gmx}")

            system_gro = cand_dir / "system.gro"
            run_cmd(
                f'python "{merge_script}" "{sensor_gmx}" "{system_gro}"',
                str(work_dir),
                f"MergeGro {c['id']}",
                check=True,
            )

            n_sensor = t._gro_atom_count(sensor_gmx)
            n_ligand = t._gro_atom_count(fentanyl_gro)
            min_d_nm = t._min_intergroup_distance_nm(system_gro, n_sensor, n_ligand)
            comment = t._distance_comment(min_d_nm)

            c["system_min_distance_nm"] = round(min_d_nm, 5)
            c["system_distance_comment"] = comment

            with open(distance_log, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow([c["id"], f"{min_d_nm:.5f}", comment])

            print(f"[{c['id']}] min distance = {min_d_nm:.5f} nm ({comment})")
            successful.append(c)
        except Exception as e:
            print(f"[helperRun] Candidate {c['id']} failed: {e}")
            failed.append({"id": c["id"], "error": str(e)})

    save_json(op / "candidates.json", successful)
    save_json(op / "prepare_failures.json", failed)
    save_json(
        op / "prepare_summary.json",
        [
            {
                "id": c["id"],
                "system_gro": (Path(c["cand_dir"]) / "system.gro").exists(),
                "min_distance_nm": c.get("system_min_distance_nm"),
                "comment": c.get("system_distance_comment"),
            }
            for c in successful
        ],
    )

    print(f"\nDistance log written to: {distance_log}")
    print(f"Successful: {len(successful)} | Failed: {len(failed)}")

    if not successful:
        raise RuntimeError("All candidates failed in helperRun")


if __name__ == "__main__":
    main()
