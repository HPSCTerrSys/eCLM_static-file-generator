#!/usr/bin/env python3
"""
mkforestsite.py – Convert a single-site CLM5 surface data file to a
forest/vegetation-only configuration.

The modifications are:
  1. Land cover  – set natural vegetation to 100 % and crop, lake, wetland,
                   glacier and urban landunits to zero.
  2. Natural PFT – by default preserve and normalize the existing natural
                   PFT distribution, or set a single PFT with --pft-type,
                   or set explicit fractions with --pft-fractions.
  3. Crop types  – preserve and normalize the CFT distribution to 100 %.
                   CLM requires CFT fractions to sum to one even when the crop
                   landunit has zero weight.

Only single-site files (lsmlat = lsmlon = 1) are accepted.

Usage:
    python mkforestsite.py <surfdata.nc> [--pft-type <PFT>] [-o output.nc]
    python mkforestsite.py <surfdata.nc> --pft-fractions "1=80,7=20"
    python mkforestsite.py <surfdata.nc> --list-pfts
"""

import argparse
import datetime
import getpass
import os
import shutil
import sys
import warnings

import numpy as np
from netCDF4 import Dataset

try:
    import git
    _GIT_AVAILABLE = True
except ImportError:
    _GIT_AVAILABLE = False


# ---------------------------------------------------------------------------
# CLM5 natural PFT name table (indices as used in the surface data file)
# ---------------------------------------------------------------------------

NATPFT_NAMES = {
    0:  "Bare ground",
    1:  "Needleleaf evergreen tree – temperate",
    2:  "Needleleaf evergreen tree – boreal",
    3:  "Needleleaf deciduous tree – boreal",
    4:  "Broadleaf evergreen tree – tropical",
    5:  "Broadleaf evergreen tree – temperate",
    6:  "Broadleaf deciduous tree – tropical",
    7:  "Broadleaf deciduous tree – temperate",
    8:  "Broadleaf deciduous tree – boreal",
    9:  "Broadleaf evergreen shrub – temperate",
    10: "Broadleaf deciduous shrub – temperate",
    11: "Broadleaf deciduous shrub – boreal",
    12: "C3 arctic grass",
    13: "C3 grass (non-arctic)",
    14: "C4 grass",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def list_pfts(pct_nat_pft, natpft_indices):
    """Print available natural PFTs and their current fractions."""
    print("Available natural PFTs in this file:\n")
    print(f"  {'Index':>5}  {'Current [%]':>11}  Name")
    print(f"  {'-----':>5}  {'-----------':>11}  ----")
    values = np.asarray(pct_nat_pft[:], dtype=float).reshape(len(natpft_indices), -1)
    values = values[:, 0]
    for pos, idx in enumerate(natpft_indices):
        idx = int(idx)
        name = NATPFT_NAMES.get(idx, f"Unknown PFT {idx}")
        print(f"  {idx:>5}  {values[pos]:>11.4f}  {name}")


def resolve_pft_type(pft_type_arg, natpft_indices):
    """Resolve a PFT argument to (global_pft_index, array_position)."""
    natpft_list = [int(x) for x in natpft_indices]
    try:
        requested = int(pft_type_arg)
        if requested not in natpft_list:
            print(f"Error: PFT index {requested} is not present in this file.")
            print(f"  Valid indices: {min(natpft_list)}–{max(natpft_list)}")
            print("  Run with --list-pfts to see all available types.")
            sys.exit(1)
        return requested, natpft_list.index(requested)
    except ValueError:
        pass

    query = pft_type_arg.lower()
    matches = [
        (idx, name) for idx, name in NATPFT_NAMES.items()
        if query in name.lower() and idx in natpft_list
    ]
    if not matches:
        print(f"Error: No PFT name contains '{pft_type_arg}'.")
        print("  Run with --list-pfts to see all available types.")
        sys.exit(1)
    if len(matches) > 1:
        print(f"Ambiguous PFT type '{pft_type_arg}'. Matching types:")
        for idx, name in sorted(matches):
            print(f"  {idx:3d}: {name}")
        print("  Please be more specific or use the PFT index directly.")
        sys.exit(1)
    global_idx = matches[0][0]
    return global_idx, natpft_list.index(global_idx)


def parse_pft_fractions(fractions_arg, natpft_indices):
    """Parse 'index=fraction,index=fraction' percentages."""
    natpft_list = [int(x) for x in natpft_indices]
    result = {}
    for item in fractions_arg.split(","):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            print(f"Error: Invalid PFT fraction entry '{item}'. Use e.g. '1=80,7=20'.")
            sys.exit(1)
        key, value = item.split("=", 1)
        try:
            requested = int(key.strip())
        except ValueError:
            print(f"Error: PFT fraction key '{key.strip()}' must be an integer index.")
            sys.exit(1)
        if requested not in natpft_list:
            print(f"Error: PFT index {requested} is not present in this file.")
            print("  Run with --list-pfts to see all available types.")
            sys.exit(1)
        try:
            fraction = float(value.strip())
        except ValueError:
            print(f"Error: Invalid fraction '{value.strip()}' for PFT {requested}.")
            sys.exit(1)
        if fraction < 0:
            print(f"Error: Fraction for PFT {requested} must be non-negative.")
            sys.exit(1)
        if requested in result:
            print(f"Error: PFT index {requested} is listed more than once.")
            sys.exit(1)
        result[requested] = fraction

    if not result:
        print("Error: --pft-fractions is empty.")
        sys.exit(1)
    total = sum(result.values())
    if not np.isclose(total, 100.0, atol=1e-6):
        print(f"Error: PFT fractions must sum to 100 %, got {total:g} %.")
        sys.exit(1)
    return result


def safe_filename(name):
    """Turn a PFT name into a filename-safe suffix."""
    return (
        name.lower()
        .replace(" ", "_")
        .replace("–", "-")
        .replace("—", "-")
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description=(
            "Convert a single-site CLM5 surface data file to a forest/vegetation-only "
            "configuration."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Preserve and normalize the existing natural PFT distribution:
  python mkforestsite.py surfdata.nc

  # Set one PFT (e.g. needleleaf evergreen temperate tree, index 1):
  python mkforestsite.py surfdata.nc --pft-type 1

  # Set multiple PFTs using percentages summing to 100:
  python mkforestsite.py surfdata.nc --pft-fractions "1=80,7=20"

  # List all available natural PFTs:
  python mkforestsite.py surfdata.nc --list-pfts
        """,
    )
    parser.add_argument("surfdata",
                        help="Input CLM5 single-site surface data NetCDF file")
    parser.add_argument("--pft-type", dest="pft_type", default=None,
                        help="Single natural PFT as index (0–14) or "
                             "case-insensitive name substring")
    parser.add_argument("--pft-fractions", dest="pft_fractions", default=None,
                        help="Explicit natural PFT percentages, e.g. '1=80,7=20'")
    parser.add_argument("-o", "--output", default=None,
                        help="Output file path "
                             "(default: <input_stem>_<forest>.nc next to input)")
    parser.add_argument("--list-pfts", action="store_true",
                        help="List all natural PFTs present in the file and exit")

    args = parser.parse_args()

    # ------------------------------------------------------------------
    # Validate input file
    # ------------------------------------------------------------------
    if not os.path.isfile(args.surfdata):
        print(f"Error: File not found: {args.surfdata}")
        sys.exit(1)

    if args.pft_type is not None and args.pft_fractions is not None:
        parser.error("Use either --pft-type or --pft-fractions, not both.")

    with Dataset(args.surfdata, "r") as nc:
        nlat = nc.dimensions["lsmlat"].size
        nlon = nc.dimensions["lsmlon"].size

        # Sanity check: single-site only
        if nlat != 1 or nlon != 1:
            print("Error: This script only accepts single-site surface data files "
                  f"(lsmlat = lsmlon = 1).")
            print(f"  This file has lsmlat = {nlat}, lsmlon = {nlon}.")
            sys.exit(1)

        natpft_indices = nc.variables["natpft"][:]
        current_pct_nat_pft = nc.variables["PCT_NAT_PFT"][:]

        if args.list_pfts:
            list_pfts(current_pct_nat_pft, natpft_indices)
            sys.exit(0)

        if args.pft_type is not None:
            pft_global, pft_pos = resolve_pft_type(args.pft_type, natpft_indices)
            pft_fractions = None
            pft_name = NATPFT_NAMES.get(pft_global, f"PFT {pft_global}")
        elif args.pft_fractions is not None:
            pft_fractions = parse_pft_fractions(args.pft_fractions, natpft_indices)
            pft_global = None
            pft_pos = None
            pft_name = "mixed"
        else:
            pft_fractions = None
            pft_global = None
            pft_pos = None
            pft_name = "natural"

    # ------------------------------------------------------------------
    # Determine output path and copy input
    # ------------------------------------------------------------------
    if args.output:
        out_path = args.output
    else:
        suffix = "_" + safe_filename(pft_name)
        base, ext = os.path.splitext(args.surfdata)
        out_path = base + suffix + ext

    if os.path.abspath(out_path) == os.path.abspath(args.surfdata):
        print("Error: Output path is the same as the input. "
              "Use -o to specify a different output file.")
        sys.exit(1)

    shutil.copy2(args.surfdata, out_path)
    print(f"Copied {args.surfdata}")
    print(f"     → {out_path}")

    # ------------------------------------------------------------------
    # Apply modifications
    # ------------------------------------------------------------------
    with Dataset(out_path, "r+") as nc:
        # 1. Land cover: 100 % natural vegetation, no crop/other landunits
        nc.variables["PCT_NATVEG"][:]  = 100.0
        nc.variables["PCT_CROP"][:]    = 0.0
        nc.variables["PCT_LAKE"][:]    = 0.0
        nc.variables["PCT_WETLAND"][:] = 0.0
        nc.variables["PCT_GLACIER"][:] = 0.0
        nc.variables["PCT_URBAN"][:]   = 0.0

        # 2. Natural PFT distribution
        pct_nat_pft = nc.variables["PCT_NAT_PFT"]
        natpft_list = [int(x) for x in natpft_indices]
        if args.pft_type is not None:
            pct_nat_pft[:] = 0.0
            pft_pos = natpft_list.index(int(pft_global))
            pct_nat_pft[pft_pos, 0, 0] = 100.0
        elif args.pft_fractions is not None:
            pct_nat_pft[:] = 0.0
            for idx, fraction in pft_fractions.items():
                pos = natpft_list.index(int(idx))
                pct_nat_pft[pos, 0, 0] = fraction
        else:
            values = np.asarray(pct_nat_pft[:], dtype=float)
            values = np.where(values > 0.0, values, 0.0)
            total = float(values.sum())
            if total <= 0.0:
                print("Error: PCT_NAT_PFT has no positive values to normalize.")
                sys.exit(1)
            pct_nat_pft[:] = values * (100.0 / total)

        # 3. CLM requires PCT_CFT to sum to 100 % even though the crop
        # landunit has zero weight. Preserve and normalize the distribution.
        pct_cft = nc.variables["PCT_CFT"]
        values = np.asarray(pct_cft[:], dtype=float)
        values = np.where(values > 0.0, values, 0.0)
        total = float(values.sum())
        if total <= 0.0:
            pct_cft[:] = 0.0
            pct_cft[0, 0, 0] = 100.0
        else:
            pct_cft[:] = values * (100.0 / total)

        # 4. Provenance attributes
        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )
        cmd = " ".join(sys.argv)
        new_entry = f"{timestamp}: {cmd}"
        old_history = getattr(nc, "history", "")
        nc.history = (new_entry + "\n" + old_history).strip()

        nc.setncattr("created_by", getpass.getuser())
        nc.setncattr("created_on_date",
                     datetime.datetime.today().strftime("%Y-%m-%d"))
        nc.setncattr("created_with_script", os.path.basename(sys.argv[0]))

        if not _GIT_AVAILABLE:
            warnings.warn("`import git` not available.", UserWarning)
            nc.setncattr("git-repository",
                         "unknown (gitpython not installed)")
            nc.setncattr("git-hash", "unknown (gitpython not installed)")
        else:
            try:
                repo = git.Repo(search_parent_directories=True)
                try:
                    repo_url = repo.remotes.origin.url
                except AttributeError:
                    repo_url = "unknown (no remote 'origin')"
                nc.setncattr("git-repository", repo_url)
                if len(repo.git.ls_files(m=True)) > 0:
                    warnings.warn(
                        "Dirty worktree in git repository! "
                        "Check `git status`",
                        UserWarning,
                    )
                    nc.setncattr("git-hash (dirty worktree)",
                                 repo.head.object.hexsha[:10])
                else:
                    nc.setncattr("git-hash", repo.head.object.hexsha[:10])
            except git.InvalidGitRepositoryError:
                warnings.warn("Not inside a git repository.", UserWarning)
                nc.setncattr("git-repository",
                             "unknown (not a git repository)")
                nc.setncattr("git-hash", "unknown (not a git repository)")

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    print()
    print("Modifications applied:")
    print("  [1] Land cover  : PCT_NATVEG = 100 %  "
          "(PCT_CROP, PCT_LAKE, PCT_WETLAND, PCT_GLACIER, PCT_URBAN = 0)")
    if args.pft_type is not None:
        print(f"  [2] Natural PFT : 100 % {pft_name} "
              f"(natpft index {pft_global}, array position {pft_pos})")
    elif args.pft_fractions is not None:
        print(f"  [2] Natural PFT : explicit fractions {args.pft_fractions}")
    else:
        print("  [2] Natural PFT : existing distribution normalized to 100 %")
    print("  [3] Crop types  : existing PCT_CFT distribution normalized to 100 %")
    print()
    print(f"Output: {out_path}")


if __name__ == "__main__":
    main()
