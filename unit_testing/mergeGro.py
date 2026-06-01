#!/usr/bin/env python3
from pathlib import Path

def read_gro(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) < 3:
        raise ValueError(f"{path} is too short to be a valid .gro file")
    try:
        atom_count = int(lines[1].strip())
    except ValueError as e:
        raise ValueError(f"Line 2 in {path} must be an integer atom count") from e
    return lines, atom_count

def merge_gro(
    fetanyl_file=None,
    sensor_file=None,
    output_file=None,
    fentanyl_translate_x=1.0,
):
    script_dir = Path(__file__).parent
    if fetanyl_file:
        fetanyl_path = Path(fetanyl_file)
    else:
        resources_path = script_dir / "resources" / "fentanyl_GMX.gro"
        legacy_path = script_dir / "Fentanyl" / "fentanyl_GMX.gro"
        fetanyl_path = resources_path if resources_path.exists() else legacy_path
    sensor_path = Path(sensor_file) if sensor_file else Path("FirstSensorStructure_GMX.gro")
    output_path = Path(output_file) if output_file else Path("system.gro")

    fetanyl_lines, fetanyl_count = read_gro(fetanyl_path)
    sensor_lines, sensor_count = read_gro(sensor_path)

    # Sensor atom lines: skip first 2 lines and last line
    sensor_atom_lines = sensor_lines[2:-1]

    # Optional safety check: atom lines count should match line-2 count
    if len(sensor_atom_lines) != sensor_count:
        raise ValueError(
            f"{sensor_file}: expected {sensor_count} atom lines, found {len(sensor_atom_lines)}"
        )

    # Fetanyl structure:
    # line 0 -> title
    # line 1 -> atom count
    # lines 2:-1 -> atom lines
    # line -1 -> box line
    fetanyl_header = fetanyl_lines[0]
    fetanyl_atom_lines = fetanyl_lines[2:-1]
    fetanyl_box_line = fetanyl_lines[-1]

    if len(fetanyl_atom_lines) != fetanyl_count:
        raise ValueError(
            f"{fetanyl_file}: expected {fetanyl_count} atom lines, found {len(fetanyl_atom_lines)}"
        )

    total_atoms = fetanyl_count + sensor_count

    # Process sensor atoms: keep residue ID 1
    processed_sensor_lines = []
    for i, line in enumerate(sensor_atom_lines, start=1):
        # GRO format: residue number (5), residue name (5), atom name (5), 
        # atom number (5), position (8x3), velocity (8x3)
        resid = 1
        line_out = f"{resid:5d}{line[5:10]}{line[10:15]}{i:5d}{line[20:]}"
        processed_sensor_lines.append(line_out)

    # Process fentanyl atoms: translate X by +fentanyl_translate_x, set residue ID 2, renumber serially
    processed_fentanyl_lines = []
    for i, line in enumerate(fetanyl_atom_lines, start=sensor_count + 1):
        resid = 2
        # Extract coordinates from fixed-width columns
        x_str = line[20:28]
        y_str = line[28:36]
        z_str = line[36:44]
        try:
            x = float(x_str) + fentanyl_translate_x
            y = float(y_str)
            z = float(z_str)
        except ValueError:
            raise ValueError(f"Could not parse coordinates from fentanyl line: {line}")
        
        # Format coordinates back into fixed-width format (8 chars, 3 decimals)
        x_fmt = f"{x:8.3f}"
        y_fmt = f"{y:8.3f}"
        z_fmt = f"{z:8.3f}"
        
        # Extract velocities (if present)
        if len(line) >= 68:
            vel_part = line[44:]
        else:
            vel_part = ""
        
        # Reconstruct line with new residue ID, new atom serial, translated coordinates
        line_out = f"{resid:5d}{line[5:10]}{line[10:15]}{i:5d}{x_fmt}{y_fmt}{z_fmt}{vel_part}"
        processed_fentanyl_lines.append(line_out)

    # Build new file:
    # sensor atom lines first, then fentanyl atom lines (translated + renumbered)
    new_lines = []
    new_lines.append(fetanyl_header)
    new_lines.append(f"{total_atoms}")
    new_lines.extend(processed_sensor_lines)
    new_lines.extend(processed_fentanyl_lines)
    new_lines.append(fetanyl_box_line)

    output_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    print(f"Created {output_file} with {total_atoms} atoms (sensor resid=1, fentanyl resid=2, fentanyl translated +{fentanyl_translate_x} nm in X)")

if __name__ == "__main__":
    import sys
    args = sys.argv[1:]
    merge_gro(
        sensor_file=args[0] if len(args) > 0 else None,
        output_file=args[1] if len(args) > 1 else None,
    )