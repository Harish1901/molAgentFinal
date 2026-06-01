import re
import json
from pathlib import Path

def parse_md_results(dat_path):
    results = {}
    with open(dat_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    # Helper to find section and extract ΔTOTAL Average
    def extract_delta_total(section_name):
        in_section = False
        in_delta = False
        for i, line in enumerate(lines):
            if section_name in line:
                in_section = True
            if in_section and 'Delta (Complex - Receptor - Ligand):' in line:
                in_delta = True
            if in_delta and line.strip().startswith('ΔTOTAL'):
                # Split by whitespace, Average is 2nd column
                parts = line.split()
                if len(parts) > 1:
                    return float(parts[1])
        return None

    gb = extract_delta_total('GENERALIZED BORN:')
    pb = extract_delta_total('POISSON BOLTZMANN:')
    results['GENERALIZED_BORN_DELTA_TOTAL'] = gb
    results['POISSON_BOLTZMANN_DELTA_TOTAL'] = pb
    return results

if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        print("Usage: python parse_results.py <MD_RESULTS.dat>")
        exit(1)
    dat_path = Path(sys.argv[1])
    if not dat_path.exists():
        print(f"File not found: {dat_path}")
        exit(1)
    res = parse_md_results(dat_path)
    print(json.dumps(res, indent=2))
