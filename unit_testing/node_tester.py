import matplotlib
matplotlib.use('Agg')
"""
Node Tester — standalone, no LangGraph, no try/except.
Each method matches the node name from Autonomous_Agent_Version_1.py.

Outputs: unit_testing/test_outputs/<nodeN_op>/

Usage:
    tester = NodeTester(work_dir="/path/to/example files")
    candidates = tester.reinvent4_generate(iteration=0)
    candidates = tester.acpype_forcefield(candidates)
    candidates = tester.prepare_system(candidates)
    candidates = tester.run_gromacs(candidates)
    candidates = tester.analyze_outputs(candidates)
    candidates = tester.evaluate_candidate(candidates)
    ranking    = tester.rank_candidates(candidates, history=[], iteration=0)
    guidance   = tester.refine_design(ranking, iteration=0)
"""

import os, csv, json, shutil, subprocess, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Optional
import matplotlib.pyplot as plt

from dotenv import load_dotenv
import anthropic
import google.generativeai as genai

load_dotenv()

_cfg      = json.loads((Path(__file__).parent.parent / "config.json").read_text()) if (Path(__file__).parent.parent / "config.json").exists() else {}
N_CANDS   = _cfg.get("pipeline_limits", {}).get("total_candidates_per_generation", 4)
N_WORKERS = _cfg.get("pipeline_limits", {}).get("max_concurrent_workers", 4)
MODEL     = _cfg.get("llm_preferences", {}).get("primary_model", "claude-opus-4-5")


def run_cmd(cmd, cwd, label, check=False, env=None):
    print(f"  [{label}] $ {cmd}")
    r = subprocess.run(cmd, shell=True, cwd=cwd, text=True, capture_output=True, env=env)
    if r.returncode != 0:
        print(f"  [{label}] FAILED (exit {r.returncode})")
        if r.stderr.strip(): print(f"  [{label}] STDERR: {r.stderr.strip()}")
        if check: raise RuntimeError(f"Command failed: {cmd}")
    return r

def _mkdir(base, name):
    d = base / name; d.mkdir(parents=True, exist_ok=True); return d

def _save(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


class NodeTester:
    def __init__(self, work_dir: Optional[str] = None):
        self.work_dir = Path(work_dir) if work_dir else Path(__file__).parent
        self.out = self.work_dir
        self.work_dir.mkdir(parents=True, exist_ok=True)
        print(f"[NodeTester] work_dir={self.work_dir}")

    @staticmethod
    def _gro_atom_count(gro_path: Path) -> int:
        with open(gro_path, encoding="utf-8") as f:
            f.readline()
            return int(f.readline().strip())

    @staticmethod
    def _read_gro_coords(gro_path: Path):
        with open(gro_path, encoding="utf-8") as f:
            lines = f.readlines()
        nat = int(lines[1].strip())
        coords = []
        for line in lines[2:2 + nat]:
            # GRO coordinates are typically fixed-width in columns 21-44.
            x = float(line[20:28])
            y = float(line[28:36])
            z = float(line[36:44])
            coords.append((x, y, z))
        return coords

    @staticmethod
    def _min_intergroup_distance_nm(system_gro: Path, n_sensor: int, n_ligand: int) -> float:
        coords = NodeTester._read_gro_coords(system_gro)
        if len(coords) < (n_sensor + n_ligand):
            raise ValueError(
                f"system.gro atom count ({len(coords)}) smaller than expected ({n_sensor + n_ligand})"
            )

        sensor_coords = coords[:n_sensor]
        ligand_coords = coords[n_sensor:n_sensor + n_ligand]

        min_d = float("inf")
        for sx, sy, sz in sensor_coords:
            for lx, ly, lz in ligand_coords:
                dx = sx - lx
                dy = sy - ly
                dz = sz - lz
                d = (dx * dx + dy * dy + dz * dz) ** 0.5
                if d < min_d:
                    min_d = d
        return min_d

    @staticmethod
    def _distance_comment(min_d_nm: float) -> str:
        if min_d_nm < 0.10:
            return "possible hard overlap"
        if min_d_nm < 0.15:
            return "very close contact"
        if min_d_nm < 0.20:
            return "close contact"
        return "well separated"
    #node1
    def reinvent4_generate(self, iteration=0) -> List[Dict]:
        print(f"\n=== [Node 1] reinvent4_generate (iteration={iteration}) ===")
        op = _mkdir(self.out, "node1_op")
        run_cmd("reinvent -l iter.log iter1.toml", str(self.work_dir), "Reinvent4")

        csv_path = self.work_dir / "summary.csv"
        if not csv_path.exists():
            found = list(self.work_dir.glob("summary_*.csv"))
            if found: csv_path = found[0]

        rows = []
        if csv_path.exists():
            for row in csv.DictReader(open(csv_path, encoding="utf-8")):
                if str(row.get("SMILES_state", "")).strip().lower() in ["1", "true", "valid"]:
                    mw = float(row.get("Molecular weight (raw)", 0))
                    rb = float(row.get("Number of rotatable bonds (raw)", 0))
                    if 200 <= mw <= 700 and rb <= 10:
                        row["Score"] = float(row.get("Score", 0)); rows.append(row)

        rows.sort(key=lambda x: x["Score"], reverse=True)
        candidates = []
        for i, row in enumerate(rows[:N_CANDS]):
            cid = f"iter_{iteration}_cand_{i+1}"
            cdir = self.work_dir / cid; cdir.mkdir(parents=True, exist_ok=True)
            candidates.append({"id": cid, "cand_dir": str(cdir), "smiles": row["SMILES"],
                                "score": row["Score"], "mw": float(row.get("Molecular weight (raw)", 0)),
                                "warheads": row.get("Warheads", ""), "linker": row.get("Linker", ""), "files": {}})

        _save(op / "candidates.json", candidates)
        for fname in ["summary.csv", "sampling.log"]:
            src = self.work_dir / fname
            if src.exists(): shutil.copy(src, op / fname)
        for src in self.work_dir.glob("summary_*.csv"):
            shutil.copy(src, op / src.name)
        print(f"  -> {len(candidates)} candidates saved")
        return candidates
    #node2
    def acpype_forcefield(self, candidates: Optional[List[Dict]] = None) -> List[Dict]:
        if candidates is None:
            src = self.out / "node1_op" / "candidates.json"
            candidates = json.loads(src.read_text(encoding="utf-8"))
        print(f"\n=== [Node 2] acpype_forcefield ({len(candidates)} candidates) ===")
        op = _mkdir(self.out, "node2_op")

        def process(c):
            run_cmd(f'acpype -i "{c["smiles"]}" -b FirstSensorStructure', c["cand_dir"], f"ACPYPE {c['id']}")
            adir = Path(c["cand_dir"]) / "FirstSensorStructure.acpype"
            for fname in ["FirstSensorStructure_GMX.gro", "FirstSensorStructure_GMX.top", "FirstSensorStructure_GMX.itp"]:
                src = adir / fname
                if src.exists(): shutil.copy(src, Path(c["cand_dir"]) / fname); print(f"  Copied {fname}")
                else: print(f"  WARNING: {fname} not found")
            for fname in ["FirstSensorStructure_GMX.gro", "FirstSensorStructure_GMX.top", "FirstSensorStructure_GMX.itp"]:
                src = Path(c["cand_dir"]) / fname
                if src.exists(): shutil.copy(src, op / f"{c['id']}_{fname}")
            return c

        new = list(ThreadPoolExecutor(max_workers=N_WORKERS).map(process, candidates))
        _save(op / "acpype_summary.json", [{"id": c["id"]} for c in new])
        _save(op / "candidates.json", new)
        return new
    #node3
    def prepare_system(self, candidates: Optional[List[Dict]] = None) -> List[Dict]:
        # https://www.youtube.com/watch?v=PCsg4rBN6wg
        if candidates is None:
            src = self.out / "node2_op" / "candidates.json"
            candidates = json.loads(src.read_text(encoding="utf-8"))
        print(f"\n=== [Node 3] prepare_system ({len(candidates)} candidates) ===")
        op = _mkdir(self.out, "node3_op")
        distance_log = op / "system_distance_log.csv"
        with open(distance_log, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["candidate_id", "min_distance_nm", "comment"])

        def process(c):
            d = Path(c["cand_dir"])
            sensor = self.work_dir / "sensor.gro"
            if sensor.exists(): shutil.copy(sensor, d / "sensor.gro")
            else: print("  WARNING: sensor.gro missing")
            for mdp in ["em.mdp", "md.mdp"]:
                src = self.work_dir / mdp
                if src.exists(): shutil.copy(src, d / mdp)
                else: print(f"  WARNING: {mdp} not found")
            #run_cmd("gmx insert-molecules -f sensor.gro -ci FirstSensorStructure_GMX.gro -o system.gro -nmol 1", str(d), f"InsertMol {c['id']}", check=True)
            print(f"  [{c['id']}] --- Step 1: mergeGro ---", flush=True)
            merge_script = self.work_dir / "mergeGro.py"
            if not merge_script.exists():
                raise FileNotFoundError(f"mergeGro.py not found at {merge_script}")
            sensor_gmx = d / "FirstSensorStructure_GMX.gro"
            if not sensor_gmx.exists():
                raise FileNotFoundError(f"FirstSensorStructure_GMX.gro not found at {sensor_gmx}")
            system_gro = d / "system.gro"
            run_cmd(f'python "{merge_script}" "{sensor_gmx}" "{system_gro}"', str(self.work_dir), f"MergeGro {c['id']}", check=True)

            fentanyl_gro_src = self.work_dir / "resources" / "fentanyl_GMX.gro"
            if not fentanyl_gro_src.exists():
                raise FileNotFoundError(f"fentanyl_GMX.gro not found at {fentanyl_gro_src}")

            n_sensor = self._gro_atom_count(sensor_gmx)
            n_ligand = self._gro_atom_count(fentanyl_gro_src)
            min_d_nm = self._min_intergroup_distance_nm(system_gro, n_sensor, n_ligand)
            comment = self._distance_comment(min_d_nm)
            c["system_min_distance_nm"] = round(min_d_nm, 5)
            c["system_distance_comment"] = comment

            with open(distance_log, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow([c["id"], f"{min_d_nm:.5f}", comment])
            print(f"  [{c['id']}] system.gro min sensor-ligand distance: {min_d_nm:.5f} nm ({comment})")

            print(f"  [{c['id']}] --- Step 2: editconf ---", flush=True)
            run_cmd("gmx editconf -f system.gro -o newbox.gro -bt dodecahedron -d 1.0", str(d), f"Editconf {c['id']}",   check=True)

            print(f"  [{c['id']}] --- Step 2b: topologyPrep ---", flush=True)
            topology_script = self.work_dir / "topologyPrep.py"
            if not topology_script.exists():
                raise FileNotFoundError(f"topologyPrep.py not found at {topology_script}")
            sensor_itp = d / "FirstSensorStructure_GMX.itp"
            if not sensor_itp.exists():
                raise FileNotFoundError(f"FirstSensorStructure_GMX.itp not found at {sensor_itp}")
            fentanyl_itp_src = self.work_dir / "resources" / "fentanyl_GMX.itp"
            if not fentanyl_itp_src.exists():
                raise FileNotFoundError(f"fentanyl_GMX.itp not found at {fentanyl_itp_src}")
            run_cmd(
                f'python "{topology_script}" "{d}" "{sensor_itp}" "{fentanyl_itp_src}" "{fentanyl_gro_src}"',
                str(self.work_dir),
                f"TopologyPrep {c['id']}",
                check=True,
            )
            topol_path = d / "topol.top"
            if not topol_path.exists():
                raise FileNotFoundError(f"topol.top not created by topologyPrep.py at {topol_path}")

            print(f"  [{c['id']}] --- Step 3: solvate ---", flush=True)
            # topol.top is created per candidate by topologyPrep.py in Step 2b.
            run_cmd("gmx solvate -cp newbox.gro -cs spc216.gro -p topol.top -o solvated.gro", str(d), f"Solvate {c['id']}",  check=True)

            print(f"  [{c['id']}] --- Step 4: grompp (ions) ---", flush=True)
            # ions.mdp is a common file shared across all candidates — used directly from unit_testing/resources/
            ions_mdp_src = self.work_dir / "resources" / "ions.mdp"
            if not ions_mdp_src.exists(): raise FileNotFoundError(f"ions.mdp not found at {ions_mdp_src}")
            run_cmd(f'gmx grompp -f "{ions_mdp_src}" -c solvated.gro -p topol.top -o ions.tpr', str(d), f"GromppIons {c['id']}", check=True)

           
            print(f"  [{c['id']}] --- Step 5: genion ---", flush=True)
            run_cmd("echo SOL | gmx genion -s ions.tpr -o ionized.gro -p topol.top -pname NA -nname CL -neutral", str(d), f"Genion {c['id']}", check=True)
        
            print(f"  [{c['id']}] --- Step 6: grompp (EM) ---", flush=True)
            # em.mdp is a common file shared across all candidates — used directly from unit_testing/resources/
            em_mdp_src = self.work_dir / "resources" / "em.mdp"
            if not em_mdp_src.exists(): raise FileNotFoundError(f"em.mdp not found at {em_mdp_src}")
            run_cmd(f'gmx grompp -f "{em_mdp_src}" -c ionized.gro -p topol.top -o em.tpr', str(d), f"GromppEM {c['id']}",  check=True)

            print(f"  [{c['id']}] --- Step 7: mdrun EM (this may take a while) ---", flush=True)
            run_cmd("gmx mdrun -v -deffnm em", str(d), f"MdrunEM {c['id']}",   check=True)
            em_gro = d / "em.gro"
            if not em_gro.exists():
                raise FileNotFoundError(f"em.gro not created after Step 7 for {c['id']} at {em_gro}")

            print(f"  [{c['id']}] --- Step 8: grompp (NVT temperature) ---", flush=True)
            nvt_mdp_src = self.work_dir / "resources" / "nvt.mdp"
            if not nvt_mdp_src.exists(): raise FileNotFoundError(f"nvt.mdp not found at {nvt_mdp_src}")
            run_cmd(f'gmx grompp -f "{nvt_mdp_src}" -c em.gro -r em.gro -p topol.top -o nvt.tpr', str(d), f"GromppNVT {c['id']}", check=True)

            print(f"  [{c['id']}] --- Step 9: mdrun NVT ---", flush=True)
            run_cmd("gmx mdrun -deffnm nvt -nt 4", str(d), f"MdrunNVT {c['id']}", check=True)

            print(f"  [{c['id']}] --- Step 10: grompp (NPT pressure) ---", flush=True)
            npt_mdp_src = self.work_dir / "resources" / "npt.mdp"
            if not npt_mdp_src.exists(): raise FileNotFoundError(f"npt.mdp not found at {npt_mdp_src}")
            run_cmd(f'gmx grompp -f "{npt_mdp_src}" -c nvt.gro -t nvt.cpt -r nvt.gro -p topol.top -o npt.tpr', str(d), f"GromppNPT {c['id']}", check=True)

            print(f"  [{c['id']}] --- Step 11: mdrun NPT ---", flush=True)
            run_cmd("gmx mdrun -deffnm npt -nt 4", str(d), f"MdrunNPT {c['id']}", check=True)

            if (d / "em.gro").exists(): shutil.copy(d / "em.gro", op / f"{c['id']}_em.gro")
            return c

        new = []
        failed = []
        for c in candidates:
            try:
                new.append(process(c))
            except Exception as e:
                print(f"  [Node 3] Candidate {c['id']} failed: {e}")
                failed.append({"id": c["id"], "error": str(e)})

        _save(op / "prepare_summary.json", [{"id": c["id"], "em_gro": (Path(c["cand_dir"]) / "em.gro").exists()} for c in new])
        _save(op / "prepare_failures.json", failed)
        _save(op / "candidates.json", new)

        if not new:
            raise RuntimeError("All candidates failed in Node 3 prepare_system")

        return new
    #node4
    def run_gromacs(self, candidates: Optional[List[Dict]] = None) -> List[Dict]:
        if candidates is None:
            src = self.out / "node3_op" / "candidates.json"
            candidates = json.loads(src.read_text(encoding="utf-8"))
        print(f"\n=== [Node 4] run_gromacs ({len(candidates)} candidates) ===")
        op = _mkdir(self.out, "node4_op")

        def process(c):
            d = Path(c["cand_dir"])
            md_mdp_src = self.work_dir / "resources" / "md.mdp"
            if not md_mdp_src.exists():
                raise FileNotFoundError(f"md.mdp not found at {md_mdp_src}")
            run_cmd(f'gmx grompp -f "{md_mdp_src}" -c npt.gro -t npt.cpt -p topol.top -o md_0_10.tpr', c["cand_dir"], f"GromppMD {c['id']}", check=True)
            run_cmd("gmx mdrun -deffnm md_0_10 -nt 2", c["cand_dir"], f"MdrunMD {c['id']}", check=True)
            # Move .trr to .xtc conversion and RMSD calculation here from node5
            run_cmd('echo 0 | gmx trjconv -s md_0_10.tpr -f md_0_10.trr -o md_0_10.xtc', c["cand_dir"], f"Trjconv {c['id']}")
            run_cmd('echo 2 2 | gmx rms -s md_0_10.tpr -f md_0_10.xtc -o rmsd.xvg', c["cand_dir"], f"RMSD {c['id']}")
            # Plot RMSD
            xvg_path = d / "rmsd.xvg"
            if xvg_path.exists():
                x, y = [], []
                with open(xvg_path) as f:
                    for line in f:
                        if line.startswith(('#', '@')):
                            continue
                        parts = line.split()
                        if len(parts) >= 2:
                            x.append(float(parts[0]))
                            y.append(float(parts[1]))
                c["rmsd_x"] = x
                c["rmsd_y"] = y
                plt.figure(figsize=(8, 4))
                plt.plot(x, y, label=f"{c['id']}")
                plt.xlabel('Time (ps)')
                plt.ylabel('RMSD (nm)')
                plt.title(f'RMSD vs Time: {c["id"]}')
                plt.legend()
                out_path = d / "rmsd_plot.png"
                plt.savefig(out_path)
                plt.close()
                print(f"Saved RMSD plot for {c['id']} to {out_path}")
                rmsd_mean = sum(y) / len(y) if y else None
            else:
                print(f"[SKIP] {xvg_path} not found for plotting")
                rmsd_mean = None
                c["rmsd_x"] = []
                c["rmsd_y"] = []
            c["analysis_results"] = {"rmsd_mean": rmsd_mean}
            for fname in ["md_0_10.trr", "md_0_10.gro", "md_0_10.edr", "md_0_10.xtc", "rmsd.xvg", "rmsd_plot.png"]:
                src = d / fname
                if src.exists(): shutil.copy(src, op / f"{c['id']}_{fname}")
            return c

        new = list(ThreadPoolExecutor(max_workers=N_WORKERS).map(process, candidates))
        # Combined RMSD plot for all candidates
        combined_plotted = False
        plt.figure(figsize=(10, 6))
        for c in new:
            if c.get("rmsd_x") and c.get("rmsd_y"):
                plt.plot(c["rmsd_x"], c["rmsd_y"], label=c["id"])
                combined_plotted = True
        if combined_plotted:
            plt.xlabel('Time (ps)')
            plt.ylabel('RMSD (nm)')
            plt.title('RMSD vs Time (All Candidates)')
            plt.legend()
            plt.tight_layout()
            combined_path = op / "combined_rmsd_plot.png"
            plt.savefig(combined_path)
            plt.close()
            print(f"Saved combined RMSD plot to {combined_path}")
        _save(op / "gromacs_summary.json", [{"id": c["id"], "md_trr": (Path(c["cand_dir"]) / "md_0_10.trr").exists()} for c in new])
        _save(op / "candidates.json", new)
        return new

    #node5
    def analyze_outputs(self, candidates: Optional[List[Dict]] = None) -> List[Dict]:
        if candidates is None:
            src = self.out / "node4_op" / "candidates.json"
            candidates = json.loads(src.read_text(encoding="utf-8"))
        print(f"\n=== [Node 5] analyze_outputs ({len(candidates)} candidates) ===")
        op = _mkdir(self.out, "node5_op")
        sandbox_dir = "/Users/hanandan/miniconda3/envs/mmpbsa_env"
        sandbox_bin = f"{sandbox_dir}/bin"
        mmpbsa_exe = f"{sandbox_bin}/gmx_MMPBSA"
        sandbox_gmx = f"{sandbox_bin}/gmx"
        mmpbsa_exe = "/Users/hanandan/miniconda3/envs/mmpbsa_env/bin/gmx_MMPBSA"
        gmx_path = "/Users/hanandan/miniconda3/envs/mmpbsa_env/bin/gmx"

        def process(c):
            tpr_path = Path(c["cand_dir"]) / "md_0_10.tpr"
            system_gro_path = Path(c["cand_dir"]) / "system.gro"
            if not tpr_path.exists() or not system_gro_path.exists():
                print(f"[ERROR] [{c['id']}] Missing md_0_10.tpr or system.gro in {c['cand_dir']}, skipping make_ndx and MMPBSA.")
                return c
            from count_unl_groups import count_unl_groups
            count_1, count_2 = count_unl_groups(str(system_gro_path))
            print(f"[DEBUG] [{c['id']}] count_1 (sensor): {count_1}, count_2 (ligand): {count_2}")
            if count_1 <= 0 or count_2 <= 0:
                print(f"[ERROR] [{c['id']}] Invalid atom counts: SENSOR={count_1}, FENTANYL={count_2}")
                return c
            # SME guidance: always create SENSOR as group 6 and FENTANYL as group 7, no deletions
            #group1 = f'a 1-{count_1}'
            #group2 = f'a {count_1+1}-{count_1+count_2}'
            #make_ndx_input = f"{group1}\nname {6} SENSOR\n{group2}\nname {7} FENTANYL\nq\n"
            # Write make_ndx commands to a .txt file for reproducibility
            ndx_input_path = Path(c["cand_dir"]) / "ndx_input.txt"
            ndx_input_text = (
                f"a 1-{count_1}\n"
                f"name 6 SENSOR\n"
                f"a {count_1+1}-{count_1+count_2}\n"
                f"name 7 FENTANYL\n"
                f"q\n"
            )
            ndx_input_path.write_text(ndx_input_text, encoding="utf-8")
            cmd = f'gmx make_ndx -f md_0_10.tpr -o index.ndx < ndx_input.txt'
            print(f"[DEBUG] [{c['id']}] make_ndx cmd: {cmd}\n[DEBUG] [{c['id']}] ndx_input.txt contents:\n{ndx_input_text}")
            run_cmd(cmd, c["cand_dir"], f"MakeNDX {c['id']}")
            # SENSOR is group 6, FENTANYL is group 7
            c['sensor_num'] = 6
            c['fentanyl_num'] = 7
            sensor_num = 6
            fentanyl_num = 7
            print(f"[DEBUG] [{c['id']}] SENSOR group number: 6, FENTANYL group number: 7")

            env_config = os.environ.copy()
            env_config["OMP_NUM_THREADS"] = "1"
            env_config["MKL_NUM_THREADS"] = "1"
            env_config["AMBERHOME"] = sandbox_dir
            env_config["PYTHONPATH"] = f"{sandbox_dir}/lib/python3.11/site-packages"
            env_config["GMX_BIN"] = sandbox_gmx
            create_input_cmd = f'{mmpbsa_exe} --create_input gb pb'
            run_cmd(create_input_cmd, c["cand_dir"], f"MMPBSA_CREATE_INPUT {c['id']}", env=env_config)
            mmpbsa_inputs = [
                Path(c["cand_dir"]) / "mmpbsa.in",
                Path(c["cand_dir"]) / "md_0_10.tpr",
                Path(c["cand_dir"]) / "index.ndx",
                Path(c["cand_dir"]) / "md_0_10.xtc",
                Path(c["cand_dir"]) / "topol.top"
            ]
            if all(p.exists() for p in mmpbsa_inputs):
                mmpbsa_cmd = (
                    f'{mmpbsa_exe} -O -i mmpbsa.in -cs md_0_10.tpr -ci index.ndx '
                    f'-cg {sensor_num} {fentanyl_num} -ct md_0_10.xtc -cp topol.top -o MD_RESULTS.dat -eo FINAL_RESULTS.csv ' f'-nogui' 
                )
                print(f"[DEBUG] [{c['id']}] mmpbsa_cmd: {mmpbsa_cmd}")
                result = run_cmd(mmpbsa_cmd, c["cand_dir"], f"MMPBSA {c['id']}", env=env_config)
                expected_outputs = [
                    Path(c["cand_dir"]) / "MD_RESULTS.dat",
                    Path(c["cand_dir"]) / "FINAL_RESULTS.csv"
                ]
                missing_outputs = [str(p.name) for p in expected_outputs if not p.exists()]
                if result.returncode != 0:
                    # Check for gmx_MMPBSA_ana error in the log
                    log_path = Path(c["cand_dir"]) / "gmx_MMPBSA.log"
                    if log_path.exists() and "No such file or directory: 'gmx_MMPBSA_ana'" in log_path.read_text(encoding="utf-8"):
                        print(f"[WARNING] gmx_MMPBSA_ana not found. Main results are complete; post-analysis/plots are skipped.")
                    else:
                        print(f"[ERROR] [{c['id']}] gmx_MMPBSA failed (exit {result.returncode})")
                if missing_outputs:
                    print(f"[ERROR] [{c['id']}] gmx_MMPBSA did not produce expected output files: {', '.join(missing_outputs)}")
                # SKIP parsing FINAL_RESULTS.csv and SKIP modifying c['analysis_results']
                pass
            else:
                missing = [str(p.name) for p in mmpbsa_inputs if not p.exists()]
                print(f"[ERROR] [{c['id']}] Missing input files for gmx_MMPBSA: {', '.join(missing)}")
                # SKIP modifying c['analysis_results']
                pass
            return c

        new = list(ThreadPoolExecutor(max_workers=N_WORKERS).map(process, candidates))
        _save(op / "all_analysis.json", [{"id": c["id"], "results": c.get("analysis_results", {})} for c in new])
        _save(op / "candidates.json", new)
        return new

    #node6
    def parse_results(self, candidates: Optional[List[Dict]] = None) -> List[Dict]:
        from parse_results import parse_md_results
        #import numpy as np
        if candidates is None:
            src = self.out / "node5_op" / "candidates.json"
            candidates = json.loads(src.read_text(encoding="utf-8"))
        print(f"\n=== [Node 6] parse_results ({len(candidates)} candidates) ===")
        op = _mkdir(self.out, "node6_op")

        for c in candidates:
            dat_path = Path(c["cand_dir"]) / "MD_RESULTS.dat"
            if dat_path.exists():
                res = parse_md_results(dat_path)
                if "analysis_results" not in c:
                    c["analysis_results"] = {}
                c["analysis_results"].update(res)
            else:
                print(f"[WARNING] {dat_path} not found for {c['id']}")
            # # Calculate mean RMSD from rmsd.xvg using np.loadtxt
            # xvg_path = Path(c["cand_dir"]) / "rmsd.xvg"
            # if xvg_path.exists():
            #     try:
            #         import numpy as np
            #         data = np.loadtxt(xvg_path, comments=['@', '#'])
            #         if data.size > 0:
            #             # If only one line, data may be 1D
            #             if data.ndim == 1:
            #                 c["rmsdsvg"] = float(data[1])
            #             else:
            #                 c["rmsdsvg"] = float(np.mean(data[:, 1]))
            #         else:
            #             c["rmsdsvg"] = None
            #     except Exception as e:
            #         print(f"[WARNING] Could not parse {xvg_path}: {e}")
            #         c["rmsdsvg"] = None
            # else:
            #     c["rmsdsvg"] = None
            # Remove rmsd_x and rmsd_y if present
            c.pop("rmsd_x", None)
            c.pop("rmsd_y", None)
        _save(op / "candidates.json", candidates)
        return candidates
    #node7 
    def evaluate_candidate(self, candidates: Optional[List[Dict]] = None, iteration=0) -> List[Dict]:
        if candidates is None:
            src = self.out / "node6_op" / "candidates.json"
            candidates = json.loads(src.read_text(encoding="utf-8"))
        print(f"\n=== [Node 7] evaluate_candidate ({len(candidates)} candidates) ===")
        op      = _mkdir(self.out, "node7_op")
        api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        if not api_key: raise ValueError("ANTHROPIC_API_KEY not set.")
        client = anthropic.Anthropic(api_key=api_key)

        def process(c):
            r = c.get("analysis_results", {})
            prompt = (f"You are an expert computational chemist.\nSMILES: {c.get('smiles', 'N/A')}\n"
                      f"RMSD={r.get('rmsd_mean', 0):.4f} nm, GB={r.get('GENERALIZED_BORN_DELTA_TOTAL', 0):.2f} kJ/mol, PB={r.get('POISSON_BOLTZMANN_DELTA_TOTAL', 0):.2f} kJ/mol\n"
                      'Return ONLY JSON: {"composite_score":(0-100),"strengths":[],"weaknesses":[],"suggestions":[]}')
            resp   = client.messages.create(model=MODEL, max_tokens=1024, temperature=0.2,
                                            messages=[{"role": "user", "content": prompt}])
            text   = resp.content[0].text
            report = json.loads(text[text.find("{"):text.rfind("}")+1])

            gemini_report = {"composite_score": 50.0}
            gkey = os.environ.get("GEMINI_API_KEY")
            if gkey:
                genai.configure(api_key=gkey)
                gr            = genai.GenerativeModel("gemini-2.5-pro").generate_content(prompt)
                t             = gr.text
                gemini_report = json.loads(t[t.find("{"):t.rfind("}")+1])

            c["evaluation_report"]        = report
            c["evaluation_report_gemini"] = gemini_report
            c["score"]                    = report.get("composite_score", 50.0)
            _save(op / f"{c['id']}_evaluation.json", {"id": c["id"], "claude": report,
                                                      "gemini": gemini_report, "score": c["score"]})
            return c

        new = list(ThreadPoolExecutor(max_workers=N_WORKERS).map(process, candidates))
        _save(op / "all_evaluations.json", [{"id": c["id"], "score": c.get("score", 50.0)} for c in new])
        _save(op / "candidates.json", new)
        return new

    def rank_candidates(self, candidates: Optional[List[Dict]] = None, history: Optional[List[Dict]] = None, iteration=0) -> List[Dict]:
        if candidates is None:
            src = self.out / "node7_op" / "candidates.json"
            candidates = json.loads(src.read_text(encoding="utf-8"))
        if history is None:
            history = []
        print(f"\n=== [Node 8] rank_candidates ({len(candidates)} candidates) ===")
        op = _mkdir(self.out, "node8_op")

        scores = []
        for c in candidates:
            s = c.get("evaluation_report", {}).get("composite_score", 50.0)
            scores.append(s); history.append({"id": c["id"], "smiles": c.get("smiles", ""), "score": s})

        ranking = sorted(history, key=lambda x: x["score"], reverse=True)

        if scores:
            avg, mx = sum(scores)/len(scores), max(scores)
            mf = op / "iteration_metrics.csv"
            with open(mf, "a", encoding="utf-8") as f:
                if not mf.exists(): f.write("Iteration,Avg_Score,Max_Score,Population_Size\n")
                f.write(f"{iteration},{avg:.4f},{mx:.4f},{len(scores)}\n")
            print(f"  Metrics: Avg={avg:.2f} Max={mx:.2f}")

        _save(op / "ranking.json", ranking)
        _save(op / "dashboard_data.json", {
            "current_iteration": iteration,
            "latest_candidates": [{"id": c["id"], "smiles": c.get("smiles", ""),
                                    "score": round(c.get("evaluation_report", {}).get("composite_score", 50.0), 2)} for c in candidates],
            "top_history": [{"iteration": i//max(N_CANDS, 1), "smiles": h["smiles"],
                              "score": round(h["score"], 2)} for i, h in enumerate(ranking[:20])],
        })
        return ranking

    def refine_design(self, ranking: List[Dict], iteration=0) -> str:
        print(f"\n=== [Node 9] refine_design ===")
        op      = _mkdir(self.out, "node9_op")
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key: raise ValueError("ANTHROPIC_API_KEY not set.")

        prompt   = (f"Based on history: {json.dumps(ranking[:3], indent=2)}\n"
                    "Provide short, actionable guidance for the next design round.")
        resp     = anthropic.Anthropic(api_key=api_key).messages.create(
            model=MODEL, max_tokens=256, temperature=0.7, messages=[{"role": "user", "content": prompt}])
        guidance = resp.content[0].text.strip()

        gkey = os.environ.get("GEMINI_API_KEY")
        if gkey:
            genai.configure(api_key=gkey)
            gr = genai.GenerativeModel("gemini-1.5-pro-latest").generate_content(prompt)
            (op / "refinement_guidance_gemini.txt").write_text(gr.text.strip(), encoding="utf-8")

        (op / "refinement_guidance.txt").write_text(guidance, encoding="utf-8")
        print(f"  -> {op / 'refinement_guidance.txt'}")
        return guidance


if __name__ == "__main__":
    work_dir = sys.argv[1] if len(sys.argv) > 1 else None
    _clean_root = Path(work_dir) if work_dir else Path(__file__).parent
    for _d in list(_clean_root.glob("iter_*")) + list(_clean_root.glob("node*_op")):
        if _d.is_dir():
            shutil.rmtree(_d)
            print(f"[Cleanup] Removed {_d}")
    for _f in ["summary.csv", "sampling.log", "iter.log"] + list(_clean_root.glob("summary_*.csv")):
        _fp = _clean_root / _f if isinstance(_f, str) else _f
        if _fp.exists():
            _fp.unlink()
            print(f"[Cleanup] Removed {_fp}")

    t          = NodeTester(work_dir=work_dir)
    candidates = t.reinvent4_generate(iteration=0)
    candidates = t.acpype_forcefield(candidates)
    candidates = t.prepare_system(candidates)
    candidates = t.run_gromacs(candidates)
    candidates = t.analyze_outputs(candidates)
    candidates = t.parse_results(candidates)
    candidates = t.evaluate_candidate(candidates)
    ranking    = t.rank_candidates(candidates, history=[], iteration=0)
    guidance   = t.refine_design(ranking, iteration=0)
    print(f"\nGuidance:\n{guidance}")
