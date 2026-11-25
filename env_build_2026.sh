# Build/run environment for gen_domain and mksurfdata_map on JSC machines (Stages/2026)
module --force purge
module load Stages/2026
module load Intel/2025.2.0
module load ParaStationMPI/5.13.0-1
module load netCDF
module load netCDF-Fortran
module load NCO
export LIB_NETCDF=${EBROOTNETCDFMINFORTRAN}/lib
export INC_NETCDF=${EBROOTNETCDFMINFORTRAN}/include
# ifort is not available anymore in Intel 2025 -> ifx under the name ifort (Makefile.common)
buildbin=$(realpath $(dirname ${BASH_SOURCE[0]:-$0}))/.buildbin
mkdir -p ${buildbin}
ln -sfn $(which ifx) ${buildbin}/ifort
export PATH=${buildbin}:$PATH
