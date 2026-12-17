# Creating a Forest/Vegetation-Only Site Surface File

For single-site simulations of a forest or other naturally vegetated site,
the standard CLM surface data file can contain a mixture of natural
vegetation, crops, and other land units. `mkcropsite` handles the uniform
cropland case; `mkforestsite/mkforestsite.py` provides the analogous
workflow for natural-vegetation sites.

## What the script changes

| Variable | After modification |
|---|---|
| `PCT_NATVEG` | **100 %** |
| `PCT_CROP` | **0 %** |
| `PCT_LAKE`, `PCT_WETLAND`, `PCT_GLACIER` | **0 %** |
| `PCT_URBAN` (all density classes) | **0 %** |
| `PCT_NAT_PFT` | Normalized existing distribution, one selected PFT at 100 %, or explicit multi-PFT percentages |
| `PCT_CFT` | Existing distribution normalized to **100 %** (crop landunit is inactive; CLM still requires the sum to be one) |

All other variables (soil texture, topography, monthly LAI/SAI, emission
factors, etc.) are preserved unchanged.

## Workflow

### 1. Create a standard single-site surface file

Follow the earlier chapters to generate the surface file for the site. The
script requires a single-site file (`lsmlat = lsmlon = 1`).

### 2. Choose the natural PFT configuration

- Omit PFT options to preserve and normalize the existing natural PFT
  distribution.
- Use `--pft-type` to set one PFT to 100 %.
- Use `--pft-fractions` for an explicit multi-PFT composition.

List the natural PFTs in the file:

```bash
python mkforestsite/mkforestsite.py <surfdata.nc> --list-pfts
```

### 3. Run the script

```bash
# Normalize existing natural PFT distribution:
python mkforestsite/mkforestsite.py <surfdata.nc>

# Single-PFT forest site, e.g. DE-RuW reference (PFT 1):
python mkforestsite/mkforestsite.py <surfdata.nc> --pft-type 1

# Mixed forest with explicit percentages:
python mkforestsite/mkforestsite.py <surfdata.nc> --pft-fractions "1=80,7=20"
```

The script writes a new output file and leaves the input untouched.

### 4. Verify the result

Use `vizsurfdata/visualize_surfdata.py` to inspect the resulting surface file.
