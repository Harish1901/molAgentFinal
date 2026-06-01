# NVIDIA RTX 5090 Linux Setup for NodeTester

This guide sets up your Linux machine (with NVIDIA RTX 5090) to run:

- REINVENT4 generation
- ACPYPE parameterization
- GROMACS MD (GPU-accelerated)
- gmx_MMPBSA analysis
- NodeTester Python pipeline

It is written for Ubuntu 22.04/24.04. If you use another distro, adapt package manager commands.

## 0. Hardware and OS Assumptions

- Linux (Ubuntu recommended)
- NVIDIA RTX 5090 installed
- Sudo access
- Internet access
- At least 64 GB RAM recommended for multi-candidate MD

## 1. System Update and Base Tools

```bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y build-essential git wget curl cmake pkg-config \
  software-properties-common ca-certificates gnupg lsb-release
```

## 2. Install NVIDIA Driver and Verify GPU

Install Ubuntu's tested NVIDIA driver first:

```bash
ubuntu-drivers devices
sudo ubuntu-drivers autoinstall
sudo reboot
```

After reboot:

```bash
nvidia-smi
```

Expected: your RTX 5090 appears with a valid driver version.

## 3. Install Miniconda (Recommended)

```bash
cd ~
wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -O miniconda.sh
bash miniconda.sh -b -p "$HOME/miniconda3"
eval "$($HOME/miniconda3/bin/conda shell.bash hook)"
conda init
```

Open a new shell, then verify:

```bash
conda --version
```

## 4. Create Main Python Environment (NodeTester + REINVENT)

```bash
conda create -n mol-agent python=3.10 -y
conda activate mol-agent
```

Install Python libs used by node_tester.py:

```bash
pip install --upgrade pip
pip install anthropic google-generativeai python-dotenv matplotlib
```

## 5. Clone/Prepare Project

```bash
mkdir -p ~/work
cd ~/work
# If already cloned elsewhere, skip clone and use your existing path
# git clone <your-repo-or-folder-source>
```

Your expected structure should include:

- REINVENT4/
- unit_testing/

## 6. Install REINVENT4 (GPU-enabled Torch)

Go to REINVENT4 and run installer with CUDA profile.

```bash
cd /path/to/molResearch/REINVENT4
conda activate mol-agent
python install.py cu128
```

Verify:

```bash
reinvent --help
python -c "import torch; print('CUDA available:', torch.cuda.is_available()); print('GPU count:', torch.cuda.device_count())"
```

## 7. Install GROMACS (GPU Build)

There are two paths. Prefer A first.

### A) Conda-forge (fastest to get running)

```bash
conda activate mol-agent
conda install -c conda-forge gromacs -y
```

Verify:

```bash
gmx --version
```

Check that GPU support is enabled in build features.

### B) Build from source (if you need latest CUDA tuning)

```bash
sudo apt install -y fftw3-dev libhwloc-dev
cd ~/work
wget https://ftp.gromacs.org/gromacs/gromacs-2024.4.tar.gz
tar -xzf gromacs-2024.4.tar.gz
cd gromacs-2024.4
mkdir build && cd build
cmake .. \
  -DGMX_BUILD_OWN_FFTW=ON \
  -DGMX_GPU=CUDA \
  -DGMX_MPI=OFF \
  -DGMX_OPENMP=ON \
  -DREGRESSIONTEST_DOWNLOAD=OFF \
  -DCMAKE_INSTALL_PREFIX=$HOME/gromacs
make -j"$(nproc)"
make install
source $HOME/gromacs/bin/GMXRC
```

Verify:

```bash
gmx --version
```

## 8. Install ACPYPE + AmberTools

ACPYPE depends on AmberTools utilities.

```bash
conda activate mol-agent
conda install -c conda-forge ambertools -y
pip install acpype
```

Verify:

```bash
acpype -h
antechamber -h
```

## 9. Create Separate gmx_MMPBSA Environment

Your NodeTester currently expects a dedicated env for this tool.

```bash
conda create -n mmpbsa_env python=3.11 -y
conda activate mmpbsa_env
conda install -c conda-forge -c bioconda gromacs ambertools gmx_mmpbsa -y
```

Verify:

```bash
gmx_MMPBSA --help
which gmx_MMPBSA
which gmx
```

## 10. Configure Environment Variables for API Keys

Do not hardcode keys in scripts. Use .env in unit_testing.

```bash
cd /path/to/molResearch/unit_testing
cat > .env << 'EOF'
ANTHROPIC_API_KEY=YOUR_ANTHROPIC_KEY
GEMINI_API_KEY=YOUR_GEMINI_KEY
EOF
chmod 600 .env
```

## 11. Make node_tester.py Linux-safe (Important)

Your current node_tester.py includes hardcoded macOS absolute paths for:

- gmx_MMPBSA
- gmx inside mmpbsa_env

Replace those with Linux paths or environment-driven values before running.

Recommended runtime exports:

```bash
export MMPBSA_ENV_PREFIX="$HOME/miniconda3/envs/mmpbsa_env"
export GMX_MMPBSA_BIN="$MMPBSA_ENV_PREFIX/bin/gmx_MMPBSA"
export GMX_BIN="$MMPBSA_ENV_PREFIX/bin/gmx"
```

If your script is not yet reading these variables, patch it first.

## 12. Quick Validation Checklist

Run all checks before long simulations:

```bash
# GPU visible
nvidia-smi

# Python env active
conda activate mol-agent
python -c "import anthropic, google.generativeai, matplotlib, dotenv; print('python deps ok')"

# REINVENT available
reinvent --help

# GROMACS available
gmx --version

# ACPYPE available
acpype -h

# MMPBSA env and binaries
conda activate mmpbsa_env
gmx_MMPBSA --help
gmx --version
```

## 13. First Test Run (Short and Safe)

Run one candidate first before full parallel workload.

```bash
cd /path/to/molResearch/unit_testing
conda activate mol-agent

python - << 'PY'
from node_tester import NodeTester

t = NodeTester()
c = t.reinvent4_generate(iteration=0)
c = c[:1]
c = t.acpype_forcefield(c)
c = t.prepare_system(c)
c = t.run_gromacs(c)
print('Node4 short test done for', len(c), 'candidate')
PY
```

If successful, proceed to Node 5-7 and then scale candidate count/workers.

## 14. Recommended Initial Performance Settings (RTX 5090)

Start conservative, then scale:

- N_WORKERS: 1 or 2
- mdrun thread count per candidate (-nt): 4 to 8 depending on CPU cores
- increase only after observing GPU utilization and wall-clock speed

Monitor during run:

```bash
watch -n 1 nvidia-smi
```

If GPU utilization is low and CPU has headroom, increase workload gradually.

## 15. Common Issues and Fixes

1. gmx shows CPU-only build:
- Install/build GPU-enabled GROMACS and re-check gmx --version.

2. ACPYPE fails due to AmberTools missing:
- Ensure antechamber is installed and on PATH in active env.

3. gmx_MMPBSA cannot find gmx_MMPBSA_ana:
- Main CLI may still work; analyzer GUI is optional. Keep command-line outputs.

4. Script fails due to absolute macOS paths:
- Replace with env variables or Linux paths.

5. API key errors at Node 7/9:
- Verify .env exists and keys are exported/loaded.

## 16. Optional: Run in tmux for Long Jobs

```bash
sudo apt install -y tmux
tmux new -s md
# run your pipeline
# detach: Ctrl+b then d
# reattach:
tmux attach -t md
```

## 17. Summary

Minimum required stack on Linux RTX 5090:

- NVIDIA driver + CUDA-compatible stack
- conda env for REINVENT + node_tester Python deps
- GPU-enabled GROMACS
- ACPYPE + AmberTools
- separate mmpbsa_env with gmx_MMPBSA
- node_tester.py updated to remove macOS hardcoded binary paths

Once these are set, your pipeline is ready for high-performance execution on the GPU machine.
