# mkcropsite – Crop-site surface data generator

`mkcropsite.py` converts a CLM single-site surface data NetCDF file
into a uniform agricultural field configuration by applying these
modifications:

1. **Land cover** – sets `PCT_CROP = 100 %`; clears natural vegetation, lake,
   wetland, glacier, and urban landunits.
2. **Natural PFT** – sets the natural vegetation landunit to 100 % C3
   non-arctic grass (`natpft` index 13).  This landunit carries zero weight
   after step 1, but is kept internally consistent.
3. **Crop type** – sets a single user-chosen Crop Functional Type (CFT) to
   100 % of the crop landunit; all other CFTs are zeroed out.
4. **Fertilizer** – optionally sets `CONST_FERTNITRO_CFT` for the selected
   CFT with `--const-fertnitro-cft`.  If omitted, the value from the input file is
   kept; a warning is printed if that value is zero or invalid.
5. **Soil texture** – optionally overrides `PCT_SAND` and `PCT_CLAY` uniformly
   with `--soil-sand`/`--soil-silt`/`--soil-clay` or `--soil-texture`.  If
   omitted, the input texture is kept.  `PCT_SILT` is written only if the
   variable exists in the file; otherwise silt is implicit
   (`100 − sand − clay`).

A sanity check rejects regional (multi-cell) files – only single-site files
(`lsmlat = lsmlon = 1`) are accepted.

## Usage

```bash
python mkcropsite.py <surfdata.nc> --crop-type <CFT> [-o output.nc] \
    [--const-fertnitro-cft G_N_M2_YR] \
    [--soil-sand PCT --soil-silt PCT --soil-clay PCT | --soil-texture SAND,SILT,CLAY]
```

### Arguments

| Argument            | Description                                                                                            |
|---------------------|--------------------------------------------------------------------------------------------------------|
| `surfdata.nc`       | Input CLM5 single-site surface data file                                                               |
| `--crop-type <CFT>` | Crop type as CFT global index (15–78) **or** a case-insensitive name substring (e.g. `"winter wheat"`) |
| `-o output.nc`      | Output file path (default: `<input_stem>_<crop_name>.nc` next to the input)                            |
| `--const-fertnitro-cft`      | Fertilizer rate for the selected CFT in gN/m²/yr                                                      |
| `--soil-sand PCT`   | Uniform sand percentage (0–100)                                                                        |
| `--soil-silt PCT`   | Uniform silt percentage (0–100); stored only if `PCT_SILT` exists                                      |
| `--soil-clay PCT`   | Uniform clay percentage (0–100)                                                                        |
| `--soil-texture SAND,SILT,CLAY` | Combined texture override; the three values must sum to 100                              |
| `--list-crops`      | Print all CFT types present in the file and exit                                                       |

At least two of the three individual texture options must be given; the missing
one is derived.  If all three (or `--soil-texture`) are given, the sum must be
100 % (tolerance 0.5).  The combined and individual forms are mutually
exclusive.

### Examples

```bash
# Winter wheat rainfed (CFT index 21) – specify by index:
python mkcropsite.py surfdata.nc --crop-type 21

# Same, but specify by name:
python mkcropsite.py surfdata.nc --crop-type "winter wheat rainfed"

# Spring wheat, custom output name:
python mkcropsite.py surfdata.nc --crop-type 19 -o surfdata_springwheat.nc

# Set an explicit fertilizer rate for the selected crop:
python mkcropsite.py surfdata.nc --crop-type 21 --const-fertnitro-cft 30

# Override the soil texture (uniform over all layers); combined form:
python mkcropsite.py surfdata.nc --crop-type 21 --soil-texture 45,35,20

# Individual values: 60 % sand + 25 % clay -> silt derived as 15 %:
python mkcropsite.py surfdata.nc --crop-type 21 --soil-sand 60 --soil-clay 25

# List all CFT types available in the file:
python mkcropsite.py surfdata.nc --list-crops
```

## CFT index reference (BGC mode, 64 CFTs)

| Index | Name                      | Index | Name                        |
|-------|---------------------------|-------|-----------------------------|
| 15    | C3 unmanaged rainfed      | 16    | C3 unmanaged irrigated      |
| 17    | Temperate corn rainfed    | 18    | Temperate corn irrigated    |
| 19    | Spring wheat rainfed      | 20    | Spring wheat irrigated      |
| 21    | Winter wheat rainfed      | 22    | Winter wheat irrigated      |
| 23    | Temperate soybean rainfed | 24    | Temperate soybean irrigated |
| 25    | Barley rainfed            | 26    | Barley irrigated            |
| 27    | Winter barley rainfed     | 28    | Winter barley irrigated     |
| 29    | Rye rainfed               | 30    | Rye irrigated               |
| 31    | Winter rye rainfed        | 32    | Winter rye irrigated        |
| 33    | Cassava rainfed           | 34    | Cassava irrigated           |
| 35    | Citrus rainfed            | 36    | Citrus irrigated            |
| 37    | Cocoa rainfed             | 38    | Cocoa irrigated             |
| 39    | Coffee rainfed            | 40    | Coffee irrigated            |
| 41    | Cotton rainfed            | 42    | Cotton irrigated            |
| 43    | Datepalm rainfed          | 44    | Datepalm irrigated          |
| 45    | Foddergrass rainfed       | 46    | Foddergrass irrigated       |
| 47    | Grapes rainfed            | 48    | Grapes irrigated            |
| 49    | Groundnuts rainfed        | 50    | Groundnuts irrigated        |
| 51    | Millet rainfed            | 52    | Millet irrigated            |
| 53    | Oilpalm rainfed           | 54    | Oilpalm irrigated           |
| 55    | Potatoes rainfed          | 56    | Potatoes irrigated          |
| 57    | Pulses rainfed            | 58    | Pulses irrigated            |
| 59    | Rapeseed rainfed          | 60    | Rapeseed irrigated          |
| 61    | Rice rainfed              | 62    | Rice irrigated              |
| 63    | Sorghum rainfed           | 64    | Sorghum irrigated           |
| 65    | Sugarbeet rainfed         | 66    | Sugarbeet irrigated         |
| 67    | Sugarcane rainfed         | 68    | Sugarcane irrigated         |
| 69    | Sunflower rainfed         | 70    | Sunflower irrigated         |
| 71    | Miscanthus rainfed        | 72    | Miscanthus irrigated        |
| 73    | Switchgrass rainfed       | 74    | Switchgrass irrigated       |
| 75    | Tropical corn rainfed     | 76    | Tropical corn irrigated     |
| 77    | Tropical soybean rainfed  | 78    | Tropical soybean irrigated  |

## Requirements

- `numpy`
- `netCDF4`

## Notes

- The script writes a **new output file** (a copy of the input) and does not
  modify the original.
- `CONST_FERTNITRO_CFT` is kept from the input unless `--const-fertnitro-cft` is given.
  The script warns if the inherited value for the selected CFT is zero or
  invalid.
- The soil texture override replaces the (possibly depth-varying) input texture
  with one uniform triple for all soil layers and grid cells.  Current CLM5
  surface data files store only `PCT_SAND` and `PCT_CLAY`; silt is implicit.
- All other variables (topography, emission factors, etc.) are
  left unchanged.  Adjust them separately if needed.
- The override is applied only when `mkcropsite.py` runs, i.e. when a new
  crop-site file is generated.  Existing output files are not updated in place.
