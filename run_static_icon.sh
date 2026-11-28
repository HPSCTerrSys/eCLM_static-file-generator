#!/bin/bash
#SBATCH --account=slts
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=128
#SBATCH --job-name=static_icon
#SBATCH --output=logs/%x.%j.out
#SBATCH --error=logs/%x.%j.err
#SBATCH --time=24:00:00
#SBATCH --partition=dc-cpu-bigmem
#
# eCLM static files (domain, surface, topo) on an ICON grid, defaults for EUR-3 R13B07
# Requires mapping files from mkmapdata/submit_mkmapdata_icon.sh
#
# Grid settings (environment, defaults EUR-3 R13B07):
#   GRIDNAME, CDATE, YEAR, ICONGRID, ICONEXT, OUTDIR
#   NBDY     : number of lateral boundary cells (refin_c_ctrl 1..4), default computed from ICONGRID
#   LSOIL    : T replace PCT_SAND/PCT_CLAY by SoilGrids (default T)
#   SOIL_BLK : block size in 250m SoilGrids pixels for the soil step (default 2, 1 for fine grids)
#   LAKE_ICON: T eCLM lakes (PCT_LAKE=100, LAKEDEPTH) on the ICON lake mask FR_LAKE>=0.5 (default F)
#
# Steps (select with STEPS, default all):
#   domain   : gen_domain from mapping file
#   surf     : mksurfdata.pl / mksurfdata_map
#   soil     : soil texture (PCT_SAND, PCT_CLAY) from SoilGrids250m v2017 on the ICON grid
#   replace  : TSMP2 replacement scripts (domain, surface, topo) with ICON grid + extpar
#   halo     : cut lateral boundary rows (refin_c_ctrl 1..4) and LONGXY -> 0..360
#
# Usage: sbatch run_static_icon.sh            (all steps)
#        STEPS="replace halo" sbatch run_static_icon.sh
#        GRIDNAME=EUR-11_R13B05 CDATE=<yymmdd> ICONGRID=<grid.nc> ICONEXT=<extpar.nc> \
#          sbatch -J static_EUR-11 run_static_icon.sh

set -e

basedir=/p/scratch/cslts/poll1/git/eCLM_static-file-gen_EUR-3
cd ${basedir}

STEPS=${STEPS:-"domain surf soil replace halo"}
GRIDNAME=${GRIDNAME:-EUR-3_R13B07}
CDATE=${CDATE:-261015}      # date tag of the mapping files
YEAR=${YEAR:-2005}          # hires pft data (0.05deg LUH2) only available for 2005
CSMDATA=/p/scratch/cslts/poll1/data/rawdata/clm5/rawdata/clm5/rawdata
MAPDIR=${basedir}/mkmapdata
ICONDIR=${basedir}/icon-grid/
ICONGRID=${ICONGRID:-${ICONDIR}/EUR-3_R13B07_v20260423-00_DOM01.nc}
ICONEXT=${ICONEXT:-${ICONDIR}/EUR-3_R13B07_v20260423-00_DOM01_external_parameter.HWSD2-SOILTYP_9_5.nc}
OUTDIR=${OUTDIR:-${basedir}/static_${GRIDNAME}/}
LAKE_ICON=${LAKE_ICON:-F}

DOMRAW=domain.lnd.${GRIDNAME}_${GRIDNAME}.${CDATE}.nc
DOMNEW=domain.lnd.${GRIDNAME}_${GRIDNAME}.${CDATE}_landlake.nc
SURFRAW=surfdata_${GRIDNAME}_hist_16pfts_Irrig_CMIP6_simyr${YEAR}_c${CDATE}.nc
SURFNEW=surfdata_${GRIDNAME}_hist_16pfts_Irrig_CMIP6_simyr${YEAR}_c${CDATE}_gcvurb.nc
[[ ${LAKE_ICON} == T ]] && SURFNEW=${SURFNEW%.nc}_iconlake.nc
TOPONEW=topodata_${GRIDNAME}-merit_stream_c${CDATE}.nc
SOILFILE=${OUTDIR}/pct_sand-clay_${GRIDNAME}_SoilGrids250m-v2017.nc

mkdir -p ${OUTDIR}/topo logs

load_intel() {
  source ${basedir}/env_build_2026.sh > /dev/null 2>&1
}
load_r() {
  module --force purge
  module load Stages/2026
  module load GCCcore/.14.3.0
  module load R/4.5.2
  module load netCDF/4.9.3-serial
}

load_py() {
  module --force purge
  source /p/project1/cslts/poll1/tools/python_2025.env
}

step_on() { [[ " ${STEPS} " == *" $1 "* ]]; }

########
## gen_domain
########
if step_on domain; then
  echo "$(date) === gen_domain"
  load_intel
  cd ${basedir}/gen_domain_files
  ./gen_domain -m ${MAPDIR}/map_0.5x0.5_AVHRR_to_${GRIDNAME}_nomask_aave_da_c${CDATE}.nc \
               -o ${GRIDNAME} -l ${GRIDNAME} -c "ICON ${GRIDNAME} grid, $(basename ${ICONGRID})"
  # gen_domain names files with the current date -> rename to mapping date
  mv -f $(ls -t domain.lnd.${GRIDNAME}_${GRIDNAME}.*.nc | head -1) ${OUTDIR}/${DOMRAW}
  rm -f domain.ocn.${GRIDNAME}*.nc
  cd ${basedir}
fi

########
## mksurfdata
########
if step_on surf; then
  echo "$(date) === mksurfdata"
  load_intel
  export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-128}
  export OMP_STACKSIZE=512M
  ulimit -s unlimited
  cd ${basedir}/mksurfdata
  ./mksurfdata.pl -r usrspec -usr_gname ${GRIDNAME} -usr_gdate ${CDATE} -usr_mapdir ${MAPDIR} \
                  -l ${CSMDATA} -allownofile -y ${YEAR} -hirespft -no-crop
  # mksurfdata.pl uses the current date in the file name
  f=$(ls -t surfdata_${GRIDNAME}_hist_16pfts_Irrig_CMIP6_simyr${YEAR}_c*.nc | head -1)
  mv -f ${f} ${OUTDIR}/${SURFRAW}
  cp -f ${f%.nc}.log ${OUTDIR}/${SURFRAW%.nc}.log
  cp -f ${f%.nc}.namelist ${OUTDIR}/${SURFRAW%.nc}.namelist
  cd ${basedir}
fi

########
## soil texture from SoilGrids
########
if step_on soil; then
  echo "$(date) === soil texture from SoilGrids"
  load_py > /dev/null 2>&1
  python3 ${basedir}/mksurfdata/mksoiltex_soilgrids_icon.py --grid ${ICONGRID} --ofile ${SOILFILE} \
          --nproc ${SLURM_CPUS_PER_TASK:-32} --blk ${SOIL_BLK:-2}
fi

########
## TSMP2 replacement scripts
########
if step_on replace; then
  echo "$(date) === replacement scripts"
  load_r
  export OUTDIR ICONDIR ICONGRID ICONEXT
  export LSOIL=${LSOIL:-T} SOILFILE LAKE_ICON
  export DOMFILE_RAW=${OUTDIR}/${DOMRAW} DOMFILE_NEW=${OUTDIR}/${DOMNEW}
  export SURFFILE_RAW=${OUTDIR}/${SURFRAW} SURFFILE_NEW=${OUTDIR}/${SURFNEW}
  export TOPOFILE_RAW=${OUTDIR}/topo/topodata_dummy.nc TOPOFILE_NEW=${OUTDIR}/topo/${TOPONEW}

  # fresh copies, the scripts only copy if the new file does not exist
  rm -f ${DOMFILE_NEW} ${SURFFILE_NEW} ${TOPOFILE_NEW}

  # topo dummy on the ICON grid (lat=1, lon=ncell), filled by replace_topo2tsmp.r
  ncell=$(ncdump -h ${ICONGRID} | awk '/^\tcell = /{print $3}')
  cat > ${OUTDIR}/topo/topodata_dummy.cdl <<EOF
netcdf topodata_dummy {
dimensions:
	lat = 1 ;
	lon = ${ncell} ;
	time = 1 ;
variables:
	double LATIXY(lat, lon) ;
		LATIXY:long_name = "latitude" ;
		LATIXY:units = "degrees north" ;
	double LONGXY(lat, lon) ;
		LONGXY:long_name = "longitude" ;
		LONGXY:units = "degrees east" ;
	int NUMLON(lat) ;
		NUMLON:long_name = "number of grid cells at each latitude" ;
		NUMLON:units = "unitless" ;
	double TOPO(time, lat, lon) ;
		TOPO:long_name = "topography height" ;
		TOPO:units = "m" ;
	double area(lat, lon) ;
		area:long_name = "grid cell area" ;
		area:units = "radian2" ;
	int mask(lat, lon) ;
		mask:long_name = "mask of valid data (0 = invalid, 1 = valid)" ;
		mask:units = "unitless" ;
	double time(time) ;
		time:long_name = "time" ;
		time:units = "days since 0001-01-01 00:00:00" ;
		time:calendar = "noleap" ;

// global attributes:
		:Conventions = "NCAR-CSM" ;
		:Source = "ICON external parameter topography_c (MERIT) on ${GRIDNAME}" ;
		:Topo_Input_Filename = "$(basename ${ICONEXT})" ;
data:
	NUMLON = ${ncell} ;
	time = 0 ;
}
EOF
  ncgen -k 64-bit-offset -o ${TOPOFILE_RAW} ${OUTDIR}/topo/topodata_dummy.cdl

  cd ${basedir}/mksurfdata
  Rscript replace_domfile2tsmp.r
  Rscript replace_topo2tsmp.r
  Rscript replace_surdat2tsmp.r
  cd ${basedir}
fi

########
## cut lateral boundary, longitudes 0..360 in surface file
########
if step_on halo; then
  if [[ -z ${NBDY} ]]; then
    # boundary cells (refin_c_ctrl 1..4, grf_bdywidth_c=4) have to be the first cells of the ICON grid
    load_py > /dev/null 2>&1
    NBDY=$(python3 -c "
import sys, netCDF4
r = netCDF4.Dataset(sys.argv[1])['refin_c_ctrl'][:]
b = (r >= 1) & (r <= 4)
n = int(b.sum())
if not b[:n].all(): sys.exit('boundary cells are not the first cells of the grid')
print(n)" ${ICONGRID})
  fi
  echo "$(date) === halo cut (first ${NBDY} cells)"
  load_intel
  ncap2 -O -s 'where(LONGXY<0) LONGXY=LONGXY+360' ${OUTDIR}/${SURFNEW} ${OUTDIR}/${SURFNEW}.tmp
  mv -f ${OUTDIR}/${SURFNEW}.tmp ${OUTDIR}/${SURFNEW}
  ncks -O -d ni,${NBDY}, ${OUTDIR}/${DOMNEW} ${OUTDIR}/${DOMNEW%.nc}_halo.nc
  ncks -O -d gridcell,${NBDY}, ${OUTDIR}/${SURFNEW} ${OUTDIR}/${SURFNEW%.nc}_halo.nc
  ncks -O -d lon,${NBDY}, ${OUTDIR}/topo/${TOPONEW} ${OUTDIR}/topo/${TOPONEW%.nc}_halo.nc
  ncap2 -O -s "NUMLON(:)=\$lon.size" ${OUTDIR}/topo/${TOPONEW%.nc}_halo.nc ${OUTDIR}/topo/${TOPONEW%.nc}_halo.nc
  chmod 755 ${OUTDIR}/*.nc ${OUTDIR}/topo/*.nc
fi

echo "$(date) === done"
ls -la ${OUTDIR} ${OUTDIR}/topo
