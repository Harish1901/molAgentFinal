import matplotlib.pyplot as plt
from pathlib import Path

N_CANDS = 10
N_ITERS = 1
WORK_DIR = Path('.')

# Helper to read .xvg files (ignores comments/metadata)
def read_xvg(filename):
    x, y = [], []
    with open(filename) as f:
        for line in f:
            if line.startswith(('#', '@')):
                continue
            parts = line.split()
            if len(parts) >= 2:
                x.append(float(parts[0]))
                y.append(float(parts[1]))
    return x, y

plt.figure(figsize=(10, 6))
for i in range(N_ITERS):
    for j in range(1, N_CANDS+1):
        xvg_path = WORK_DIR / f"iter_{i}_cand_{j}" / "rmsd.xvg"
        if xvg_path.exists():
            x, y = read_xvg(xvg_path)
            plt.plot(x, y, label=f"iter_{i}_cand_{j}")
        else:
            print(f"[SKIP] {xvg_path} not found")

plt.xlabel('Time (ps)')
plt.ylabel('RMSD (nm)')
plt.title('RMSD vs Time for All Candidates')
plt.legend()
plt.tight_layout()
plt.show()
