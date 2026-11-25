## Program to CLM5/eCLM domain file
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

# Reference eCLM domainfile (output of gen_domain)
fnameraw <- Sys.getenv("DOMFILE_RAW", paste0(outdir,"domain.lnd.EUR-3_R13B07_EUR-3_R13B07.261015.nc"))

# New/Modified eCLM domainfile
fnamenew <- Sys.getenv("DOMFILE_NEW", paste0(outdir,"domain.lnd.EUR-3_R13B07_EUR-3_R13B07.261015_landlake.nc"))

# Reference files (ICON grid and external pareameter)
l_hom <- F # all grid points active (reference needed)
fnameref <- Sys.getenv("ICONGRID", paste0(icondir,"EUR-3_R13B07_v20260423-00_DOM01.nc"))
fnamerefext <- Sys.getenv("ICONEXT", paste0(icondir,"EUR-3_R13B07_v20260423-00_DOM01_external_parameter.HWSD2-SOILTYP_9_5.nc"))

# 
l_rm_iconlake <- F
fnamenewext <- paste0(outdir,sub(".nc$","_nolakes.nc",basename(fnamerefext)))

# 
l_oas_mask <- F
fnameoasmask <- paste0(outdir,"masks.nc")

########
## Start of Program
########

# const
r_earth <- 6371229 # sphere radius of ICON grid (global attribute semi_major_axis)

## Read in actual grid

ff <- nc_open(fnameraw)
mask_raw <- ncvar_get(ff,"mask")
frac_raw <- ncvar_get(ff,"frac")
area_raw <- ncvar_get(ff,"area")
lonc_raw <- ncvar_get(ff,"xc")
lonv_raw <- ncvar_get(ff,"xv")
nc_close(ff)

if (l_hom){

 # all land
 mask_new <- array(1,dim(mask_raw))
 frac_new <- array(1,dim(frac_raw))

} else {

 ##
 ff <- nc_open(fnameref)
 area_ref <- ncvar_get(ff,"cell_area")
 nc_close(ff)

 ff <- nc_open(fnamerefext)
 frland_ref <- ncvar_get(ff,"FR_LAND")
 frlake_ref <- ncvar_get(ff,"FR_LAKE")
 soiltyp_ref <- ncvar_get(ff,"SOILTYP")
 luclass_ref <- ncvar_get(ff,"LU_CLASS_FRACTION")
 nc_close(ff)

 mask_new <- array(1,dim(mask_raw))

 ## Calculate new mask
 mask_new <- frac_new <- array(1,dim(mask_raw))
 frland_new <- frland_ref+frlake_ref
 mask_new[frland_new<0.5] <- 0 # water points but no lakes
 frac_new[frland_new<0.5] <- 0

} # l_hom

## Remove lake soil type from ICON
if (l_rm_iconlake){
 soiltyp_new <- soiltyp_ref
 ind_frland <- which(frland_new>=0.5)
 for (ii in 1:length(ind_frland)){
   if (soiltyp_ref[ind_frland[ii]]==8 | soiltyp_ref[ind_frland[ii]]==9){
     soiltyp_new[ind_frland[ii]] <- 3 # change to sandy soil
   } # if soiltyp
 } # for ii
 luclass_new <- luclass_ref
 #ind_frlake <- which(frlake_ref>=0.5)
 ind_frlake <- which(frlake_ref>0.)
 for (ii in 1:length(ind_frlake)){
   # take water point lu to vegetation
   luclass_new[ind_frlake[ii],21] <- luclass_ref[ind_frlake[ii],21]-frlake_ref[ind_frlake[ii]]
   luclass_new[ind_frlake[ii],4] <- luclass_ref[ind_frlake[ii],4]+frlake_ref[ind_frlake[ii]]
 } # for ii

 # to check LU_CLASS_FRACTION, NDVIRATIO, NDVI_MAX
} # l_rm_iconlake

# transform all negative longitudes
lonc_new <- lonc_raw
lonc_new[lonc_new< 0] = lonc_new[lonc_new< 0]+360
lonv_new <- lonv_raw
lonv_new[lonv_new< 0] = lonv_new[lonv_new< 0]+360

# transform to radian^2 (ICON cell_area is given in m^2)
area_new <- area_ref/r_earth^2

frlake_new <- array(0,dim(frlake_ref))

## Overwrite eCLM grid

if (!file.exists(fnamenew))
    system(paste0("cp ",fnameraw," ",fnamenew))

filename <- paste0(fnamenew)
ff <- nc_open(filename,write=TRUE)
ncvar_put(ff,"mask",mask_new)
ncvar_put(ff,"frac",frac_new)
ncvar_put(ff,"area",area_new)
ncvar_put(ff,"xc",lonc_new)
ncvar_put(ff,"xv",lonv_new)
nc_close(ff)

print(paste("Write new CLM domain file ",fnamenew))

## Overwrite ICON extpar
if (l_rm_iconlake){
 if (!file.exists(fnamenewext))
    system(paste0("cp ",fnamerefext," ",fnamenewext))

 ff <- nc_open(fnamenewext,write=TRUE)
 ncvar_put(ff,"FR_LAKE",frlake_new)
 ncvar_put(ff,"SOILTYP",soiltyp_new)
 ncvar_put(ff,"LU_CLASS_FRACTION",luclass_new)
 nc_close(ff) 

 print(paste("Write new ICON external parameter",fnamenewext)) 
} # l_rm_iconlake

## rewrite mask.nc
if (l_oas_mask){
 mask_oas <- array(0,dim(mask_raw))
 mask_oas[mask_new==0] <- 1 # inverse mask
 ff <- nc_open(fnameoasmask,write=TRUE)
 ncvar_put(ff,"gclm.msk",mask_oas)
 nc_close(ff)  
} # l_oas_mask
