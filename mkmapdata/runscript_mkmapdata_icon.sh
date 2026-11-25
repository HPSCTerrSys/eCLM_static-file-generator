#!/bin/bash
#SBATCH --account=slts
#SBATCH --nodes=1
#SBATCH --ntasks=128
#SBATCH --ntasks-per-node=128
#SBATCH --output=logs/mkmapdata-%x.%j.out
#SBATCH --error=logs/mkmapdata-%x.%j.err
#SBATCH --time=06:00:00
#SBATCH --partition=dc-cpu
#
# Generate CLM5 mapping weights from one CLM raw grid to an ICON grid (SCRIP)
# One raw grid per job, submit all with submit_mkmapdata_icon.sh
#
# Usage: sbatch -J <tag> runscript_mkmapdata_icon.sh <rawgridfile> <outname>
#   rawgridfile : file name in $rawpath
#   outname     : short name used for map_<outname>_to_${GRIDNAME}_nomask_aave_da_c${CDATE}.nc
#
# Regridding method: first-order conservative (CLM standard). ICON corners need to be
# correct in the SCRIP file (see ../mkmapgrids/ICON_SCRIP.py). If conservative fails,
# bilinear center-to-center is used as fallback (former workaround for ICON grids).

set -u

# load environment
module --force purge
module load Stages/2026
module load Intel/2025.2.0
module load ParaStationMPI/5.13.0-1
module load ESMF/8.9.0

export ESMFBIN_PATH="${EBROOTESMF}/bin"

### adjust your grid here
GRIDNAME=${GRIDNAME:-EUR-3_R13B07}
CDATE=${CDATE:-$(date +%y%m%d)}
GRIDFILE=${GRIDFILE:-$(realpath ../mkmapgrids/${GRIDNAME}_SCRIP.nc)}
###

### Path to the raw files downloaded from the clm website
rawpath="/p/scratch/cslts/poll1/data/rawdata/clm5/mkmapdata"
###

file=$1
outname=$2
OUTFILE=map_${outname}_to_${GRIDNAME}_nomask_aave_da_c${CDATE}.nc

echo "$(date) start ${file} -> ${OUTFILE}"

# separate working dir per job, ESMF writes PET logs into cwd
wrkdir=tmp_${outname}
mkdir -p ${wrkdir}
cd ${wrkdir}

rm -f ../${OUTFILE}
srun ${ESMFBIN_PATH}/ESMF_RegridWeightGen --ignore_unmapped --ignore_degenerate \
     -s ${rawpath}/${file} -d ${GRIDFILE} -m conserve \
     -w ../${OUTFILE} --dst_regional --netcdf4
rc=$?

if [ $rc -ne 0 ] || [ ! -s ../${OUTFILE} ]; then
  echo "$(date) conservative regridding failed (rc=$rc), fallback to bilinear"
  rm -f ../${OUTFILE}
  srun ${ESMFBIN_PATH}/ESMF_RegridWeightGen --ignore_unmapped \
       -s ${rawpath}/${file} -d ${GRIDFILE} -m bilinear --src_loc center --dst_loc center \
       -w ../${OUTFILE} --dst_regional --netcdf4
  rc=$?
  echo "METHOD=bilinear rc=$rc"
else
  echo "METHOD=conserve rc=$rc"
fi

cd ..
[ $rc -eq 0 ] && rm -rf ${wrkdir}
echo "$(date) end ${file}"
exit $rc
