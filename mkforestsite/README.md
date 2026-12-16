# mkforestsite – Forest/vegetation-only surface data generator

`mkforestsite.py` converts a CLM single-site surface data NetCDF file into a
natural-vegetation-only configuration:

1. **Land cover** – sets `PCT_NATVEG = 100 %`; clears crop, lake, wetland,
   glacier, and urban landunits.
2. **Natural PFT** – by default preserves and normalizes the existing natural
   PFT distribution to 100 %. A single PFT can be selected with `--pft-type`,
   or explicit multi-PFT percentages can be supplied with `--pft-fractions`.
3. **Crop types** – preserves and normalizes the existing `PCT_CFT`
   distribution to 100 %, because CLM requires CFT fractions to sum to one
   even when the crop landunit has zero weight.

Only single-site files (`lsmlat = lsmlon = 1`) are accepted.

## Usage

```bash
python mkforestsite.py <surfdata.nc> [--pft-type <PFT>] [-o output.nc]
python mkforestsite.py <surfdata.nc> --pft-fractions "1=80,7=20"
python mkforestsite.py <surfdata.nc> --list-pfts
```

### Arguments

| Argument | Description |
|---|---|
| `surfdata.nc` | Input CLM5 single-site surface data file |
| `--pft-type <PFT>` | Single natural PFT as index (0–14) or case-insensitive name substring |
| `--pft-fractions STR` | Comma-separated natural PFT percentages, e.g. `"1=80,7=20"`; must sum to 100 |
| `-o output.nc` | Output path (default: `<input_stem>_<pft_name>.nc` for `--pft-type`, otherwise `<input_stem>_natural.nc`) |
| `--list-pfts` | Print all natural PFT types present in the file and their current fractions |

`--pft-type` and `--pft-fractions` cannot be combined.

### Examples

```bash
# Keep and normalize the existing natural PFT composition:
python mkforestsite.py surfdata.nc

# DE-RuW reference: 100 % needleleaf evergreen temperate tree (PFT 1):
python mkforestsite.py surfdata.nc --pft-type 1

# Same, selected by name:
python mkforestsite.py surfdata.nc --pft-type "needleleaf evergreen tree – temperate"

# Mixed forest with explicit percentages:
python mkforestsite.py surfdata.nc --pft-fractions "1=80,7=20"

# List available natural PFTs:
python mkforestsite.py surfdata.nc --list-pfts
```

## Natural PFT index reference

| Index | Name |
|---|---|
| 0 | Bare ground |
| 1 | Needleleaf evergreen tree – temperate |
| 2 | Needleleaf evergreen tree – boreal |
| 3 | Needleleaf deciduous tree – boreal |
| 4 | Broadleaf evergreen tree – tropical |
| 5 | Broadleaf evergreen tree – temperate |
| 6 | Broadleaf deciduous tree – tropical |
| 7 | Broadleaf deciduous tree – temperate |
| 8 | Broadleaf deciduous tree – boreal |
| 9 | Broadleaf evergreen shrub – temperate |
| 10 | Broadleaf deciduous shrub – temperate |
| 11 | Broadleaf deciduous shrub – boreal |
| 12 | C3 arctic grass |
| 13 | C3 grass (non-arctic) |
| 14 | C4 grass |

## Requirements

- `numpy`
- `netCDF4`

## Notes

- The script writes a **new output file** (a copy of the input) and does not
  modify the original.
- All other variables (soil texture, topography, emission factors, monthly
  LAI/SAI, etc.) are left unchanged.
- Provenance attributes (`history`, `created_by`, `created_on_date`,
  `created_with_script`, `git-repository`, `git-hash`) are added in the same
  manner as `mkcropsite.py`.
