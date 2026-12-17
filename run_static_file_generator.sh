#!/usr/bin/env bash
set -euo pipefail

BASEDIR="$(cd "$(dirname "$0")" && pwd)"

usage() {
    cat <<EOF
Usage: $0 --grid NAME --account ACCOUNT --partition PARTITION [OPTIONS]

Create all eCLM static files for a given grid in one go.

Required arguments:
  --grid        Grid name (used in output filenames)
  --account     SLURM account/project
  --partition   SLURM partition (e.g. dc-cpu on JURECA-DC)

Grid type (default: rect):
  --grid-type   Grid type: rect, curv, or icos

For --grid-type rect (rectilinear, default):
  --slat        South latitude  [-90, 90]
  --nlat        North latitude  [-90, 90]
  --elon        East longitude  [0, 360)
  --wlon        West longitude  [0, 360)
  --nx          Number of grid points along longitude
  --ny          Number of grid points along latitude
  --imask       Mask type (default: 1; 1=nomask, 0=noocean)

For --grid-type curv (curvilinear):
  --gridfile    Path to input netCDF file with 2D lat/lon
  --latvar      Name of latitude variable (default: lat)
  --lonvar      Name of longitude variable (default: lon)
  Requires a Conda environment named NCL_environment with NCL installed.

For --grid-type icos (icosahedral/triangular):
  --gridfile    Path to input ICON grid file (netCDF)

Surface generation options (mksurfdata.pl-compatible names):
  --mksurf-r RES          Resolution passed as -r (default: usrspec)
  --mksurf-y YEAR         Simulation year(s) passed as -y (default: 2005)
  --mksurf-ssp_rcp NAME   Scenario passed as -ssp_rcp
  --mksurf-hirespft       Pass -hirespft (default)
  --mksurf-no-hirespft    Omit -hirespft
  --mksurf-no-crop        Pass -no-crop
  --mksurf-inlandwet      Pass -inlandwet
  --mksurf-merge_gis      Pass -merge_gis
  --mksurf-vic            Pass -vic
  --mksurf-glc            Pass -glc
  --mksurf-glc_nec N      Pass -glc_nec N
  --mksurf-fast_maps      Pass -fast_maps
  --mksurf-debug          Pass -debug
  --mksurf-pft_idx LIST   Pass -pft_idx LIST
  --mksurf-pft_frc LIST   Pass -pft_frc LIST
  --mksurf-soil_cly N     Pass -soil_cly N
  --mksurf-soil_col N     Pass -soil_col N
  --mksurf-soil_fmx N     Pass -soil_fmx N
  --mksurf-soil_snd N     Pass -soil_snd N
  --mksurf-dynpft FILE    Pass -dynpft FILE

Environment variables:
  CSMDATA    Path to CLM raw data (required)
EOF
    exit 1
}

# --- Parse arguments ---
GRIDNAME="" GRID_TYPE="rect"
S_LAT="" N_LAT="" E_LON="" W_LON="" NX="" NY="" IMASK=1
GRIDFILE="" LATVAR="lat" LONVAR="lon"
ACCOUNT="" PARTITION=""
MKSURF_R="usrspec"
MKSURF_Y="2005"
MKSURF_SSP_RCP=""
MKSURF_HIRESPFT=1
MKSURF_NO_CROP=0
MKSURF_INLANDWET=0
MKSURF_MERGE_GIS=0
MKSURF_VIC=0
MKSURF_GLC=0
MKSURF_GLC_NEC=""
MKSURF_FAST_MAPS=0
MKSURF_DEBUG=0
MKSURF_PFT_IDX=""
MKSURF_PFT_FRC=""
MKSURF_SOIL_CLY=""
MKSURF_SOIL_COL=""
MKSURF_SOIL_FMX=""
MKSURF_SOIL_SND=""
MKSURF_DYNPFT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --grid)       GRIDNAME="$2";   shift 2 ;;
        --grid-type)  GRID_TYPE="$2";  shift 2 ;;
        --slat)       S_LAT="$2";      shift 2 ;;
        --nlat)       N_LAT="$2";      shift 2 ;;
        --elon)       E_LON="$2";      shift 2 ;;
        --wlon)       W_LON="$2";      shift 2 ;;
        --nx)         NX="$2";         shift 2 ;;
        --ny)         NY="$2";         shift 2 ;;
        --imask)      IMASK="$2";      shift 2 ;;
        --gridfile)   GRIDFILE="$2";   shift 2 ;;
        --latvar)     LATVAR="$2";     shift 2 ;;
        --lonvar)     LONVAR="$2";     shift 2 ;;
        --account)    ACCOUNT="$2";    shift 2 ;;
        --partition)  PARTITION="$2";  shift 2 ;;
        --mksurf-r)            MKSURF_R="$2";            shift 2 ;;
        --mksurf-y)            MKSURF_Y="$2";            shift 2 ;;
        --mksurf-ssp_rcp)      MKSURF_SSP_RCP="$2";      shift 2 ;;
        --mksurf-hirespft)     MKSURF_HIRESPFT=1;        shift ;;
        --mksurf-no-hirespft)  MKSURF_HIRESPFT=0;        shift ;;
        --mksurf-no-crop)      MKSURF_NO_CROP=1;         shift ;;
        --mksurf-inlandwet)    MKSURF_INLANDWET=1;       shift ;;
        --mksurf-merge_gis)    MKSURF_MERGE_GIS=1;       shift ;;
        --mksurf-vic)          MKSURF_VIC=1;             shift ;;
        --mksurf-glc)          MKSURF_GLC=1;             shift ;;
        --mksurf-glc_nec)      MKSURF_GLC_NEC="$2";      shift 2 ;;
        --mksurf-fast_maps)    MKSURF_FAST_MAPS=1;       shift ;;
        --mksurf-debug)        MKSURF_DEBUG=1;           shift ;;
        --mksurf-pft_idx)      MKSURF_PFT_IDX="$2";      shift 2 ;;
        --mksurf-pft_frc)      MKSURF_PFT_FRC="$2";      shift 2 ;;
        --mksurf-soil_cly)     MKSURF_SOIL_CLY="$2";     shift 2 ;;
        --mksurf-soil_col)     MKSURF_SOIL_COL="$2";     shift 2 ;;
        --mksurf-soil_fmx)     MKSURF_SOIL_FMX="$2";     shift 2 ;;
        --mksurf-soil_snd)     MKSURF_SOIL_SND="$2";     shift 2 ;;
        --mksurf-dynpft)       MKSURF_DYNPFT="$2";       shift 2 ;;
        -h|--help) usage ;;
        *) echo "Unknown argument: $1"; usage ;;
    esac
done

# --- Validate common required arguments ---
for var in GRIDNAME ACCOUNT PARTITION; do
    if [[ -z "${!var}" ]]; then
        echo "Error: --$(echo "$var" | tr '[:upper:]' '[:lower:]' | tr '_' '-') is required"
        usage
    fi
done

CSMDATA="${CSMDATA:-/p/data1/detectdata/CentralDB/projects/z04/working_directory}"

# --- Validate grid-type-specific arguments ---
case "$GRID_TYPE" in
    rect)
        for var in S_LAT N_LAT E_LON W_LON NX NY; do
            if [[ -z "${!var}" ]]; then
                echo "Error: --$(echo "$var" | tr '[:upper:]' '[:lower:]' | tr '_' '-') is required for --grid-type rect"
                usage
            fi
        done
        ;;
    curv|icos)
        if [[ -z "$GRIDFILE" ]]; then
            echo "Error: --gridfile is required for --grid-type $GRID_TYPE"
            usage
        fi
        if [[ ! -f "$GRIDFILE" ]]; then
            echo "Error: gridfile not found: $GRIDFILE"
            exit 1
        fi
        ;;
    *)
        echo "Error: unknown --grid-type '$GRID_TYPE' (must be rect, curv, or icos)"
        usage
        ;;
esac

source "$BASEDIR/jsc.2024_Intel.sh"

CDATE="$(date +%y%m%d)"

echo "=== eCLM static file generation ==="
echo "Grid: $GRIDNAME  (type: $GRID_TYPE)"

# ============================================================
# Step 1: Create grid file
# ============================================================
echo ""
echo "=== Step 1: Creating SCRIP grid file ==="

if [[ "$IMASK" -eq 0 ]]; then
    GRIDFILE_SUFFIX="noocean"
elif [[ "$IMASK" -eq 1 ]]; then
    GRIDFILE_SUFFIX="nomask"
else
    GRIDFILE_SUFFIX="mask"
fi
SCRIP_OUTFILE="SCRIPgrid_${GRIDNAME}_${GRIDFILE_SUFFIX}_c${CDATE}.nc"
SCRIP_OUTPATH="$BASEDIR/mkmapgrids/$SCRIP_OUTFILE"

case "$GRID_TYPE" in
    rect)
        echo "Grid: ${NX}x${NY}, lat ${S_LAT}..${N_LAT}, lon ${W_LON}..${E_LON}"
        (
            cd "$BASEDIR/mkmapgrids"
            PTNAME="$GRIDNAME" S_LAT="$S_LAT" N_LAT="$N_LAT" E_LON="$E_LON" W_LON="$W_LON" \
            NX="$NX" NY="$NY" IMASK="$IMASK" PRINT="TRUE" \
            python3 mkscripgrid.py
        )
        ;;
    curv)
        echo "Curvilinear grid from: $GRIDFILE"
        (
            cd "$BASEDIR/mkmapgrids"
            GRIDFILE_ABS="$(realpath "$GRIDFILE")"
            conda run -n NCL_environment ncl \
                "ifile=\"${GRIDFILE_ABS}\"" \
                "ofile=\"${SCRIP_OUTPATH}\"" \
                "latvar=\"${LATVAR}\"" \
                "lonvar=\"${LONVAR}\"" \
                mkscrip_curv.ncl
        )
        ;;
    icos)
        echo "Icosahedral grid from: $GRIDFILE"
        (
            cd "$BASEDIR/mkmapgrids"
            python3 mkscrip_icos.py \
                --ifile "$GRIDFILE" \
                --ofile "$SCRIP_OUTPATH" \
                --overwrite
        )
        ;;
esac

if [[ ! -f "$SCRIP_OUTPATH" ]]; then
    echo "Error: Expected grid file not found: $SCRIP_OUTPATH"
    exit 1
fi
echo "Step 1 complete: $SCRIP_OUTPATH"

# ============================================================
# Step 2: Create mapping files
# ============================================================
echo ""
echo "=== Step 2: Creating mapping files (SLURM job) ==="

TMPSCRIPT="$(mktemp "$BASEDIR/mkmapdata/runscript_mkmapdata_tmp_XXXXXX.sh")"
sed -e "s|^export GRIDNAME=.*|export GRIDNAME=\"${GRIDNAME}\"|" \
    -e "s|^export GRIDFILE=.*|export GRIDFILE=\"${SCRIP_OUTPATH}\"|" \
    -e "s|^#SBATCH --account=.*|#SBATCH --account=${ACCOUNT}|" \
    -e "s|^#SBATCH --partition=.*|#SBATCH --partition=${PARTITION}|" \
    "$BASEDIR/mkmapdata/runscript_mkmapdata.sh" > "$TMPSCRIPT"

(cd "$BASEDIR/mkmapdata" && sbatch --wait "$TMPSCRIPT") || {
    rm -f "$TMPSCRIPT"
    echo "Error: SLURM job for mapping files failed"
    exit 1
}
rm -f "$TMPSCRIPT"

MAPCOUNT=$(find "$BASEDIR/mkmapdata" -maxdepth 1 -name "map_*_to_${GRIDNAME}_*_c${CDATE}.nc" | wc -l)
if [[ "$MAPCOUNT" -eq 0 ]]; then
    echo "Error: No mapping files produced in mkmapdata/"
    exit 1
fi
echo "Step 2 complete: $MAPCOUNT mapping files created"

# ============================================================
# Step 3: Create domain file
# ============================================================
echo ""
echo "=== Step 3: Creating domain files ==="

GEN_DOMAIN="$BASEDIR/gen_domain_files/gen_domain"
if [[ ! -x "$GEN_DOMAIN" ]]; then
    echo "Compiling gen_domain..."
    gfortran -o "$GEN_DOMAIN" "$BASEDIR/gen_domain_files/src/gen_domain.F90" \
        -I"${INC_NETCDF}" -lnetcdff -lnetcdf
fi

MAPFILE="$(find "$BASEDIR/mkmapdata" -maxdepth 1 -name "map_0.5x0.5_AVHRR_to_${GRIDNAME}_*_c${CDATE}.nc" | head -1)"
if [[ -z "$MAPFILE" ]]; then
    MAPFILE="$(find "$BASEDIR/mkmapdata" -maxdepth 1 -name "map_*_to_${GRIDNAME}_*_c${CDATE}.nc" | head -1)"
fi
MAPFILE="$(realpath "$MAPFILE")"

(
    cd "$BASEDIR/gen_domain_files"
    ./gen_domain -m "$MAPFILE" -o "$GRIDNAME" -l "$GRIDNAME" -u "$USER"
)

DOMAIN_LND="$(find "$BASEDIR/gen_domain_files" -maxdepth 1 -name "domain.lnd.${GRIDNAME}_${GRIDNAME}.*.nc" -newer "$MAPFILE" | head -1)"
DOMAIN_OCN="$(find "$BASEDIR/gen_domain_files" -maxdepth 1 -name "domain.ocn.${GRIDNAME}_${GRIDNAME}.*.nc" -newer "$MAPFILE" | head -1)"

if [[ -z "$DOMAIN_LND" || -z "$DOMAIN_OCN" ]]; then
    echo "Error: Domain files not created"
    exit 1
fi

# Swap lnd and ocn (gen_domain uses ocean convention: 0=land, 1=ocean)
mv "$DOMAIN_LND" "$DOMAIN_LND.tmp"
mv "$DOMAIN_OCN" "$DOMAIN_LND"
mv "$DOMAIN_LND.tmp" "$DOMAIN_OCN"

echo "Step 3 complete: domain files created and swapped"

# ============================================================
# Step 4: Create surface file
# ============================================================
echo ""
echo "=== Step 4: Creating surface file ==="

MKSURFDATA_MAP="$BASEDIR/mksurfdata/mksurfdata_map"
if [[ ! -x "$MKSURFDATA_MAP" ]]; then
    echo "Compiling mksurfdata_map..."
    (cd "$BASEDIR/mksurfdata/src" && gmake)
fi

MKSURF_ARGS=()
if [[ "$MKSURF_R" == "usrspec" ]]; then
    MKSURF_ARGS+=(-r usrspec -usr_gname "$GRIDNAME" -usr_gdate "$CDATE")
else
    MKSURF_ARGS+=(-r "$MKSURF_R")
fi
MKSURF_ARGS+=(-l "$CSMDATA" -allownofile -y "$MKSURF_Y")
if [[ -n "$MKSURF_SSP_RCP" ]]; then MKSURF_ARGS+=(-ssp_rcp "$MKSURF_SSP_RCP"); fi
if [[ "$MKSURF_HIRESPFT" -eq 1 ]]; then MKSURF_ARGS+=(-hirespft); fi
if [[ "$MKSURF_NO_CROP" -eq 1 ]]; then MKSURF_ARGS+=(-no-crop); fi
if [[ "$MKSURF_INLANDWET" -eq 1 ]]; then MKSURF_ARGS+=(-inlandwet); fi
if [[ "$MKSURF_MERGE_GIS" -eq 1 ]]; then MKSURF_ARGS+=(-merge_gis); fi
if [[ "$MKSURF_VIC" -eq 1 ]]; then MKSURF_ARGS+=(-vic); fi
if [[ "$MKSURF_GLC" -eq 1 ]]; then MKSURF_ARGS+=(-glc); fi
if [[ -n "$MKSURF_GLC_NEC" ]]; then MKSURF_ARGS+=(-glc_nec "$MKSURF_GLC_NEC"); fi
if [[ "$MKSURF_FAST_MAPS" -eq 1 ]]; then MKSURF_ARGS+=(-fast_maps); fi
if [[ "$MKSURF_DEBUG" -eq 1 ]]; then MKSURF_ARGS+=(-debug); fi
if [[ -n "$MKSURF_PFT_IDX" ]]; then MKSURF_ARGS+=(-pft_idx "$MKSURF_PFT_IDX"); fi
if [[ -n "$MKSURF_PFT_FRC" ]]; then MKSURF_ARGS+=(-pft_frc "$MKSURF_PFT_FRC"); fi
if [[ -n "$MKSURF_SOIL_CLY" ]]; then MKSURF_ARGS+=(-soil_cly "$MKSURF_SOIL_CLY"); fi
if [[ -n "$MKSURF_SOIL_COL" ]]; then MKSURF_ARGS+=(-soil_col "$MKSURF_SOIL_COL"); fi
if [[ -n "$MKSURF_SOIL_FMX" ]]; then MKSURF_ARGS+=(-soil_fmx "$MKSURF_SOIL_FMX"); fi
if [[ -n "$MKSURF_SOIL_SND" ]]; then MKSURF_ARGS+=(-soil_snd "$MKSURF_SOIL_SND"); fi
if [[ -n "$MKSURF_DYNPFT" ]]; then MKSURF_ARGS+=(-dynpft "$MKSURF_DYNPFT"); fi

(
    cd "$BASEDIR/mksurfdata"
    ./mksurfdata.pl "${MKSURF_ARGS[@]}"
)

if [[ "$MKSURF_DEBUG" -eq 1 ]]; then
    echo "Step 4 debug mode complete; no surface file generated"
    exit 0
fi

if [[ "$MKSURF_R" == "usrspec" ]]; then
    SURF_PATTERN="surfdata_${GRIDNAME}_*_c${CDATE}.nc"
else
    SURF_PATTERN="surfdata_${MKSURF_R}_*_c${CDATE}.nc"
fi
SURFFILE="$(find "$BASEDIR/mksurfdata" -maxdepth 1 -name "$SURF_PATTERN" -printf '%T@ %p\n' | sort -nr | head -1 | cut -d' ' -f2-)"
if [[ -z "$SURFFILE" || ! -f "$SURFFILE" ]]; then
    echo "Error: Surface data file not created (pattern: $SURF_PATTERN)"
    exit 1
fi
echo "Step 4 complete: $SURFFILE"

# # ============================================================
# # Step 5: Fix negative longitudes
# # ============================================================
# echo ""
# echo "=== Step 5: Fixing longitudes ==="

# # Surface file
# ncap2 -O -s 'where(LONGXY<0) LONGXY=LONGXY+360' "$SURFFILE" "$SURFFILE.tmp"
# mv "$SURFFILE.tmp" "$SURFFILE"

# # Domain file
# ncap2 -O -s 'where(xc<0) xc=xc+360' "$DOMAIN_LND" "$DOMAIN_LND.tmp"
# ncap2 -O -s 'where(xv<0) xv=xv+360' "$DOMAIN_LND.tmp" "$DOMAIN_LND"
# rm -f "$DOMAIN_LND.tmp"

# echo "Step 5 complete"

# ============================================================
echo ""
echo "=== All done ==="
echo "Grid file:    $SCRIP_OUTPATH"
echo "Domain file:  $DOMAIN_LND"
echo "Surface file: $SURFFILE"
