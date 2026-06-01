import sys
from pathlib import Path
import subprocess

# Adjust these as needed
N_CANDS = 10  # or set from config if needed
N_ITERS = 1 # or set as needed
WORK_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')

def run_cmd(cmd, cwd, label):
    print(f"  [{label}] $ {cmd}")
    r = subprocess.run(cmd, shell=True, cwd=cwd, text=True, capture_output=True)
    if r.returncode != 0:
        print(f"  [{label}] FAILED (exit {r.returncode})")
        if r.stderr.strip(): print(f"  [{label}] STDERR: {r.stderr.strip()}")
    return r

def main():
    for i in range(N_ITERS):
        for j in range(1, N_CANDS+1):
            cand_dir = WORK_DIR / f"iter_{i}_cand_{j}"
            print(f"[CHECK] {cand_dir}")  # Log every candidate directory checked
            if not cand_dir.exists():
                print(f"[SKIP] {cand_dir} does not exist")
                continue
            print(f"[Partial Node5] {cand_dir}")
            try:
                # Step 0: Convert .trr to .xtc
                run_cmd('echo 0 | gmx trjconv -s md_0_10.tpr -f md_0_10.trr -o md_0_10.xtc', str(cand_dir), f"Trjconv iter_{i}_cand_{j}")
                # Step 1: First gmx rms (Backbone Backbone)
                run_cmd('echo 2 2 | gmx rms -s md_0_10.tpr -f md_0_10.xtc -o rmsd.xvg', str(cand_dir), f"RMSD iter_{i}_cand_{j}")
            except Exception as e:
                print(f"  [ERROR] {cand_dir}: {e}")
    print("Partial analyze_outputs rerun complete.")

if __name__ == "__main__":
    main()
