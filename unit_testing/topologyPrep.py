from pathlib import Path
import shutil
import subprocess
import sys


def _append_block_once(topol_path: Path, lines: list[str]) -> None:
    block_text = "\n".join(lines)
    existing = topol_path.read_text(encoding="utf-8") if topol_path.exists() else ""
    if block_text in existing:
        return
    with topol_path.open("a", encoding="utf-8") as handle:
        handle.write(block_text)


def step1_initialize_topol(topol_path: Path) -> dict:
    step1_lines = [
        "; Include forcefield parameters",
        '#include "amber99sb-ildn.ff/forcefield.itp"',
        "",
    ]
    topol_path.write_text("\n".join(step1_lines), encoding="utf-8")
    return {"topol": str(topol_path)}


def step1b_add_atomtype_includes(topol_path: Path) -> dict:
    step1b_lines = [
        "; Include atomtype parameters",
        '#include "FirstSensorStructure_atomtypes.itp"',
        '#include "fentanyl_atomtypes.itp"',
        "",
    ]
    _append_block_once(topol_path, step1b_lines)
    return {
        "topol": str(topol_path),
        "included_lines": step1b_lines,
    }


def step4_add_sensor_topology_include(topol_path: Path) -> dict:
    step4_lines = [
        "; Include FirstSensorStructure_GMX.itp topology",
        '#include "FirstSensorStructure_GMX.itp"',
        "",
    ]
    _append_block_once(topol_path, step4_lines)
    return {"topol": str(topol_path)}


def step7_add_sensor_restraint_include(topol_path: Path) -> dict:
    step7_lines = [
        "; Include Sensor restraints",
        "#ifdef POSRES",
        '#include "posre.itp"',
        "#endif",
        "",
    ]
    _append_block_once(topol_path, step7_lines)
    return {
        "topol": str(topol_path),
        "included_lines": step7_lines,
    }


def step8_add_ligand_topology_include(topol_path: Path) -> dict:
    step8_lines = [
        "; Include ligand parameters",
        '#include "fentanyl_GMX.itp"',
        "",
    ]
    _append_block_once(topol_path, step8_lines)
    return {
        "topol": str(topol_path),
        "included_lines": step8_lines,
    }


def step10_add_ligand_restraint_include(topol_path: Path) -> dict:
    step10_lines = [
        "; Include ligand restraints",
        "#ifdef POSRES_LIG",
        '#include "posre_fentanyl.itp"',
        "#endif",
        "",
    ]
    _append_block_once(topol_path, step10_lines)
    return {
        "topol": str(topol_path),
        "included_lines": step10_lines,
    }


def step11_add_water_and_system(topol_path: Path) -> dict:
    step11_lines = [
        "; Include water parameters",
        '#include "amber99sb-ildn.ff/tip3p.itp"',
        "",
        "[ system ]",
        "FirstSensorStructure in water",
        "",
    ]
    _append_block_once(topol_path, step11_lines)
    return {
        "topol": str(topol_path),
        "included_lines": step11_lines,
    }


def _parse_moleculetype_name(itp_path: Path) -> str:
    lines = itp_path.read_text(encoding="utf-8").splitlines()
    in_moleculetype = False

    for line in lines:
        stripped = line.strip()
        if stripped.lower() == "[ moleculetype ]":
            in_moleculetype = True
            continue

        if not in_moleculetype:
            continue

        if not stripped or stripped.startswith(";"):
            continue

        parts = stripped.split()
        if not parts:
            continue
        return parts[0]

    raise ValueError(f"Could not parse moleculetype name from {itp_path}")


def step12_add_molecules_block(topol_path: Path, sensor_itp: Path, fentanyl_itp: Path) -> dict:
    sensor_name = _parse_moleculetype_name(sensor_itp)
    fentanyl_name = _parse_moleculetype_name(fentanyl_itp)

    step12_lines = [
        "[ molecules ]",
        "; Compound        nmols",
        f" {sensor_name} 1",
        f" {fentanyl_name} 1",
        "",
    ]

    _append_block_once(topol_path, step12_lines)

    return {
        "topol": str(topol_path),
        "included_lines": step12_lines,
        "sensor_name": sensor_name,
        "fentanyl_name": fentanyl_name,
    }


def step9_generate_ligand_restraints(work_dir: Path, fentanyl_gro_source: Path) -> dict:
    work_dir = work_dir.resolve()
    fentanyl_gro_source = fentanyl_gro_source.resolve()

    if not fentanyl_gro_source.exists():
        raise FileNotFoundError(f"Fentanyl GRO not found at {fentanyl_gro_source}")

    index_path = work_dir / "index_fentanyl.ndx"
    posre_path = work_dir / "posre_fentanyl.itp"

    _run_cmd(
        cmd=f'gmx make_ndx -f "{fentanyl_gro_source}" -o "{index_path}"',
        cwd=work_dir,
        input_text="0 & ! a H*\nq\n",
    )

    group_names = _ndx_group_names(index_path)
    if not group_names:
        raise RuntimeError(f"No groups found in generated index file {index_path}")

    ligand_heavy_group = group_names[-1]

    _run_cmd(
        cmd=f'gmx genrestr -f "{fentanyl_gro_source}" -n "{index_path}" -o "{posre_path}" -fc 1000 1000 1000',
        cwd=work_dir,
        input_text=f"{ligand_heavy_group}\n",
    )

    if not posre_path.exists() or posre_path.stat().st_size == 0:
        raise RuntimeError(f"posre_fentanyl.itp was not created correctly at {posre_path}")

    return {
        "fentanyl_gro_source": str(fentanyl_gro_source),
        "index": str(index_path),
        "posre": str(posre_path),
        "selected_group": ligand_heavy_group,
    }


def _run_cmd(cmd: str, cwd: Path, input_text: str | None = None) -> subprocess.CompletedProcess:
    result = subprocess.run(
        cmd,
        shell=True,
        cwd=str(cwd),
        text=True,
        capture_output=True,
        input=input_text,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed: {cmd}\n"
            f"cwd: {cwd}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )
    return result


def _ndx_group_names(index_path: Path) -> list[str]:
    names: list[str] = []
    for line in index_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            names.append(stripped.strip("[]").strip())
    return names


def step6_generate_sensor_restraints(work_dir: Path, sensor_gro: Path) -> dict:
    work_dir = work_dir.resolve()
    sensor_gro = sensor_gro.resolve()

    if not sensor_gro.exists():
        raise FileNotFoundError(f"Sensor GRO not found at {sensor_gro}")

    index_path = work_dir / "index_FirstSensorStructure.ndx"
    posre_path = work_dir / "posre.itp"

    _run_cmd(
        cmd=f'gmx make_ndx -f "{sensor_gro}" -o "{index_path}"',
        cwd=work_dir,
        input_text="0 & ! a H*\nq\n",
    )

    group_names = _ndx_group_names(index_path)
    if not group_names:
        raise RuntimeError(f"No groups found in generated index file {index_path}")

    # make_ndx appends the newly created group at the end.
    sensor_heavy_group = group_names[-1]

    _run_cmd(
        cmd=f'gmx genrestr -f "{sensor_gro}" -n "{index_path}" -o "{posre_path}" -fc 1000 1000 1000',
        cwd=work_dir,
        input_text=f"{sensor_heavy_group}\n",
    )

    if not posre_path.exists() or posre_path.stat().st_size == 0:
        raise RuntimeError(f"posre.itp was not created correctly at {posre_path}")

    return {
        "sensor_gro": str(sensor_gro),
        "index": str(index_path),
        "posre": str(posre_path),
        "selected_group": sensor_heavy_group,
    }


def _normalize_atomtype_row(row: str) -> str | None:
    base = row.split(";", 1)[0].strip()
    if not base:
        return None
    return " ".join(base.split())


def _read_atomtypes_rows(atomtypes_path: Path) -> tuple[list[str], list[str]]:
    lines = atomtypes_path.read_text(encoding="utf-8").splitlines()

    in_atomtypes = False
    prefix: list[str] = []
    rows: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not in_atomtypes:
            if stripped.lower() == "[ atomtypes ]":
                in_atomtypes = True
                prefix.append("[ atomtypes ]")
            continue

        if stripped == "" or stripped.startswith(";"):
            if not rows:
                prefix.append(line)
            continue

        rows.append(line)

    if not in_atomtypes:
        raise ValueError(f"[ atomtypes ] section not found in {atomtypes_path}")

    if len(prefix) == 1:
        prefix.append(";name   bond_type     mass     charge   ptype   sigma         epsilon")

    return prefix, rows


def _write_atomtypes_rows(atomtypes_path: Path, prefix: list[str], rows: list[str]) -> None:
    out_lines = [*prefix, *rows, ""]
    atomtypes_path.write_text("\n".join(out_lines), encoding="utf-8")


def _unique_rows(rows: list[str]) -> tuple[list[str], int]:
    seen: set[str] = set()
    unique: list[str] = []
    removed = 0

    for row in rows:
        key = _normalize_atomtype_row(row)
        if key is None:
            continue
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        unique.append(row)

    return unique, removed


def step5_deduplicate_atomtypes(sensor_atomtypes_itp: Path, fentanyl_atomtypes_itp: Path) -> dict:
    sensor_prefix, sensor_rows = _read_atomtypes_rows(sensor_atomtypes_itp)
    fentanyl_prefix, fentanyl_rows = _read_atomtypes_rows(fentanyl_atomtypes_itp)

    fentanyl_unique_rows, fentanyl_within_removed = _unique_rows(fentanyl_rows)
    sensor_unique_rows, sensor_within_removed = _unique_rows(sensor_rows)

    fentanyl_keys = {
        key
        for key in (_normalize_atomtype_row(row) for row in fentanyl_unique_rows)
        if key is not None
    }

    sensor_cross_filtered: list[str] = []
    sensor_cross_removed = 0
    for row in sensor_unique_rows:
        key = _normalize_atomtype_row(row)
        if key in fentanyl_keys:
            sensor_cross_removed += 1
            continue
        sensor_cross_filtered.append(row)

    _write_atomtypes_rows(fentanyl_atomtypes_itp, fentanyl_prefix, fentanyl_unique_rows)
    _write_atomtypes_rows(sensor_atomtypes_itp, sensor_prefix, sensor_cross_filtered)

    return {
        "sensor_atomtypes_itp": str(sensor_atomtypes_itp),
        "fentanyl_atomtypes_itp": str(fentanyl_atomtypes_itp),
        "sensor_within_removed": sensor_within_removed,
        "fentanyl_within_removed": fentanyl_within_removed,
        "sensor_cross_removed": sensor_cross_removed,
        "sensor_final_rows": len(sensor_cross_filtered),
        "fentanyl_final_rows": len(fentanyl_unique_rows),
    }


def step2_extract_sensor_atomtypes(
    sensor_itp: Path,
    atomtypes_itp: Path,
) -> dict:
    lines = sensor_itp.read_text(encoding="utf-8").splitlines()

    atomtypes_start = None
    moleculetype_start = None

    for index, line in enumerate(lines):
        stripped = line.strip().lower()
        if stripped == "[ atomtypes ]" and atomtypes_start is None:
            atomtypes_start = index
        if stripped == "[ moleculetype ]" and atomtypes_start is not None:
            moleculetype_start = index
            break

    if atomtypes_start is None:
        raise ValueError(f"[ atomtypes ] section not found in {sensor_itp}")
    if moleculetype_start is None:
        raise ValueError(f"[ moleculetype ] section not found after [ atomtypes ] in {sensor_itp}")

    atomtypes_lines = lines[atomtypes_start:moleculetype_start]
    if not atomtypes_lines:
        raise ValueError(f"No atomtypes lines extracted from {sensor_itp}")

    atomtypes_itp.write_text("\n".join(atomtypes_lines) + "\n", encoding="utf-8")

    # Keep original preamble/header lines and remove only the extracted
    # atomtypes block from the source ITP in place.
    stripped_lines = lines[:atomtypes_start] + lines[moleculetype_start:]
    sensor_itp.write_text("\n".join(stripped_lines) + "\n", encoding="utf-8")

    return {
        "sensor_itp": str(sensor_itp),
        "atomtypes_itp": str(atomtypes_itp),
        "atomtypes_start_line": atomtypes_start + 1,
        "moleculetype_start_line": moleculetype_start + 1,
    }


def step3_extract_fentanyl_atomtypes(
    fentanyl_source_itp: Path,
    fentanyl_work_itp: Path,
    atomtypes_itp: Path,
) -> dict:
    if not fentanyl_source_itp.exists():
        raise FileNotFoundError(f"fentanyl_GMX.itp not found at {fentanyl_source_itp}")

    # Keep resources file untouched: copy first, then modify the candidate-local copy.
    shutil.copy2(fentanyl_source_itp, fentanyl_work_itp)
    lines = fentanyl_work_itp.read_text(encoding="utf-8").splitlines()

    atomtypes_start = None
    moleculetype_start = None

    for index, line in enumerate(lines):
        stripped = line.strip().lower()
        if stripped == "[ atomtypes ]" and atomtypes_start is None:
            atomtypes_start = index
        if stripped == "[ moleculetype ]" and atomtypes_start is not None:
            moleculetype_start = index
            break

    if atomtypes_start is None:
        raise ValueError(f"[ atomtypes ] section not found in {fentanyl_work_itp}")
    if moleculetype_start is None:
        raise ValueError(f"[ moleculetype ] section not found after [ atomtypes ] in {fentanyl_work_itp}")

    atomtypes_lines = lines[atomtypes_start:moleculetype_start]
    if not atomtypes_lines:
        raise ValueError(f"No atomtypes lines extracted from {fentanyl_work_itp}")

    atomtypes_itp.write_text("\n".join(atomtypes_lines) + "\n", encoding="utf-8")

    # Keep original preamble/header lines and remove only the extracted
    # atomtypes block from the candidate-local fentanyl ITP.
    stripped_lines = lines[:atomtypes_start] + lines[moleculetype_start:]
    fentanyl_work_itp.write_text("\n".join(stripped_lines) + "\n", encoding="utf-8")

    return {
        "fentanyl_source_itp": str(fentanyl_source_itp),
        "fentanyl_work_itp": str(fentanyl_work_itp),
        "atomtypes_itp": str(atomtypes_itp),
        "atomtypes_start_line": atomtypes_start + 1,
        "moleculetype_start_line": moleculetype_start + 1,
    }


def _default_fentanyl_source(work_dir: Path) -> Path:
    candidate_local = work_dir / "resources" / "fentanyl_GMX.itp"
    unit_testing_level = work_dir.parent / "resources" / "fentanyl_GMX.itp"
    return candidate_local if candidate_local.exists() else unit_testing_level


def _default_fentanyl_gro_source(work_dir: Path) -> Path:
    candidate_local = work_dir / "resources" / "fentanyl_GMX.gro"
    unit_testing_level = work_dir.parent / "resources" / "fentanyl_GMX.gro"
    return candidate_local if candidate_local.exists() else unit_testing_level


def main() -> None:
    work_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
    sensor_itp = Path(sys.argv[2]) if len(sys.argv) > 2 else work_dir / "FirstSensorStructure_GMX.itp"
    fentanyl_source_itp = Path(sys.argv[3]) if len(sys.argv) > 3 else _default_fentanyl_source(work_dir)
    fentanyl_gro_source = Path(sys.argv[4]) if len(sys.argv) > 4 else _default_fentanyl_gro_source(work_dir)
    topol_path = work_dir / "topol.top"
    fentanyl_work_itp = work_dir / "fentanyl_GMX.itp"
    atomtypes_itp = work_dir / "FirstSensorStructure_atomtypes.itp"
    fentanyl_atomtypes_itp = work_dir / "fentanyl_atomtypes.itp"

    step1_result = step1_initialize_topol(topol_path=topol_path)

    result = step2_extract_sensor_atomtypes(
        sensor_itp=sensor_itp,
        atomtypes_itp=atomtypes_itp,
    )

    fentanyl_result = step3_extract_fentanyl_atomtypes(
        fentanyl_source_itp=fentanyl_source_itp,
        fentanyl_work_itp=fentanyl_work_itp,
        atomtypes_itp=fentanyl_atomtypes_itp,
    )
    step5_result = step5_deduplicate_atomtypes(
        sensor_atomtypes_itp=atomtypes_itp,
        fentanyl_atomtypes_itp=fentanyl_atomtypes_itp,
    )
    step1b_result = step1b_add_atomtype_includes(topol_path=topol_path)
    step4_result = step4_add_sensor_topology_include(topol_path=topol_path)
    step6_result = step6_generate_sensor_restraints(
        work_dir=work_dir,
        sensor_gro=work_dir / "FirstSensorStructure_GMX.gro",
    )
    step7_result = step7_add_sensor_restraint_include(topol_path=topol_path)
    step8_result = step8_add_ligand_topology_include(topol_path=topol_path)
    step9_result = step9_generate_ligand_restraints(
        work_dir=work_dir,
        fentanyl_gro_source=fentanyl_gro_source,
    )
    step10_result = step10_add_ligand_restraint_include(topol_path=topol_path)
    step11_result = step11_add_water_and_system(topol_path=topol_path)
    step12_result = step12_add_molecules_block(
        topol_path=topol_path,
        sensor_itp=sensor_itp,
        fentanyl_itp=fentanyl_work_itp,
    )

    print("Step 1, Step 1b, Step 2, Step 3, Step 4, Step 5, Step 6, Step 7, Step 8, Step 9, Step 10, Step 11 and Step 12 complete")
    print(f"  Step 1 topol file: {step1_result['topol']}")
    print(f"  Sensor ITP: {result['sensor_itp']}")
    print(f"  Atomtypes ITP: {result['atomtypes_itp']}")
    print("  Step 2: Sensor ITP was updated in place (atomtypes block removed)")
    print(f"  Extracted lines: {result['atomtypes_start_line']} to {result['moleculetype_start_line'] - 1}")
    print(f"  Fentanyl source ITP: {fentanyl_result['fentanyl_source_itp']}")
    print(f"  Fentanyl working ITP: {fentanyl_result['fentanyl_work_itp']}")
    print("  Step 3: Fentanyl working ITP was updated in place (atomtypes block removed)")
    print(f"  Fentanyl atomtypes ITP: {fentanyl_result['atomtypes_itp']}")
    print(f"  Fentanyl extracted lines: {fentanyl_result['atomtypes_start_line']} to {fentanyl_result['moleculetype_start_line'] - 1}")
    print(f"  Step 4 topol file updated: {step4_result['topol']}")
    print("  Step 5: atomtypes deduplication complete")
    print(f"    Sensor duplicates removed (within file): {step5_result['sensor_within_removed']}")
    print(f"    Fentanyl duplicates removed (within file): {step5_result['fentanyl_within_removed']}")
    print(f"    Sensor duplicates removed (vs fentanyl): {step5_result['sensor_cross_removed']}")
    print(f"    Sensor final rows: {step5_result['sensor_final_rows']}")
    print(f"    Fentanyl final rows: {step5_result['fentanyl_final_rows']}")
    print(f"  Step 1b topol file updated: {step1b_result['topol']}")
    print("  Step 1b included lines:")
    for line in step1b_result["included_lines"]:
        print(f"    {line}")
    print(f"  Step 6 sensor GRO: {step6_result['sensor_gro']}")
    print(f"  Step 6 index file: {step6_result['index']}")
    print(f"  Step 6 posre file: {step6_result['posre']}")
    print(f"  Step 6 selected index group: {step6_result['selected_group']}")
    print(f"  Step 7 topol file updated: {step7_result['topol']}")
    print("  Step 7 included lines:")
    for line in step7_result["included_lines"]:
        print(f"    {line}")
    print(f"  Step 8 topol file updated: {step8_result['topol']}")
    print("  Step 8 included lines:")
    for line in step8_result["included_lines"]:
        print(f"    {line}")
    print(f"  Step 9 fentanyl GRO source: {step9_result['fentanyl_gro_source']}")
    print(f"  Step 9 index file: {step9_result['index']}")
    print(f"  Step 9 posre file: {step9_result['posre']}")
    print(f"  Step 9 selected index group: {step9_result['selected_group']}")
    print(f"  Step 10 topol file updated: {step10_result['topol']}")
    print("  Step 10 included lines:")
    for line in step10_result["included_lines"]:
        print(f"    {line}")
    print(f"  Step 11 topol file updated: {step11_result['topol']}")
    print("  Step 11 included lines:")
    for line in step11_result["included_lines"]:
        print(f"    {line}")
    print(f"  Step 12 topol file updated: {step12_result['topol']}")
    print(f"  Step 12 sensor molecule name: {step12_result['sensor_name']}")
    print(f"  Step 12 fentanyl molecule name: {step12_result['fentanyl_name']}")
    print("  Step 12 included lines:")
    for line in step12_result["included_lines"]:
        print(f"    {line}")


if __name__ == "__main__":
    main()