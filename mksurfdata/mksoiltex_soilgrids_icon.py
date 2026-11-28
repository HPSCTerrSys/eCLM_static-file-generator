#!/usr/bin/env python
"""
Soil texture (PCT_SAND, PCT_CLAY) for eCLM on an ICON grid from SoilGrids250m v2017

Horizontal: 250m pixels are grouped in blk x blk blocks (default 2x2, i.e. 500m), every
            block is assigned to the nearest ICON cell centre (KD-tree on the unit sphere)
            and sums and counts of valid pixels are accumulated per cell (nodata=255
            excluded) -> mean of all valid SoilGrids pixels in a cell; the blocks only
            blur the cell edges by about one block (use --blk 1 for fine grids)
Vertical:   SoilGrids depths (0,5,15,30,60,100,200cm) are linearly interpolated to the
            node depths of the 10 CLM surface data texture levels
            zsoifl(j) = 0.025*(exp(0.5*(j-0.5))-1) (see SoilStateInitTimeConstMod.F90),
            below 2m the deepest SoilGrids level is used
Gaps:       cells without SoilGrids data (e.g. lakes, glacier, ocean) get the value of
            the nearest cell with data

Output:     netCDF with PCT_SAND(nlevsoi, gridcell), PCT_CLAY(nlevsoi, gridcell)
            to be used by replace_surdat2tsmp.r (LSOIL=T SOILFILE=<output>)

Usage:
  python mksoiltex_soilgrids_icon.py --grid <ICON grid file> --ofile <output.nc> [--nproc 64] [--blk 2]
"""

import os, sys, argparse
from datetime import datetime
import numpy as np
import netCDF4
from osgeo import gdal
from scipy.spatial import cKDTree
from multiprocessing import Pool

gdal.UseExceptions()

SGDIR = '/p/project1/cslts/hartick1/TSMP_EUR-0011/static.resource/00_DataRaw/SoilGrid_v2017/'
VARS = ['SNDPPT', 'CLYPPT']
NSL = 7
DEPTH_SG = np.array([0.0, 0.05, 0.15, 0.3, 0.6, 1.0, 2.0])   # SoilGrids depths in m
NLEVSOIFL = 10
ZSOIFL = 0.025*(np.exp(0.5*(np.arange(1, NLEVSOIFL+1)-0.5))-1.)  # CLM texture node depths in m
NODATA = 255
STRIP = 480      # rows per strip (1 deg)

# set in main before forking (shared with workers)
BLK = None       # block size in 250m pixels (--blk), divisor of STRIP
TREE = None
GT = None
COL0 = COL1 = None
ROW1 = None
DMAX = None


def xyz(lon, lat):
    """lon/lat in radians -> unit vectors"""
    clat = np.cos(lat)
    return np.column_stack((clat*np.cos(lon), clat*np.sin(lon), np.sin(lat)))


def process_strip(row0):
    """accumulate sums and counts per ICON cell for all variables/levels of one strip"""
    nrow = min(STRIP, ROW1-row0)     # last strip can be shorter
    ncol = COL1 - COL0
    data = np.empty((len(VARS)*NSL, nrow, ncol), dtype=np.uint8)
    for iv, var in enumerate(VARS):
        for isl in range(NSL):
            ds = gdal.Open(os.path.join(SGDIR, f'{var}_M_sl{isl+1}_250m_ll.tif'))
            data[iv*NSL+isl] = ds.GetRasterBand(1).ReadAsArray(COL0, row0, ncol, nrow)
            ds = None

    # block sums and valid counts
    nb_r, nb_c = nrow//BLK, ncol//BLK
    d = data[:, :nb_r*BLK, :nb_c*BLK].reshape(data.shape[0], nb_r, BLK, nb_c, BLK)
    valid = d != NODATA
    bsum = np.where(valid, d, 0).sum(axis=(2, 4), dtype=np.float64)
    bcnt = valid.sum(axis=(2, 4), dtype=np.float64)
    del data, d, valid

    # block centres
    dx = GT[1]
    lon = GT[0] + (COL0 + (np.arange(nb_c)+0.5)*BLK)*dx
    lat = GT[3] - (row0 + (np.arange(nb_r)+0.5)*BLK)*dx
    llon, llat = np.meshgrid(np.radians(lon), np.radians(lat))
    dist, idx = TREE.query(xyz(llon.ravel(), llat.ravel()), distance_upper_bound=DMAX)
    inside = np.isfinite(dist)
    idx = idx[inside]
    if idx.size == 0:
        return None

    cells, inv = np.unique(idx, return_inverse=True)
    nvl = bsum.shape[0]
    bsum = bsum.reshape(nvl, -1)[:, inside]
    bcnt = bcnt.reshape(nvl, -1)[:, inside]
    s = np.empty((nvl, cells.size)); c = np.empty((nvl, cells.size))
    for k in range(nvl):
        s[k] = np.bincount(inv, weights=bsum[k], minlength=cells.size)
        c[k] = np.bincount(inv, weights=bcnt[k], minlength=cells.size)
    return cells, s, c


def main(argv):
    global TREE, GT, COL0, COL1, ROW1, DMAX, BLK
    parser = argparse.ArgumentParser()
    parser.add_argument('--grid', required=True, help='ICON grid file')
    parser.add_argument('--ofile', required=True, help='output netCDF file')
    parser.add_argument('--nproc', type=int, default=int(os.environ.get('SLURM_CPUS_PER_TASK', 16)))
    parser.add_argument('--blk', type=int, default=2,
                        help=f'block size in 250m pixels, divisor of {STRIP} (default 2, 1 = no blocks)')
    args = parser.parse_args(argv)
    if args.blk < 1 or STRIP % args.blk != 0:
        parser.error(f'--blk must be a positive divisor of {STRIP}')
    BLK = args.blk

    g = netCDF4.Dataset(args.grid)
    clon = g['clon'][:].astype(np.float64)
    clat = g['clat'][:].astype(np.float64)
    vlon = g['clon_vertices'][:].astype(np.float64)
    vlat = g['clat_vertices'][:].astype(np.float64)
    radius = float(getattr(g, 'semi_major_axis', 6371229.))
    uuid = getattr(g, 'uuidOfHGrid', '')
    g.close()
    ncell = clon.size
    print(f'{datetime.now()} ICON grid: {ncell} cells')

    TREE = cKDTree(xyz(clon, clat))
    # chord distance, 5% larger than the largest centre-vertex distance (circumradius)
    cxyz = xyz(clon, clat)
    DMAX = 0.
    for iv in range(vlon.shape[1]):
        DMAX = max(DMAX, np.linalg.norm(xyz(vlon[:, iv], vlat[:, iv]) - cxyz, axis=1).max())
    DMAX = 1.05*DMAX
    del vlon, vlat, cxyz
    print(f'{datetime.now()} max. distance cell centre - SoilGrids block: {DMAX*radius:.0f} m')

    ds = gdal.Open(os.path.join(SGDIR, 'SNDPPT_M_sl1_250m_ll.tif'))
    GT = ds.GetGeoTransform()
    nx, ny = ds.RasterXSize, ds.RasterYSize
    ds = None
    dx = GT[1]
    lonmin, lonmax = np.degrees(clon).min()-0.1, np.degrees(clon).max()+0.1
    latmin, latmax = np.degrees(clat).min()-0.1, np.degrees(clat).max()+0.1
    COL0 = max(0, int((lonmin-GT[0])/dx)//BLK*BLK)
    COL1 = min(nx, int(np.ceil((lonmax-GT[0])/dx)))
    ROW0 = max(0, int((GT[3]-latmax)/dx)//STRIP*STRIP)
    ROW1 = min(ny, -(-int(np.ceil((GT[3]-latmin)/dx))//BLK)*BLK)
    rows = list(range(ROW0, ROW1, STRIP))
    print(f'{datetime.now()} SoilGrids window cols {COL0}:{COL1} rows {ROW0}:{ROW1}, {len(rows)} strips, {BLK}x{BLK} blocks, {args.nproc} procs')

    nvl = len(VARS)*NSL
    ssum = np.zeros((nvl, ncell)); scnt = np.zeros((nvl, ncell))
    with Pool(args.nproc) as pool:
        for i, res in enumerate(pool.imap_unordered(process_strip, rows)):
            if res is not None:
                cells, s, c = res
                ssum[:, cells] += s
                scnt[:, cells] += c
            if (i+1) % 10 == 0:
                print(f'{datetime.now()} {i+1}/{len(rows)} strips done', flush=True)

    with np.errstate(invalid='ignore', divide='ignore'):
        mean = np.where(scnt > 0, ssum/scnt, np.nan)
    nsample = scnt[0].astype(np.int32)

    # fill gaps with nearest cell with data (per variable and level)
    xyzc = xyz(clon, clat)
    filled = np.zeros(ncell, dtype=np.int8)
    for k in range(nvl):
        ok = np.isfinite(mean[k])
        if (~ok).any():
            _, inear = cKDTree(xyzc[ok]).query(xyzc[~ok])
            mean[k, ~ok] = mean[k, np.where(ok)[0][inear]]
            filled[~ok] = 1
    print(f'{datetime.now()} cells without SoilGrids data (filled by nearest neighbour): {int(filled.sum())}')

    # vertical interpolation to CLM texture levels
    out = {}
    for iv, var in enumerate(VARS):
        sg = mean[iv*NSL:(iv+1)*NSL]                           # (7, ncell)
        w = np.empty((NLEVSOIFL, ncell))
        for j, z in enumerate(ZSOIFL):
            k = np.searchsorted(DEPTH_SG, z) if z < DEPTH_SG[-1] else NSL
            if k >= NSL:
                w[j] = sg[-1]
            else:
                a = (z-DEPTH_SG[k-1])/(DEPTH_SG[k]-DEPTH_SG[k-1])
                w[j] = (1.-a)*sg[k-1] + a*sg[k]
        out[var] = w
    sand, clay = out['SNDPPT'], out['CLYPPT']
    # ensure sand+clay <= 100
    tot = sand + clay
    fac = np.where(tot > 100., 100./np.maximum(tot, 1e-12), 1.)
    sand *= fac; clay *= fac

    # write
    nc = netCDF4.Dataset(args.ofile, 'w', format='NETCDF4')
    nc.createDimension('nlevsoi', NLEVSOIFL)
    nc.createDimension('gridcell', ncell)
    v = nc.createVariable('zsoifl', 'f8', ('nlevsoi',)); v.units = 'm'
    v.long_name = 'node depth of CLM surface data soil texture levels'; v[:] = ZSOIFL
    for name, dat, ln in [('PCT_SAND', sand, 'percent sand'), ('PCT_CLAY', clay, 'percent clay')]:
        v = nc.createVariable(name, 'f8', ('nlevsoi', 'gridcell'), zlib=True)
        v.long_name = ln; v.units = 'unitless'; v[:] = dat
    v = nc.createVariable('NSAMPLE', 'i4', ('gridcell',), zlib=True)
    v.long_name = 'number of valid 250m SoilGrids pixels (sl1, sand)'; v[:] = nsample
    v = nc.createVariable('FILLED', 'i1', ('gridcell',), zlib=True)
    v.long_name = 'texture filled from nearest cell (no SoilGrids data in cell)'; v[:] = filled
    nc.title = 'Soil texture from SoilGrids250m v2017 on ICON grid for eCLM'
    nc.source = SGDIR + '{SNDPPT,CLYPPT}_M_sl[1-7]_250m_ll.tif'
    nc.grid = os.path.abspath(args.grid)
    nc.uuidOfHGrid = uuid
    nc.method = (f'mean of valid 250m pixels, assigned in {BLK}x{BLK} blocks to nearest ICON cell centre; '
                 'linear vertical interpolation to zsoifl; gaps filled by nearest neighbour')
    nc.created_by = os.path.basename(__file__)
    nc.date_created = str(datetime.now())
    nc.close()
    print(f'{datetime.now()} written {args.ofile}')
    for j in range(NLEVSOIFL):
        print(f'  lev {j+1} z={ZSOIFL[j]:.3f}m  sand {sand[j].min():6.2f} {sand[j].mean():6.2f} {sand[j].max():6.2f}'
              f'  clay {clay[j].min():6.2f} {clay[j].mean():6.2f} {clay[j].max():6.2f}')


if __name__ == '__main__':
    main(sys.argv[1:])
