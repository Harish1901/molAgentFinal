"""
Prepare System — standalone Node 3 runner.

Reads candidates from node2_op/candidates.json (or pass them in).
Requires in work_dir: sensor.gro, em.mdp, md.mdp
Requires in each cand_dir: system.gro, topol.top

Outputs: node3_op/candidates.json, node3_op/prepare_summary.json, node3_op/<id>_em.gro

Usage:
    python preparesystem.py
    python preparesystem.py /path/to/work_dir
"""

import json, shutil, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Optional
import subprocess

_cfg_path = Path(__file__).parent.parent / "config.json"
_cfg      = json.loads(_cfg_path.read_text()) if _cfg_path.exists() else {}
N_WORKERS = _cfg.get("pipeline_limits", {}).get("max_concurrent_workers", 4)


def run_cmd(cmd, cwd, label, check=False):
    print(f"  [{label}] RUNNING: {cmd}", flush=True)
    r = subprocess.run(cmd, shell=True, cwd=cwd, text=True, capture_output=True)
    if r.returncode != 0:
        print(f"  [{label}] FAILED (exit {r.returncode})", flush=True)
        if r.stderr.strip(): print(f"  [{label}] STDERR: {r.stderr.strip()}", flush=True)
        if check: raise RuntimeError(f"Command failed: {cmd}")
    else:
        print(f"  [{label}] OK", flush=True)
    return r

def _mkdir(base, name):
    d = base / name; d.mkdir(parents=True, exist_ok=True); return d

def _save(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


class PrepareSystem:
    def __init__(self, work_dir: Optional[str] = None):
        self.work_dir = Path(work_dir) if work_dir else Path(__file__).parent
        self.out = self.work_dir
        print(f"[PrepareSystem] work_dir={self.work_dir}")

    def run(self, candidates: Optional[List[Dict]] = None) -> List[Dict]:
        if candidates is None:
            src = self.out / "node2_op" / "candidates.json"
            candidates = json.loads(src.read_text(encoding="utf-8"))
            print(f"  Loaded {len(candidates)} candidates from {src}")

        print(f"\n=== [Node 3] prepare_system ({len(candidates)} candidates) ===")
        op = _mkdir(self.out, "node3_op")

        def process(c):
            d = Path(c["cand_dir"])
            print(f"  [{c['id']}] --- Step 0: copying input files ---", flush=True)
            for sfile in ["sensor.gro", "sensorTest.gro"]:
                src_s = self.work_dir / sfile
                if src_s.exists(): shutil.copy(src_s, d / sfile); print(f"  [{c['id']}] Copied {sfile}", flush=True)
                else: print(f"  [{c['id']}] WARNING: {sfile} not found", flush=True)
            for mdp in ["em.mdp", "md.mdp"]:
                src = self.work_dir / mdp
                if src.exists(): shutil.copy(src, d / mdp); print(f"  [{c['id']}] Copied {mdp}", flush=True)
                else: print(f"  [{c['id']}] WARNING: {mdp} not found", flush=True)
            #print(f"  [{c['id']}] --- Step 1: insert-molecules ---", flush=True)
            #run_cmd("gmx insert-molecules -f sensorTest.gro -ci linked_molecule_GMX.gro -o system.gro -nmol 1", str(d), f"InsertMol {c['id']}", check=True)
            print(f"  [{c['id']}] --- Step 2: editconf ---", flush=True)
            run_cmd("gmx editconf -f system.gro -o newbox.gro -bt dodecahedron -d 1.0", str(d), f"Editconf {c['id']}",   check=True)
            print(f"  [{c['id']}] --- Step 3: solvate ---", flush=True)
            run_cmd("echo 0 | gmx solvate -cp newbox.gro -cs spc216.gro -p topol.top -o solvated.gro", str(d), f"Solvate {c['id']}",  check=True)
            print(f"  [{c['id']}] --- Step 4: grompp (ions) ---", flush=True)
            run_cmd("gmx grompp -f ions.mdp -c solvated.gro -p topol.top -o ions.tpr", str(d), f"GromppIons {c['id']}", check=True)
            print(f"  [{c['id']}] --- Step 5: genion ---", flush=True)
            run_cmd("echo SOL | gmx genion -s ions.tpr -o ionized.gro -p topol.top -pname NA -nname CL -neutral", str(d), f"Genion {c['id']}", check=True)
            print(f"  [{c['id']}] --- Step 6: grompp (EM) ---", flush=True)
            run_cmd("gmx grompp -f em.mdp -c ionized.gro -p topol.top -o em.tpr", str(d), f"GromppEM {c['id']}",  check=True)
            print(f"  [{c['id']}] --- Step 7: mdrun EM (this may take a while) ---", flush=True)
            run_cmd("gmx mdrun -v -deffnm em", str(d), f"MdrunEM {c['id']}",   check=True)
            if (d / "em.gro").exists():
                shutil.copy(d / "em.gro", op / f"{c['id']}_em.gro")
                print(f"  [{c['id']}] em.gro produced — Node 3 COMPLETE", flush=True)
            else:
                print(f"  [{c['id']}] WARNING: em.gro not found after mdrun", flush=True)
            return c

        new = list(ThreadPoolExecutor(max_workers=N_WORKERS).map(process, candidates))
        _save(op / "prepare_summary.json", [{"id": c["id"], "em_gro": (Path(c["cand_dir"]) / "em.gro").exists()} for c in new])
        _save(op / "candidates.json", new)
        print(f"  -> {len(new)} candidates written to node3_op/candidates.json")
        return new


if __name__ == "__main__":
    work_dir = sys.argv[1] if len(sys.argv) > 1 else None
    ps = PrepareSystem(work_dir=work_dir)
    candidates = ps.run()
    print(f"\nDone. {len(candidates)} candidates prepared.")
