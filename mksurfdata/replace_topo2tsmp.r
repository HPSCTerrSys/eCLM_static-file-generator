## Program to modify CLM5/eCLM topography file
##
##

## Load libs
require(ncdf4)

########
## Settings
########

# Settings can be overwritten by environment variables (see run_static_EUR-3.sh)
outdir <- Sys.getenv("OUTDIR", "/p/scratch/cslts/poll1/git/eCLM_static-file-gen_EUR-3/static_EUR-3_R13B07/")
icondir <- Sys.getenv("ICONDIR", "/p/scratch/cslts/poll1/git/eCLM_static-file-gen_EUR-3/icon-grid/")

# Reference eCLM topo file
# dummy on the ICON grid (lat=1, lon=ncell), created with ncgen (see run_static_EUR-3.sh)
fnameraw <- Sys.getenv("TOPOFILE_RAW", paste0(outdir,"topo/topodata_dummy.nc"))

# New/Modified eCLM topo file
fnamenew <- Sys.getenv("TOPOFILE_NEW", paste0(outdir,"topo/topodata_EUR-3_R13B07-merit_stream_c261015.nc"))

# Reference files (ICON grid and external parameter)
fnameref <- Sys.getenv("ICONGRID", paste0(icondir,"EUR-3_R13B07_v20260423-00_DOM01.nc"))
fnamerefext <- Sys.getenv("ICONEXT", paste0(icondir,"EUR-3_R13B07_v20260423-00_DOM01_external_parameter.HWSD2-SOILTYP_9_5.nc"))

########
## Start of Program
########

## Read in actual topo
ff <- nc_open(fnameraw)
mask_raw <- ncvar_get(ff,"mask")
topo_raw <- ncvar_get(ff,"TOPO")
nc_close(ff)

## Read in ICON grid file
ff <- nc_open(fnameref)
area_ref <- ncvar_get(ff,"cell_area")
nc_close(ff)

## Read in ICON external file
ff <- nc_open(fnamerefext)
# frland_ref <- ncvar_get(ff,"FR_LAND")
# frlake_ref <- ncvar_get(ff,"FR_LAKE")
lonc_ref <- ncvar_get(ff,"lon") # degrees (clon/clat are in radians)
latc_ref <- ncvar_get(ff,"lat")
topo_ref <- ncvar_get(ff,"topography_c")
nc_close(ff)

#
mask_new <- array(1,dim(mask_raw))

# const
r_earth <- 6371229 # sphere radius of ICON grid (global attribute semi_major_axis)

# transform longitudes to 0..360 and area to radian^2 (ICON cell_area is given in m^2)
lonc_ref[lonc_ref < 0] <- lonc_ref[lonc_ref < 0] + 360
area_ref <- area_ref/r_earth^2

# 
if (length(topo_raw) != length(topo_ref)){ warning("Topography fields do not match!") }

## Overwrite eCLM topo

if (!file.exists(fnamenew))
    system(paste0("cp ",fnameraw," ",fnamenew))

filename <- paste0(fnamenew)
ff <- nc_open(filename,write=TRUE)
ncvar_put(ff,"mask",mask_new)
ncvar_put(ff,"area",area_ref)
ncvar_put(ff,"TOPO",topo_ref)
ncvar_put(ff,"LONGXY",lonc_ref)
ncvar_put(ff,"LATIXY",latc_ref)
nc_close(ff)

print(paste("Write new CLM topo file ",fnamenew))
