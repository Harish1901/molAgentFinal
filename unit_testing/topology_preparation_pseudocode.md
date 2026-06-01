# Topology Preparation Pseudocode

This file translates the SME guidance into an implementation-oriented pseudocode plan.
It is intentionally not executable code.

## Goal

For each candidate sensor produced by ACPYPE, assemble a candidate-specific `topol.top`
using:

- common forcefield and water includes
- common fentanyl topology inputs
- candidate-specific sensor topology inputs
- merged non-duplicated atomtypes
- matching molecule names in `[ molecules ]`

## Assumed Inputs

- Common files:
  - `amber99sb-ildn.ff/forcefield.itp`
  - `amber99sb-ildn.ff/tip3p.itp`
  - `fentanyl_GMX.itp`
  - `posre_fentanyl.itp` or source structure to generate it
- Candidate-specific files in each candidate folder:
  - `FirstSensorStructure_GMX.itp`
  - `FirstSensorStructure_GMX.gro`
  - `posre.itp` or source structure to generate it
- Optional template/scaffold for `topol.top`

## High-Level Algorithm

### prepare_topology(candidate_dir, common_dir)

1. Resolve candidate-specific paths.
2. Resolve common/shared paths.
3. Validate that required files exist.
4. Read sensor `.itp` and fentanyl `.itp`.
5. Extract atomtypes block from both files.
6. Merge atomtypes into one combined atomtypes file.
7. Remove atomtypes block from sensor and fentanyl `.itp` content.
8. Determine sensor molecule name from sensor `.itp`.
9. Determine fentanyl molecule name from fentanyl `.itp`.
10. Ensure or generate restraint files.
11. Assemble `topol.top` in the correct include order.
12. Write generated files into candidate folder.
13. Validate that `[ molecules ]` names match `.itp` definitions.
14. Return paths to generated files.

## Detailed Pseudocode

### Step 1: Resolve Paths

```text
sensor_itp = candidate_dir / "FirstSensorStructure_GMX.itp"
sensor_gro = candidate_dir / "FirstSensorStructure_GMX.gro"
sensor_posre = candidate_dir / "posre.itp"

fentanyl_itp = common_dir / "fentanyl_GMX.itp"
fentanyl_posre = common_dir / "posre_fentanyl.itp"

combined_atomtypes = candidate_dir / "combined_atomtypes.itp"
sensor_itp_stripped = candidate_dir / "FirstSensorStructure_GMX_stripped.itp"
fentanyl_itp_local = candidate_dir / "fentanyl_GMX_stripped.itp"
topol_path = candidate_dir / "topol.top"
```

Note:
- Even if fentanyl is common, a local stripped copy may be useful so the runtime reads a
  self-contained candidate folder.
- If you prefer shared fentanyl files, keep the path shared and only generate the sensor-side files locally.

### Step 2: Validate Inputs

```text
assert sensor_itp exists
assert sensor_gro exists
assert fentanyl_itp exists
assert forcefield include path is available
assert tip3p include path is available
```

If any file is missing, fail with a clear message naming the candidate and missing path.

### Step 3: Extract Atomtypes Blocks

```text
sensor_atomtypes, sensor_body = split_itp_into_atomtypes_and_body(sensor_itp)
fentanyl_atomtypes, fentanyl_body = split_itp_into_atomtypes_and_body(fentanyl_itp)
```

Expected helper behavior:
- If `[ atomtypes ]` exists, capture that block until the next section header.
- Everything after that remains in the molecule body.
- If no atomtypes block exists, return an empty atomtypes list and unchanged body.

### Step 4: Merge Atomtypes

```text
merged_atomtypes = []

add all fentanyl atomtypes first
for each sensor atomtype:
    if equivalent atomtype already exists in merged_atomtypes:
        skip it
    else:
        append it
```

Duplicate rule:
- Prefer deduplication by full normalized definition, not only by atomtype name.
- If same name appears with different parameters, stop and raise a conflict error.

### Step 5: Write Combined Atomtypes File

```text
write combined_atomtypes with:

[ atomtypes ]
<merged atomtype lines>
```

This file should be included near the top of `topol.top`, after the forcefield include.

### Step 6: Write Stripped `.itp` Files

```text
write sensor_itp_stripped using sensor_body only
write fentanyl_itp_local using fentanyl_body only
```

These files should no longer contain the `[ atomtypes ]` section.

### Step 7: Determine Molecule Names

```text
sensor_mol_name = parse_moleculetype_name(sensor_body)
fentanyl_mol_name = parse_moleculetype_name(fentanyl_body)
```

Expected helper behavior:
- Find `[ moleculetype ]`
- Read the first non-comment, non-empty data line after the section header
- Use the first token on that line as the molecule name

This matters because `[ molecules ]` must use these names exactly.

### Step 8: Ensure Restraint Files

```text
if sensor_posre does not exist:
    either fail clearly
    or generate it from the sensor structure

if fentanyl_posre does not exist:
    either fail clearly
    or generate it from the fentanyl structure
```

SME intent allows either pre-existing files or `gmx genrestr` generation.

### Step 9: Assemble `topol.top`

Recommended order:

```text
; Include forcefield parameters
#include "amber99sb-ildn.ff/forcefield.itp"

; Include merged atomtypes
#include "combined_atomtypes.itp"

; Include sensor topology
#include "FirstSensorStructure_GMX_stripped.itp"

; Include sensor restraints
#ifdef POSRES
#include "posre.itp"
#endif

; Include fentanyl topology
#include "fentanyl_GMX_stripped.itp"

; Include ligand restraints
#ifdef POSRES_LIG
#include "posre_fentanyl.itp"
#endif

; Include water parameters
#include "amber99sb-ildn.ff/tip3p.itp"

[ system ]
FirstSensorStructure in water

[ molecules ]
; Compound                    nmols
<sensor_mol_name>             1
<fentanyl_mol_name>           1
SOL                           <solvent_count_or_placeholder>
```

Notes:
- `SOL` count may be updated later by `gmx solvate` / `gmx genion` depending on your workflow.
- If ions are added, topology counts may need to include `NA` / `CL` as well after ionization.

### Step 10: Validate Output

```text
assert topol.top exists
assert combined_atomtypes.itp exists
assert sensor_mol_name appears in [ molecules ]
assert fentanyl_mol_name appears in [ molecules ]
assert stripped sensor .itp has no [ atomtypes ] block
assert stripped fentanyl .itp has no [ atomtypes ] block
```

### Step 11: Return Metadata

```text
return {
    "topol": topol_path,
    "combined_atomtypes": combined_atomtypes,
    "sensor_molecule": sensor_mol_name,
    "fentanyl_molecule": fentanyl_mol_name,
}
```

## Helper Functions To Implement Later

### split_itp_into_atomtypes_and_body(itp_path)

Should:
- read file lines
- detect `[ atomtypes ]`
- collect lines in that block
- return:
  - `atomtypes_lines`
  - `body_lines`

### parse_moleculetype_name(itp_body_lines)

Should:
- locate `[ moleculetype ]`
- find first data row after comments/blank lines
- return first token as molecule name

### normalize_atomtype_line(line)

Should:
- strip comments for comparison
- normalize whitespace
- support duplicate detection by full parameter identity

## Suggested Error Cases

Raise explicit errors for:
- missing sensor `.itp`
- missing fentanyl `.itp`
- missing or unreadable restraint files
- conflicting atomtypes with same name but different parameters
- missing `[ moleculetype ]` section
- empty molecule name
- malformed topology include ordering

## Practical Design Choice Still Open

Two valid implementation styles are possible:

### Option A: Self-contained candidate folder

- Write all generated topology files into each candidate directory.
- Copy or create local stripped fentanyl files there.
- Easier for isolated per-candidate GROMACS execution.

### Option B: Shared common files + local sensor files

- Keep fentanyl/common files in one shared folder.
- Generate only candidate-specific files in each candidate folder.
- Saves space, but paths and concurrency rules need more care.

Given your current pipeline style, Option A is probably simpler operationally unless you want to optimize disk usage.
