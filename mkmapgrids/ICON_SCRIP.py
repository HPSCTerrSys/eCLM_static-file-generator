#!/usr/bin/env python
##source and credit :https://gist.github.com/uturuncoglu/4fdf7d4253b250dcf3cad2335651f162#file-esmf_mesh-py and credit

## Reworked to a simple generation of a SCRIP file for an existing ICON-grid definition.
##
## Usage:
##   python ICON_SCRIP.py        (defaults: EUR-R13B05_199920_grid_inclbrz_v2.nc -> ICON_SCRIP.nc)
##   python ICON_SCRIP.py --ifile EUR-3_R13B07_v20260423-00_DOM01.nc --ofile EUR-3_R13B07_SCRIP.nc
##
## Notes:
## - corners are taken from clat_vertices/clon_vertices(cell, nv) without reordering
## - cell_area of ICON grid files is given in m2, SCRIP expects radians^2: grid_area = cell_area / sphere_radius**2

import os, sys
import argparse
import numpy as np
import xarray as xr
from datetime import datetime


def write_to_scrip(filename, center_lat, center_lon, corner_lat, corner_lon, mask, area=None):
    """
    Writes SCRIP grid definition (unstructured, grid_rank=1) to file
    center_*: (ncell), corner_*: (ncell, ncorner), all in radians
    """
    out = xr.Dataset()

    out['grid_dims'] = xr.DataArray(np.array(center_lat.shape, dtype=np.int32),
                                    dims=('grid_rank',))
    out.grid_dims.encoding = {'dtype': np.int32}

    out['grid_center_lat'] = xr.DataArray(center_lat, dims=('grid_size'),
                                          attrs={'units': 'radians'})
    out['grid_center_lon'] = xr.DataArray(center_lon, dims=('grid_size'),
                                          attrs={'units': 'radians'})
    out['grid_corner_lat'] = xr.DataArray(corner_lat, dims=('grid_size', 'grid_corners'),
                                          attrs={'units': 'radians'})
    out['grid_corner_lon'] = xr.DataArray(corner_lon, dims=('grid_size', 'grid_corners'),
                                          attrs={'units': 'radians'})
    out['grid_imask'] = xr.DataArray(mask, dims=('grid_size'),
                                     attrs={'units': 'unitless'})
    out.grid_imask.encoding = {'dtype': np.int32}

    if area is not None:
        out['grid_area'] = xr.DataArray(area, dims=('grid_size'),
                                        attrs={'units': 'radians^2',
                                               'long_name': 'area weights'})

    # force no '_FillValue' if not specified
    for v in out.variables:
        if '_FillValue' not in out[v].encoding:
            out[v].encoding['_FillValue'] = None

    out.attrs = {'title': 'Triangular grid with {} dimension'.format('x'.join(list(map(str, center_lat.shape)))),
                 'created_by': os.path.basename(__file__),
                 'date_created': '{}'.format(datetime.now()),
                 'conventions': 'SCRIP',
                }

    print('Writing {} ...'.format(filename))
    out.to_netcdf(filename)


def main(argv):
    """
    Main driver to write SCRIP grid represenation of an ICON grid file
    """
    parser = argparse.ArgumentParser()
    parser.add_argument('--ifile', default='EUR-R13B05_199920_grid_inclbrz_v2.nc',
                        help='ICON grid file name')
    parser.add_argument('--ofile', default='ICON_SCRIP.nc',
                        help='Output SCRIP file name')
    parser.add_argument('--overwrite', default=False, action='store_true',
                        help='Overwrites output file, defaults to not')
    parser.add_argument('--radius', default=None, type=float,
                        help='Sphere radius in m to convert cell_area to radians^2 '
                             '(default: global attribute sphere_radius/semi_major_axis or 6371229)')
    args = parser.parse_args(argv)

    ifile = args.ifile
    ofile = args.ofile

    if not os.path.isfile(ifile):
        print('Input file could not find!')
        sys.exit(2)

    if os.path.isfile(ofile):
        if args.overwrite:
            print('Removing existing output file {}.'.format(ofile))
            os.remove(ofile)
        else:
            print('Output file exists. Please provide --overwrite flag.')
            sys.exit(2)

    ds = xr.open_dataset(ifile, mask_and_scale=False, decode_times=False)

    radius = args.radius
    if radius is None:
        radius = float(ds.attrs.get('sphere_radius', ds.attrs.get('semi_major_axis', 6371229.)))
    print('Sphere radius used for area conversion: {} m'.format(radius))

    center_lat = ds['clat'].values
    center_lon = ds['clon'].values
    # (cell, nv) as in the ICON grid file
    corner_lat = ds['clat_vertices'].transpose('cell', 'nv').values
    corner_lon = ds['clon_vertices'].transpose('cell', 'nv').values
    area = ds['cell_area'].values / radius**2
    mask = np.ones(center_lat.shape, dtype=np.int32)

    write_to_scrip(ofile, center_lat, center_lon, corner_lat, corner_lon, mask, area)


if __name__ == "__main__":
    main(sys.argv[1:])
