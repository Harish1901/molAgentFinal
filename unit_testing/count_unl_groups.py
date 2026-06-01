def count_unl_groups(gro_path):
    count_1 = 0
    count_2 = 0
    with open(gro_path) as f:
        for line in f:
            parts = line.split()
            if "UNL" in parts:
                if len(parts) > 0 and parts[0] == "1":
                    count_1 += 1
                elif len(parts) > 0 and parts[0] == "2":
                    count_2 += 1
    return count_1, count_2

def main():
    gro_path = "iter_0_cand_1 copy/system.gro"
    count_1, count_2 = count_unl_groups(gro_path)
    print(f"Count where first column is 1 and line contains UNL: {count_1}")
    print(f"Count where first column is 2 and line contains UNL: {count_2}")
    # ...rest of your CLI code...

if __name__ == "__main__":
    main()