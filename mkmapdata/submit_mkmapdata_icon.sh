#!/bin/bash
# Submit one mapping job per CLM raw grid (see runscript_mkmapdata_icon.sh)
# Usage: bash submit_mkmapdata_icon.sh [CDATE]
#        GRIDNAME=EUR-11_R13B05 GRIDFILE=<SCRIP file> bash submit_mkmapdata_icon.sh [CDATE]

export GRIDNAME=${GRIDNAME:-EUR-3_R13B07}
export CDATE=${1:-$(date +%y%m%d)}
export GRIDFILE=$(realpath ${GRIDFILE:-../mkmapgrids/${GRIDNAME}_SCRIP.nc})

mkdir -p logs

# raw grid file : output name (as expected by mksurfdata.pl)
while read file outname; do
  sbatch --export=ALL -J ${outname} runscript_mkmapdata_icon.sh ${file} ${outname}
done <<LIST
SCRIPgrid_0.5x0.5_AVHRR_c110228.nc 0.5x0.5_AVHRR
SCRIPgrid_0.25x0.25_MODIS_c170321.nc 0.25x0.25_MODIS
SCRIPgrid_3minx3min_LandScan2004_c120517.nc 3x3min_LandScan2004
SCRIPgrid_3minx3min_MODISv2_c190503.nc 3x3min_MODISv2
SCRIPgrid_3minx3min_MODISwcspsea_c151020.nc 3x3min_MODIS-wCsp
SCRIPgrid_3x3_USGS_c120912.nc 3x3min_USGS
SCRIPgrid_5x5min_nomask_c110530.nc 5x5min_nomask
SCRIPgrid_5x5min_IGBP-GSDP_c110228.nc 5x5min_IGBP-GSDP
SCRIPgrid_5x5min_ISRIC-WISE_c111114.nc 5x5min_ISRIC-WISE
SCRIPgrid_5x5min_ORNL-Soil_c170630.nc 5x5min_ORNL-Soil
SCRIPgrid_10x10min_nomask_c110228.nc 10x10min_nomask
SCRIPgrid_10x10min_IGBPmergeICESatGIS_c110818.nc 10x10min_IGBPmergeICESatGIS
SCRIPgrid_3minx3min_GLOBE-Gardner_c120922.nc 3x3min_GLOBE-Gardner
SCRIPgrid_3minx3min_GLOBE-Gardner-mergeGIS_c120922.nc 3x3min_GLOBE-Gardner-mergeGIS
SCRIPgrid_0.9x1.25_GRDC_c130307.nc 0.9x1.25_GRDC
SCRIPgrid_360x720_cruncep_c120830.nc 360x720_cruncep
UGRID_1km-merge-10min_HYDRO1K-merge-nomask_c130402.nc 1km-merge-10min_HYDRO1K-merge-nomask
LIST
