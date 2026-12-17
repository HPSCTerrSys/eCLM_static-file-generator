#!/usr/bin/env python3
"""
Surface Data Comparison Script for CLM5 Surface Data Files
===========================================================
This script compares two CLM5 surface data NetCDF files and creates
visualizations highlighting the differences, saving them as PDFs and
generating an HTML report.

Author: Generated for TSMP-PDAF preprocessing
Usage: python compare_surfdata.py <file1.nc> <file2.nc> [-o output_name]
"""

import os
import sys
import argparse
import base64
from datetime import datetime
import numpy as np
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.patches as mpatches
from netCDF4 import Dataset

# Import shared constants and utilities from visualize_surfdata
from visualize_surfdata import (
    NATPFT_NAMES, CFT_NAMES, URBAN_TYPES, MONTH_NAMES, SOIL_DEPTHS,
    HYD_PARAM_SPECS,
    get_scalar_value, get_1d_array, fig_to_base64,
    create_site_location_figure,
    detect_grid_type, get_field_2d, plot_map, plot_diff_map, plot_map_grid,
    create_domain_map_figure, plot_monthly_timeseries_regional,
    detect_soil_hydraulic_params,
)


def extract_differing_parts(name1, name2):
    """Extract the parts of two filenames that differ."""
    # Remove common prefix
    min_len = min(len(name1), len(name2))
    prefix_end = 0
    for i in range(min_len):
        if name1[i] != name2[i]:
            break
        prefix_end = i + 1

    # Remove common suffix
    suffix_start1 = len(name1)
    suffix_start2 = len(name2)
    for i in range(1, min_len - prefix_end + 1):
        if name1[-i] != name2[-i]:
            break
        suffix_start1 = len(name1) - i + 1
        suffix_start2 = len(name2) - i + 1

    diff1 = name1[prefix_end:suffix_start1].strip('_')
    diff2 = name2[prefix_end:suffix_start2].strip('_')

    if diff1 and diff2:
        return f"{diff1}_vs_{diff2}"
    else:
        # Fallback to timestamp
        return datetime.now().strftime('%Y%m%d_%H%M%S')


def compute_difference(val1, val2):
    """Compute difference and percent change between two values."""
    diff = val2 - val1
    if val1 != 0:
        pct_change = (diff / abs(val1)) * 100
    elif val2 != 0:
        pct_change = np.inf if diff > 0 else -np.inf
    else:
        pct_change = 0
    return diff, pct_change


def get_change_color(diff, threshold=0.01):
    """Get color based on difference: green=same, red=increased, blue=decreased."""
    if abs(diff) < threshold:
        return '#48bb78'  # Green - no change
    elif diff > 0:
        return '#e53e3e'  # Red - increased
    else:
        return '#3182ce'  # Blue - decreased


def plot_comparison_bars(ax, labels, values1, values2, title, units, label1, label2):
    """Create side-by-side bar chart comparing two datasets."""
    x = np.arange(len(labels))
    width = 0.35

    bars1 = ax.bar(x - width/2, values1, width, label=label1, color='#4299e1', edgecolor='#2d3748', alpha=0.8)
    bars2 = ax.bar(x + width/2, values2, width, label=label2, color='#ed8936', edgecolor='#2d3748', alpha=0.8)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=45, ha='right', fontsize=8)
    ax.set_ylabel(f'[{units}]')
    ax.set_title(title, fontsize=11, fontweight='bold')
    ax.legend(fontsize=8)
    ax.grid(axis='y', alpha=0.3)

    return bars1, bars2


def plot_difference_profile(ax, depths, values1, values2, title, units, label1, label2,
                            log_scale=False):
    """Create a soil profile comparison with difference shading."""
    diff = values2 - values1

    if log_scale:
        # Clip to a small positive floor so log axis works for near-zero values
        floor = 1e-10
        v1 = np.where(np.isfinite(values1), np.maximum(values1, floor), np.nan)
        v2 = np.where(np.isfinite(values2), np.maximum(values2, floor), np.nan)
    else:
        v1, v2 = values1, values2

    # Plot both profiles
    ax.plot(v1, depths, 'o-', color='#4299e1', linewidth=2, markersize=8, label=label1)
    ax.plot(v2, depths, 's-', color='#ed8936', linewidth=2, markersize=8, label=label2)

    # Shade the difference
    ax.fill_betweenx(depths, v1, v2, alpha=0.3,
                     color='#48bb78' if np.mean(diff) >= 0 else '#e53e3e')

    ax.invert_yaxis()
    if log_scale:
        ax.set_xscale('log')
    ax.set_xlabel(f'{title} [{units}]')
    ax.set_ylabel('Depth (m)')
    ax.set_title(title, fontsize=11, fontweight='bold')
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)


def plot_monthly_comparison(ax, data1, data2, pft_idx, title, units, label1, label2, pft_name):
    """Plot monthly time series comparison for a specific PFT."""
    months = range(12)

    vals1 = data1[:, pft_idx, 0, 0]
    vals2 = data2[:, pft_idx, 0, 0]

    ax.plot(months, vals1, 'o-', color='#4299e1', linewidth=2, markersize=6, label=label1)
    ax.plot(months, vals2, 's-', color='#ed8936', linewidth=2, markersize=6, label=label2)
    ax.fill_between(months, vals1, vals2, alpha=0.3, color='#a0aec0')

    ax.set_xticks(months)
    ax.set_xticklabels(MONTH_NAMES)
    ax.set_xlabel('Month')
    ax.set_ylabel(f'[{units}]')
    ax.set_title(f'{title} - {pft_name}', fontsize=10, fontweight='bold')
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)


def create_comparison_table(ax, params, title, label1='File 1', label2='File 2'):
    """Create a comparison table with color-coded differences."""
    ax.axis('off')

    # Table data: [Parameter, Label1, Label2, Difference, Change%]
    col_labels = ['Parameter', label1, label2, 'Difference', 'Change %']

    table_data = []
    cell_colors = []

    for param in params:
        name, val1, val2, units = param
        diff, pct = compute_difference(val1, val2)

        # Format values
        if isinstance(val1, float):
            if abs(val1) < 0.01 and val1 != 0:
                val1_str = f'{val1:.2e}'
                val2_str = f'{val2:.2e}'
                diff_str = f'{diff:.2e}'
            else:
                val1_str = f'{val1:.4f}'
                val2_str = f'{val2:.4f}'
                diff_str = f'{diff:.4f}'
        else:
            val1_str = str(val1)
            val2_str = str(val2)
            diff_str = str(diff)

        if np.isinf(pct):
            pct_str = 'N/A'
        else:
            pct_str = f'{pct:+.1f}%'

        table_data.append([f'{name} [{units}]', val1_str, val2_str, diff_str, pct_str])

        # Color based on difference
        color = get_change_color(diff, threshold=0.001)
        cell_colors.append(['white', 'white', 'white', color, color])

    table = ax.table(cellText=table_data, colLabels=col_labels,
                     loc='center', cellLoc='center', colWidths=[0.35, 0.15, 0.15, 0.15, 0.12])

    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1.2, 1.5)

    # Style header
    for j in range(len(col_labels)):
        table[(0, j)].set_facecolor('#667eea')
        table[(0, j)].set_text_props(color='white', fontweight='bold')

    # Apply cell colors
    for i, row_colors in enumerate(cell_colors):
        for j, color in enumerate(row_colors):
            if color != 'white':
                table[(i + 1, j)].set_facecolor(color)
                table[(i + 1, j)].set_text_props(color='white', fontweight='bold')

    ax.set_title(title, fontsize=12, fontweight='bold', pad=20)


def create_html_report(figures_data, file1, file2, label1, label2, output_dir, output_name):
    """Generate an HTML comparison report with all figures embedded."""

    html_template = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Surface Data Comparison Report</title>
    <style>
        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, sans-serif;
            background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        header {{
            background: rgba(255,255,255,0.95);
            padding: 30px;
            border-radius: 15px;
            margin-bottom: 30px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
        }}
        h1 {{
            color: #2d3748;
            font-size: 2.5em;
            margin-bottom: 10px;
        }}
        .subtitle {{
            color: #718096;
            font-size: 1.1em;
        }}
        .file-info {{
            margin-top: 20px;
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
        }}
        .file-card {{
            padding: 15px;
            border-radius: 8px;
            font-size: 0.9em;
        }}
        .file1 {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }}
        .file2 {{
            background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
            color: white;
        }}
        .file-card strong {{
            display: block;
            margin-bottom: 5px;
            font-size: 1.1em;
        }}
        .legend {{
            margin-top: 20px;
            padding: 15px;
            background: #f7fafc;
            border-radius: 8px;
            display: flex;
            gap: 20px;
            justify-content: center;
        }}
        .legend-item {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .legend-color {{
            width: 20px;
            height: 20px;
            border-radius: 4px;
        }}
        .color-same {{ background: #48bb78; }}
        .color-increased {{ background: #e53e3e; }}
        .color-decreased {{ background: #3182ce; }}
        .nav {{
            background: rgba(255,255,255,0.95);
            padding: 20px;
            border-radius: 15px;
            margin-bottom: 30px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
        }}
        .nav h3 {{
            color: #2d3748;
            margin-bottom: 15px;
        }}
        .nav ul {{
            list-style: none;
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
        }}
        .nav a {{
            display: inline-block;
            padding: 8px 16px;
            background: #f5576c;
            color: white;
            text-decoration: none;
            border-radius: 20px;
            font-size: 0.9em;
            transition: all 0.3s ease;
        }}
        .nav a:hover {{
            background: #e53e3e;
            transform: translateY(-2px);
        }}
        .section {{
            background: rgba(255,255,255,0.95);
            padding: 30px;
            border-radius: 15px;
            margin-bottom: 30px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
        }}
        .section h2 {{
            color: #2d3748;
            border-bottom: 3px solid #f5576c;
            padding-bottom: 10px;
            margin-bottom: 20px;
        }}
        .section-description {{
            color: #718096;
            margin-bottom: 20px;
            font-style: italic;
        }}
        .figure-container {{
            text-align: center;
            margin: 20px 0;
            padding: 20px;
            background: #f7fafc;
            border-radius: 10px;
        }}
        .figure-container img {{
            max-width: 100%;
            height: auto;
            border-radius: 8px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }}
        .figure-caption {{
            margin-top: 15px;
            color: #4a5568;
            font-size: 0.95em;
        }}
        .download-btn {{
            display: inline-block;
            margin-top: 10px;
            padding: 8px 16px;
            background: #48bb78;
            color: white;
            text-decoration: none;
            border-radius: 5px;
            font-size: 0.85em;
            transition: background 0.3s ease;
        }}
        .download-btn:hover {{
            background: #38a169;
        }}
        .summary-stats {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin: 20px 0;
        }}
        .stat-card {{
            background: #f7fafc;
            padding: 20px;
            border-radius: 10px;
            text-align: center;
        }}
        .stat-value {{
            font-size: 2em;
            font-weight: bold;
            color: #2d3748;
        }}
        .stat-label {{
            color: #718096;
            font-size: 0.9em;
            margin-top: 5px;
        }}
        footer {{
            text-align: center;
            color: white;
            padding: 20px;
            font-size: 0.9em;
        }}
        @media (max-width: 768px) {{
            h1 {{ font-size: 1.8em; }}
            .file-info {{ grid-template-columns: 1fr; }}
            .nav ul {{ flex-direction: column; }}
            .legend {{ flex-direction: column; align-items: center; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>CLM5 Surface Data Comparison Report</h1>
            <p class="subtitle">Side-by-side comparison of land surface parameters</p>
            <div class="file-info">
                <div class="file-card file1">
                    <strong>{label1}</strong>
                    {file1}
                </div>
                <div class="file-card file2">
                    <strong>{label2}</strong>
                    {file2}
                </div>
            </div>
            <div class="legend">
                <div class="legend-item">
                    <div class="legend-color color-same"></div>
                    <span>No significant change</span>
                </div>
                <div class="legend-item">
                    <div class="legend-color color-increased"></div>
                    <span>Increased in {label2}</span>
                </div>
                <div class="legend-item">
                    <div class="legend-color color-decreased"></div>
                    <span>Decreased in {label2}</span>
                </div>
            </div>
            <div class="metadata" style="margin-top: 15px; color: #718096; font-size: 0.9em;">
                <strong>Generated:</strong> {timestamp}
            </div>
        </header>

        <nav class="nav">
            <h3>Quick Navigation</h3>
            <ul>
                {nav_links}
            </ul>
        </nav>

        {sections}

        <footer>
            <p>Generated by CLM5 Surface Data Comparison Tool</p>
            <p>For discussion of model input parameter changes</p>
        </footer>
    </div>
</body>
</html>"""

    sections_html = ""
    nav_links_html = ""

    for section in figures_data:
        section_id = section['id']
        section_title = section['title']
        section_desc = section.get('description', '')

        nav_links_html += f'<li><a href="#{section_id}">{section_title}</a></li>\n'

        figures_html = ""
        for fig_data in section['figures']:
            pdf_filename = fig_data['pdf_name']
            caption = fig_data['caption']
            img_base64 = fig_data['base64']

            figures_html += f"""
            <div class="figure-container">
                <img src="data:image/png;base64,{img_base64}" alt="{caption}">
                <p class="figure-caption">{caption}</p>
                <a href="{pdf_filename}" class="download-btn">Download PDF</a>
            </div>
            """

        sections_html += f"""
        <section class="section" id="{section_id}">
            <h2>{section_title}</h2>
            <p class="section-description">{section_desc}</p>
            {figures_html}
        </section>
        """

    html_content = html_template.format(
        file1=os.path.basename(file1),
        file2=os.path.basename(file2),
        label1=label1,
        label2=label2,
        timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        nav_links=nav_links_html,
        sections=sections_html
    )

    output_file = os.path.join(output_dir, f'{output_name}.html')
    with open(output_file, 'w') as f:
        f.write(html_content)

    return output_file


def main():
    """Main function to create comparison visualizations."""

    parser = argparse.ArgumentParser(
        description='Compare two CLM5 surface data NetCDF files',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python compare_surfdata.py file1.nc file2.nc 2005 2006
  python compare_surfdata.py file1.nc file2.nc control experiment -o my_comparison
        """
    )
    parser.add_argument('file1', help='First (reference) NetCDF file')
    parser.add_argument('file2', help='Second (comparison) NetCDF file')
    parser.add_argument('label1', help='Label for the first file (used in legends and naming)')
    parser.add_argument('label2', help='Label for the second file (used in legends and naming)')
    parser.add_argument('-o', '--output', dest='output_name', default=None,
                        help='Output name for HTML and figures directory (default: comparison_<label1>_vs_<label2>)')

    args = parser.parse_args()

    # Validate input files
    if not os.path.exists(args.file1):
        print(f"Error: File not found: {args.file1}")
        sys.exit(1)
    if not os.path.exists(args.file2):
        print(f"Error: File not found: {args.file2}")
        sys.exit(1)

    # Use labels for legends
    label1 = args.label1
    label2 = args.label2

    # Determine output name
    if args.output_name:
        output_name = args.output_name
    else:
        # Use labels for default output name
        output_name = f'comparison_{label1}_vs_{label2}'

    # Create output directory
    output_dir = os.path.dirname(args.file1)
    if not output_dir:
        output_dir = '.'
    pdf_dir = os.path.join(output_dir, f'{output_name}_figures')
    os.makedirs(pdf_dir, exist_ok=True)

    print(f"Reading NetCDF files...")
    print(f"  {label1}: {args.file1}")
    print(f"  {label2}: {args.file2}")

    nc1 = Dataset(args.file1, 'r')
    nc2 = Dataset(args.file2, 'r')

    # Detect grid type (both files must match)
    is_regional = detect_grid_type(nc1)
    if detect_grid_type(nc2) != is_regional:
        print("Warning: files have different grid types. Proceeding with "
              f"{'regional' if is_regional else 'single-site'} mode (from file 1).")
    print(f"Grid mode: {'regional' if is_regional else 'single-site'}")

    if is_regional:
        lons1 = get_field_2d(nc1.variables['LONGXY'])
        lats1 = get_field_2d(nc1.variables['LATIXY'])
        lons2 = get_field_2d(nc2.variables['LONGXY'])
        lats2 = get_field_2d(nc2.variables['LATIXY'])
        # Use file-1 grid for plotting (assumed identical for same-domain comparisons)
        lons = lons1
        lats = lats1
        # Land mask from file 1
        if 'LANDFRAC_PFT' in nc1.variables:
            land_mask = get_field_2d(nc1.variables['LANDFRAC_PFT']) > 0
        elif 'PFTDATA_MASK' in nc1.variables:
            land_mask = get_field_2d(nc1.variables['PFTDATA_MASK']).astype(bool)
        else:
            land_mask = np.ones(lons.shape, dtype=bool)
    else:
        lon1 = get_scalar_value(nc1.variables['LONGXY'])
        lat1 = get_scalar_value(nc1.variables['LATIXY'])
        lon2 = get_scalar_value(nc2.variables['LONGXY'])
        lat2 = get_scalar_value(nc2.variables['LATIXY'])

    figures_data = []

    # =========================================================================
    # SECTION 0: Domain / Site Locations Map
    # =========================================================================
    print("Creating Section 0: Domain / Site Locations Map...")
    section0_figures = []

    if is_regional:
        fig_map = create_domain_map_figure(lons, lats)
        if fig_map is not None:
            lon_min = float(np.nanmin(lons))
            lon_max = float(np.nanmax(lons))
            lat_min = float(np.nanmin(lats))
            lat_max = float(np.nanmax(lats))
            pdf_path = os.path.join(pdf_dir, '00_domain_overview.pdf')
            fig_map.savefig(pdf_path, bbox_inches='tight')
            section0_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': (f'Regional domain: {lon_min:.2f}\u00b0\u2013{lon_max:.2f}\u00b0E, '
                            f'{lat_min:.2f}\u00b0\u2013{lat_max:.2f}\u00b0N '
                            f'({lons.shape[1]}\u00d7{lons.shape[0]} cells). '
                            f'Comparing {label1} vs {label2}.'),
                'base64': fig_to_base64(fig_map)
            })
            plt.close(fig_map)
    else:
        fig_map = create_site_location_figure(
            [lon1, lon2], [lat1, lat2], labels=[label1, label2])
        if fig_map is not None:
            pdf_path = os.path.join(pdf_dir, '00_site_locations.pdf')
            fig_map.savefig(pdf_path, bbox_inches='tight')
            section0_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': (f'Site locations: {label1} ({lon1:.3f}\u00b0E, {lat1:.3f}\u00b0N) '
                            f'and {label2} ({lon2:.3f}\u00b0E, {lat2:.3f}\u00b0N).'),
                'base64': fig_to_base64(fig_map)
            })
            plt.close(fig_map)

    if section0_figures:
        figures_data.append({
            'id': 'locations',
            'title': 'Domain / Site Locations',
            'description': 'Geographic overview of the compared domain or sites.',
            'figures': section0_figures
        })

    # =========================================================================
    # SECTION 1: Basic Parameters Comparison
    # =========================================================================
    print("Creating Section 1: Basic Parameters Comparison...")
    section1_figures = []

    # Helper: domain mean of a 2-D field, masked to land cells
    def _dmean(nc, var_name):
        d = get_field_2d(nc.variables[var_name])
        return float(np.nanmean(np.where(land_mask, d, np.nan)))

    if is_regional:
        # Difference maps for key spatial fields
        basic_diff_vars = [
            ('AREA',      'km\u00b2 diff',    'RdBu_r'),
            ('FMAX',      'unitless diff',    'RdBu_r'),
            ('SOIL_COLOR','index diff',       'RdBu_r'),
            ('zbedrock',  'm diff',           'RdBu_r'),
            ('SLOPE',     'deg diff',         'RdBu_r'),
            ('STD_ELEV',  'm diff',           'RdBu_r'),
            ('LAKEDEPTH', 'm diff',           'RdBu_r'),
            ('peatf',     'fraction diff',    'RdBu_r'),
            ('gdp',       'unitless diff',    'RdBu_r'),
        ]
        diff_data, diff_titles, diff_units = [], [], []
        for var_name, units_str, _ in basic_diff_vars:
            if var_name in nc1.variables and var_name in nc2.variables:
                d1 = get_field_2d(nc1.variables[var_name])
                d2 = get_field_2d(nc2.variables[var_name])
                if d1.ndim == 2 and d2.ndim == 2:
                    diff_data.append(d2 - d1)
                    diff_titles.append(f'\u0394 {var_name}')
                    diff_units.append(units_str)

        n = len(diff_data)
        ncols = 3
        nrows = max(1, (n + ncols - 1) // ncols)
        fig, axes = plt.subplots(nrows, ncols,
                                 figsize=(ncols * 4.2, nrows * 3.2), squeeze=False)
        axes_flat = axes.flatten()
        for i in range(n):
            plot_diff_map(axes_flat[i], diff_data[i], lons, lats,
                          diff_titles[i], diff_units[i])
        for i in range(n, len(axes_flat)):
            axes_flat[i].axis('off')
        fig.suptitle(f'Basic Parameters \u2013 Difference ({label2} \u2212 {label1})',
                     fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '01_basic_diff_maps.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section1_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': f'Difference maps of basic parameters ({label2} \u2212 {label1}). Red = increase, Blue = decrease.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

        # Domain-mean comparison table
        scalar_table_params = [
            ('AREA', 'km\u00b2'), ('FMAX', 'unitless'), ('zbedrock', 'm'),
            ('SLOPE', 'deg'), ('STD_ELEV', 'm'), ('peatf', 'fraction'),
            ('PCT_NATVEG', '%'), ('PCT_CROP', '%'), ('PCT_LAKE', '%'),
            ('PCT_WETLAND', '%'), ('PCT_GLACIER', '%'), ('gdp', 'unitless'),
        ]
        tbl_data = []
        for var_name, units_str in scalar_table_params:
            if var_name in nc1.variables and var_name in nc2.variables:
                v1 = _dmean(nc1, var_name)
                v2 = _dmean(nc2, var_name)
                tbl_data.append((f'{var_name} (domain mean)', v1, v2, units_str))
        urban1_mean = float(np.nanmean(np.where(land_mask,
            np.array(nc1.variables['PCT_URBAN'][:], dtype=float).sum(axis=0), np.nan)))
        urban2_mean = float(np.nanmean(np.where(land_mask,
            np.array(nc2.variables['PCT_URBAN'][:], dtype=float).sum(axis=0), np.nan)))
        tbl_data.append(('PCT_URBAN total (domain mean)', urban1_mean, urban2_mean, '%'))

        fig, ax = plt.subplots(figsize=(16, 8))
        create_comparison_table(ax, tbl_data, 'Domain-Mean Parameter Comparison', label1, label2)
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '01b_domain_mean_table.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section1_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Domain-mean comparison of key parameters.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    else:
        fig, axes = plt.subplots(2, 2, figsize=(16, 12))

        basic_params = [
            ('LONGXY', 'degrees E'), ('LATIXY', 'degrees N'),
            ('AREA', 'km^2'), ('FMAX', 'unitless'),
            ('zbedrock', 'm'), ('SLOPE', 'degrees'),
            ('STD_ELEV', 'm'), ('gdp', 'unitless'),
        ]
        basic_data = [(v, get_scalar_value(nc1.variables[v]),
                       get_scalar_value(nc2.variables[v]), u) for v, u in basic_params]
        create_comparison_table(axes[0, 0], basic_data, 'Basic Site Parameters', label1, label2)

        land_params = [
            ('PCT_NATVEG', '%'), ('PCT_CROP', '%'), ('PCT_LAKE', '%'),
            ('PCT_WETLAND', '%'), ('PCT_GLACIER', '%'),
            ('peatf', 'fraction'), ('LANDFRAC_PFT', 'fraction'),
        ]
        land_data = [(v, get_scalar_value(nc1.variables[v]),
                      get_scalar_value(nc2.variables[v]), u) for v, u in land_params]
        land_data.append(('PCT_URBAN (total)',
                          float(np.sum(get_1d_array(nc1.variables['PCT_URBAN']))),
                          float(np.sum(get_1d_array(nc2.variables['PCT_URBAN']))), '%'))
        create_comparison_table(axes[0, 1], land_data, 'Land Cover Fractions', label1, label2)

        soil_data = [(v, get_scalar_value(nc1.variables[v]),
                      get_scalar_value(nc2.variables[v]), u)
                     for v, u in [('SOIL_COLOR', 'index'), ('mxsoil_color', 'count')]]
        create_comparison_table(axes[1, 0], soil_data, 'Soil Parameters', label1, label2)

        other_params = [('LAKEDEPTH', 'm'), ('abm', 'month')]
        other_data = [(v, get_scalar_value(nc1.variables[v]),
                       get_scalar_value(nc2.variables[v]), u) for v, u in other_params]
        create_comparison_table(axes[1, 1], other_data, 'Lake & Other Parameters', label1, label2)

        fig.suptitle('Scalar Parameters Comparison', fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '01_scalar_comparison.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section1_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Comparison of scalar parameters: basic site info, land cover fractions, soil parameters, and lake/other parameters.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    figures_data.append({
        'id': 'scalar-comparison',
        'title': 'Basic Parameters Comparison',
        'description': ('Difference maps and domain-mean comparison table.' if is_regional else
                        'Comparison of single-value parameters. Green = no change, red = increase, blue = decrease.'),
        'figures': section1_figures
    })

    # =========================================================================
    # SECTION 2: Land Cover Comparison
    # =========================================================================
    print("Creating Section 2: Land Cover Comparison...")
    section2_figures = []

    land_labels = ['Natural Veg', 'Cropland', 'Urban', 'Lake', 'Wetland', 'Glacier']

    if is_regional:
        # Domain-mean land cover values (needed also in Section 8)
        urban_sum1 = np.array(nc1.variables['PCT_URBAN'][:], dtype=float).sum(axis=0)
        urban_sum2 = np.array(nc2.variables['PCT_URBAN'][:], dtype=float).sum(axis=0)
        land_vals1 = [
            _dmean(nc1, 'PCT_NATVEG'), _dmean(nc1, 'PCT_CROP'),
            float(np.nanmean(np.where(land_mask, urban_sum1, np.nan))),
            _dmean(nc1, 'PCT_LAKE'), _dmean(nc1, 'PCT_WETLAND'), _dmean(nc1, 'PCT_GLACIER'),
        ]
        land_vals2 = [
            _dmean(nc2, 'PCT_NATVEG'), _dmean(nc2, 'PCT_CROP'),
            float(np.nanmean(np.where(land_mask, urban_sum2, np.nan))),
            _dmean(nc2, 'PCT_LAKE'), _dmean(nc2, 'PCT_WETLAND'), _dmean(nc2, 'PCT_GLACIER'),
        ]

        # Difference maps
        lc_diff_specs = [
            ('PCT_NATVEG', '%'), ('PCT_CROP', '%'), ('PCT_LAKE', '%'),
            ('PCT_WETLAND', '%'), ('PCT_GLACIER', '%'),
        ]
        diff_data, diff_titles, diff_units_list = [], [], []
        for var_name, units_str in lc_diff_specs:
            if var_name in nc1.variables and var_name in nc2.variables:
                d1 = get_field_2d(nc1.variables[var_name])
                d2 = get_field_2d(nc2.variables[var_name])
                diff_data.append(d2 - d1)
                diff_titles.append(f'\u0394 {var_name}')
                diff_units_list.append(units_str)
        diff_data.append(urban_sum2 - urban_sum1)
        diff_titles.append('\u0394 PCT_URBAN (total)')
        diff_units_list.append('%')

        ncols = 3
        n = len(diff_data)
        nrows = max(1, (n + ncols - 1) // ncols)
        fig, axes = plt.subplots(nrows, ncols,
                                 figsize=(ncols * 4.2, nrows * 3.2), squeeze=False)
        axes_flat = axes.flatten()
        for i in range(n):
            plot_diff_map(axes_flat[i], diff_data[i], lons, lats,
                          diff_titles[i], diff_units_list[i])
        for i in range(n, len(axes_flat)):
            axes_flat[i].axis('off')
        fig.suptitle(f'Land Cover \u2013 Difference ({label2} \u2212 {label1})',
                     fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '02_landcover_diff_maps.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section2_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': (f'Difference maps of land cover fractions ({label2} \u2212 {label1}). '
                        'Red = increase, Blue = decrease.'),
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

        # Domain-mean comparison bar chart
        fig, axes = plt.subplots(1, 2, figsize=(14, 6))
        plot_comparison_bars(axes[0], land_labels, land_vals1, land_vals2,
                             'Land Cover Domain Means', '%', label1, label2)
        diffs = np.array(land_vals2) - np.array(land_vals1)
        colors = [get_change_color(d, 0.01) for d in diffs]
        axes[1].bar(land_labels, diffs, color=colors, edgecolor='#2d3748')
        axes[1].axhline(y=0, color='black', linestyle='-', linewidth=0.5)
        axes[1].set_ylabel('Difference (domain-mean) [%]')
        axes[1].set_title('Land Cover Change (domain mean)', fontsize=11, fontweight='bold')
        axes[1].tick_params(axis='x', rotation=45)
        axes[1].grid(axis='y', alpha=0.3)
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '02b_landcover_mean_comparison.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section2_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Domain-mean land cover comparison and differences.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    else:
        land_vals1 = [
            get_scalar_value(nc1.variables['PCT_NATVEG']),
            get_scalar_value(nc1.variables['PCT_CROP']),
            np.sum(get_1d_array(nc1.variables['PCT_URBAN'])),
            get_scalar_value(nc1.variables['PCT_LAKE']),
            get_scalar_value(nc1.variables['PCT_WETLAND']),
            get_scalar_value(nc1.variables['PCT_GLACIER'])
        ]
        land_vals2 = [
            get_scalar_value(nc2.variables['PCT_NATVEG']),
            get_scalar_value(nc2.variables['PCT_CROP']),
            np.sum(get_1d_array(nc2.variables['PCT_URBAN'])),
            get_scalar_value(nc2.variables['PCT_LAKE']),
            get_scalar_value(nc2.variables['PCT_WETLAND']),
            get_scalar_value(nc2.variables['PCT_GLACIER'])
        ]

        fig, axes = plt.subplots(1, 2, figsize=(14, 6))
        plot_comparison_bars(axes[0], land_labels, land_vals1, land_vals2,
                             'Major Land Cover Types', '%', label1, label2)

        diffs = np.array(land_vals2) - np.array(land_vals1)
        colors = [get_change_color(d, 0.01) for d in diffs]
        axes[1].bar(land_labels, diffs, color=colors, edgecolor='#2d3748')
        axes[1].axhline(y=0, color='black', linestyle='-', linewidth=0.5)
        axes[1].set_ylabel('Difference (File2 - File1) [%]')
        axes[1].set_title('Land Cover Change', fontsize=11, fontweight='bold')
        axes[1].tick_params(axis='x', rotation=45)
        axes[1].grid(axis='y', alpha=0.3)

        for i, (d, lbl) in enumerate(zip(diffs, land_labels)):
            if abs(d) > 0.01:
                axes[1].text(i, d + 0.1 * np.sign(d), f'{d:+.2f}', ha='center', fontsize=9)

        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '02_land_cover_comparison.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section2_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Side-by-side comparison of major land cover types and their differences.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    figures_data.append({
        'id': 'land-cover-comparison',
        'title': 'Land Cover Comparison',
        'description': ('Difference maps and domain-mean land cover comparison.' if is_regional else
                        'Comparison of major land cover type fractions between the two files.'),
        'figures': section2_figures
    })

    # =========================================================================
    # SECTION 3: Natural PFT Comparison
    # =========================================================================
    print("Creating Section 3: Natural PFT Comparison...")
    section3_figures = []

    natpft_labels = [NATPFT_NAMES.get(i, f'PFT {i}')[:25] for i in range(15)]

    if is_regional:
        # Domain-mean PCT_NAT_PFT per PFT index (shape: natpft, lat, lon)
        raw1 = np.array(nc1.variables['PCT_NAT_PFT'][:], dtype=float)
        raw2 = np.array(nc2.variables['PCT_NAT_PFT'][:], dtype=float)
        n_pft = raw1.shape[0]
        pct_nat_pft1 = np.array([
            float(np.nanmean(np.where(land_mask, raw1[p], np.nan))) for p in range(n_pft)
        ])
        pct_nat_pft2 = np.array([
            float(np.nanmean(np.where(land_mask, raw2[p], np.nan))) for p in range(n_pft)
        ])

        fig, axes = plt.subplots(1, 2, figsize=(16, 7))
        plot_comparison_bars(axes[0], natpft_labels, pct_nat_pft1, pct_nat_pft2,
                             'Natural PFT Domain Means', '%', label1, label2)
        diffs = pct_nat_pft2 - pct_nat_pft1
        colors = [get_change_color(d, 0.1) for d in diffs]
        y_pos = range(n_pft)
        axes[1].barh(y_pos, diffs, color=colors, edgecolor='#2d3748')
        axes[1].axvline(x=0, color='black', linestyle='-', linewidth=0.5)
        axes[1].set_yticks(y_pos)
        axes[1].set_yticklabels(natpft_labels, fontsize=8)
        axes[1].set_xlabel('Difference domain mean (File2 \u2212 File1) [%]')
        axes[1].set_title('Natural PFT Change (domain mean)', fontsize=11, fontweight='bold')
        axes[1].grid(axis='x', alpha=0.3)
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '03_natural_pft_comparison.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section3_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': ('Domain-mean natural PFT distribution comparison '
                        f'({label2} \u2212 {label1}).'),
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

        # Spatial diff maps for the most changed PFTs
        abs_diffs = np.abs(diffs)
        top_pft_indices = np.argsort(abs_diffs)[::-1][:6]
        top_pft_indices = [p for p in top_pft_indices if abs_diffs[p] > 0.01]
        if top_pft_indices:
            ncols = 3
            nrows = max(1, (len(top_pft_indices) + ncols - 1) // ncols)
            fig, axes = plt.subplots(nrows, ncols,
                                     figsize=(ncols * 4.2, nrows * 3.2), squeeze=False)
            axes_flat = axes.flatten()
            for idx, p in enumerate(top_pft_indices):
                diff2d = raw2[p] - raw1[p]
                plot_diff_map(axes_flat[idx], diff2d, lons, lats,
                              f'\u0394 {natpft_labels[p]}', '%')
            for idx in range(len(top_pft_indices), len(axes_flat)):
                axes_flat[idx].axis('off')
            fig.suptitle(f'Natural PFT Difference Maps ({label2} \u2212 {label1})',
                         fontsize=14, fontweight='bold')
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '03b_natural_pft_diff_maps.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section3_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': ('Spatial difference maps for the most changed natural PFTs. '
                            'Red = increase, Blue = decrease.'),
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)

    else:
        pct_nat_pft1 = get_1d_array(nc1.variables['PCT_NAT_PFT'])
        pct_nat_pft2 = get_1d_array(nc2.variables['PCT_NAT_PFT'])

        fig, axes = plt.subplots(1, 2, figsize=(16, 7))
        plot_comparison_bars(axes[0], natpft_labels, pct_nat_pft1, pct_nat_pft2,
                             'Natural PFT Distribution', '%', label1, label2)

        diffs = pct_nat_pft2 - pct_nat_pft1
        colors = [get_change_color(d, 0.1) for d in diffs]
        y_pos = range(15)
        axes[1].barh(y_pos, diffs, color=colors, edgecolor='#2d3748')
        axes[1].axvline(x=0, color='black', linestyle='-', linewidth=0.5)
        axes[1].set_yticks(y_pos)
        axes[1].set_yticklabels(natpft_labels, fontsize=8)
        axes[1].set_xlabel('Difference (File2 - File1) [%]')
        axes[1].set_title('Natural PFT Change', fontsize=11, fontweight='bold')
        axes[1].grid(axis='x', alpha=0.3)

        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '03_natural_pft_comparison.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section3_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Comparison of natural Plant Functional Type distributions.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    figures_data.append({
        'id': 'natural-pft-comparison',
        'title': 'Natural PFT Comparison',
        'description': ('Domain-mean comparison and spatial difference maps of natural PFTs.'
                        if is_regional else
                        'Comparison of natural Plant Functional Type (PFT) distributions '
                        'within the natural vegetation landunit.'),
        'figures': section3_figures
    })

    # =========================================================================
    # SECTION 4: Crop Functional Types Comparison
    # =========================================================================
    print("Creating Section 4: CFT Comparison...")
    section4_figures = []

    cft_indices = nc1.variables['cft'][:]

    if is_regional:
        raw_cft1 = np.array(nc1.variables['PCT_CFT'][:], dtype=float)
        raw_cft2 = np.array(nc2.variables['PCT_CFT'][:], dtype=float)
        n_cft = raw_cft1.shape[0]
        pct_cft1 = np.array([
            float(np.nanmean(np.where(land_mask, raw_cft1[c], np.nan))) for c in range(n_cft)
        ])
        pct_cft2 = np.array([
            float(np.nanmean(np.where(land_mask, raw_cft2[c], np.nan))) for c in range(n_cft)
        ])
        nonzero_mask = (pct_cft1 > 0.1) | (pct_cft2 > 0.1)

        if np.any(nonzero_mask):
            nonzero_cft1 = pct_cft1[nonzero_mask]
            nonzero_cft2 = pct_cft2[nonzero_mask]
            nonzero_indices = cft_indices[nonzero_mask]
            nonzero_labels = [CFT_NAMES.get(int(i), f'CFT {i}')[:25] for i in nonzero_indices]

            fig, axes = plt.subplots(1, 2, figsize=(16, 7))
            plot_comparison_bars(axes[0], nonzero_labels, nonzero_cft1, nonzero_cft2,
                                 'Crop Type Domain Means', '%', label1, label2)
            diffs_cft = nonzero_cft2 - nonzero_cft1
            colors = [get_change_color(d, 0.1) for d in diffs_cft]
            y_pos = range(len(nonzero_labels))
            axes[1].barh(y_pos, diffs_cft, color=colors, edgecolor='#2d3748')
            axes[1].axvline(x=0, color='black', linestyle='-', linewidth=0.5)
            axes[1].set_yticks(y_pos)
            axes[1].set_yticklabels(nonzero_labels, fontsize=8)
            axes[1].set_xlabel('Difference domain mean (File2 \u2212 File1) [%]')
            axes[1].set_title('Crop Type Change (domain mean)', fontsize=11, fontweight='bold')
            axes[1].grid(axis='x', alpha=0.3)
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '04_cft_comparison.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section4_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': 'Domain-mean CFT distribution comparison (active CFTs only).',
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)

            # Spatial diff maps for the most changed CFTs
            nonzero_all = np.where(nonzero_mask)[0]
            abs_diffs_cft = np.abs(diffs_cft)
            order = np.argsort(abs_diffs_cft)[::-1]
            top_cft_local = [i for i in order if abs_diffs_cft[i] > 0.01][:6]
            top_cft_global = [nonzero_all[i] for i in top_cft_local]
            top_cft_labels = [nonzero_labels[i] for i in top_cft_local]

            if top_cft_global:
                ncols = 3
                nrows = max(1, (len(top_cft_global) + ncols - 1) // ncols)
                fig, axes = plt.subplots(nrows, ncols,
                                         figsize=(ncols * 4.2, nrows * 3.2), squeeze=False)
                axes_flat = axes.flatten()
                for idx, (g, lbl) in enumerate(zip(top_cft_global, top_cft_labels)):
                    diff2d = raw_cft2[g] - raw_cft1[g]
                    plot_diff_map(axes_flat[idx], diff2d, lons, lats,
                                  f'\u0394 {lbl}', '%')
                for idx in range(len(top_cft_global), len(axes_flat)):
                    axes_flat[idx].axis('off')
                fig.suptitle(f'CFT Difference Maps ({label2} \u2212 {label1})',
                             fontsize=14, fontweight='bold')
                plt.tight_layout()
                pdf_path = os.path.join(pdf_dir, '04b_cft_diff_maps.pdf')
                fig.savefig(pdf_path, bbox_inches='tight')
                section4_figures.append({
                    'pdf_name': os.path.basename(pdf_path),
                    'caption': ('Spatial difference maps for the most changed CFTs. '
                                'Red = increase, Blue = decrease.'),
                    'base64': fig_to_base64(fig)
                })
                plt.close(fig)

    else:
        pct_cft1 = get_1d_array(nc1.variables['PCT_CFT'])
        pct_cft2 = get_1d_array(nc2.variables['PCT_CFT'])
        nonzero_mask = (pct_cft1 > 0.1) | (pct_cft2 > 0.1)

        if np.any(nonzero_mask):
            nonzero_cft1 = pct_cft1[nonzero_mask]
            nonzero_cft2 = pct_cft2[nonzero_mask]
            nonzero_indices = cft_indices[nonzero_mask]
            nonzero_labels = [CFT_NAMES.get(int(i), f'CFT {i}')[:25] for i in nonzero_indices]

            fig, axes = plt.subplots(1, 2, figsize=(16, 7))
            plot_comparison_bars(axes[0], nonzero_labels, nonzero_cft1, nonzero_cft2,
                                 'Crop Type Distribution', '%', label1, label2)

            diffs_cft = nonzero_cft2 - nonzero_cft1
            colors = [get_change_color(d, 0.1) for d in diffs_cft]
            y_pos = range(len(nonzero_labels))
            axes[1].barh(y_pos, diffs_cft, color=colors, edgecolor='#2d3748')
            axes[1].axvline(x=0, color='black', linestyle='-', linewidth=0.5)
            axes[1].set_yticks(y_pos)
            axes[1].set_yticklabels(nonzero_labels, fontsize=8)
            axes[1].set_xlabel('Difference (File2 - File1) [%]')
            axes[1].set_title('Crop Type Change', fontsize=11, fontweight='bold')
            axes[1].grid(axis='x', alpha=0.3)

            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '04_cft_comparison.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section4_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': 'Comparison of Crop Functional Type distributions (showing only non-zero CFTs).',
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)

    # ------------------------------------------------------------------
    # Nitrogen fertiliser comparison (CONST_FERTNITRO_CFT)
    # ------------------------------------------------------------------
    if ('CONST_FERTNITRO_CFT' in nc1.variables and
            'CONST_FERTNITRO_CFT' in nc2.variables):
        if is_regional:
            raw_fert1 = np.array(np.ma.filled(
                nc1.variables['CONST_FERTNITRO_CFT'][:], np.nan), dtype=float)
            raw_fert2 = np.array(np.ma.filled(
                nc2.variables['CONST_FERTNITRO_CFT'][:], np.nan), dtype=float)
            n_fert = raw_fert1.shape[0]
            fert1 = np.array([
                float(np.nanmean(np.where(land_mask, raw_fert1[c], np.nan)))
                for c in range(n_fert)
            ])
            fert2 = np.array([
                float(np.nanmean(np.where(land_mask, raw_fert2[c], np.nan)))
                for c in range(n_fert)
            ])
        else:
            raw_fert1 = None
            raw_fert2 = None
            fert1 = np.asarray(get_1d_array(nc1.variables['CONST_FERTNITRO_CFT']), dtype=float)
            fert2 = np.asarray(get_1d_array(nc2.variables['CONST_FERTNITRO_CFT']), dtype=float)
            n_fert = min(len(fert1), len(cft_indices))

        fert_mask = (fert1 > 0) | (fert2 > 0)
        if np.any(fert_mask):
            fert_idx = np.where(fert_mask)[0]
            fert_labels = [CFT_NAMES.get(int(cft_indices[c]), f'CFT {cft_indices[c]}')[:25]
                           for c in fert_idx]

            fig, axes = plt.subplots(1, 2, figsize=(16, 7))
            plot_comparison_bars(axes[0], fert_labels, fert1[fert_mask], fert2[fert_mask],
                                 'Nitrogen Fertilizer Domain Means'
                                 if is_regional else 'Nitrogen Fertilizer',
                                 'gN/m\u00b2/yr', label1, label2)
            diffs_fert = fert2[fert_mask] - fert1[fert_mask]
            colors = [get_change_color(d, 0.01) for d in diffs_fert]
            y_pos = range(len(fert_labels))
            axes[1].barh(y_pos, diffs_fert, color=colors, edgecolor='#2d3748')
            axes[1].axvline(x=0, color='black', linestyle='-', linewidth=0.5)
            axes[1].set_yticks(y_pos)
            axes[1].set_yticklabels(fert_labels, fontsize=8)
            axes[1].set_xlabel('Difference (File2 \u2212 File1) [gN/m\u00b2/yr]')
            axes[1].set_title('Nitrogen Fertilizer Change', fontsize=11, fontweight='bold')
            axes[1].grid(axis='x', alpha=0.3)
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '04c_nitrogen_fertilizer_comparison.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section4_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': ('Domain-mean nitrogen fertilizer comparison and change '
                            '(non-zero CFTs only).' if is_regional else
                            'Nitrogen fertilizer comparison and change (non-zero CFTs only).'),
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)

            # Spatial difference maps for the most changed CFTs
            if is_regional and raw_fert1 is not None:
                abs_fert = np.abs(diffs_fert)
                order = np.argsort(abs_fert)[::-1]
                top_local = [i for i in order if abs_fert[i] > 0.01][:6]
                top_global = [fert_idx[i] for i in top_local]
                if top_global:
                    ncols = 3
                    nrows = max(1, (len(top_global) + ncols - 1) // ncols)
                    fig, axes = plt.subplots(nrows, ncols,
                                             figsize=(ncols * 4.2, nrows * 3.2),
                                             squeeze=False)
                    axes_flat = axes.flatten()
                    for idx, g in enumerate(top_global):
                        lbl = CFT_NAMES.get(int(cft_indices[g]), f'CFT {cft_indices[g]}')[:25]
                        plot_diff_map(axes_flat[idx], raw_fert2[g] - raw_fert1[g],
                                      lons, lats, f'\u0394 {lbl}', 'gN/m\u00b2/yr')
                    for idx in range(len(top_global), len(axes_flat)):
                        axes_flat[idx].axis('off')
                    fig.suptitle(f'Fertilizer Difference Maps ({label2} \u2212 {label1})',
                                 fontsize=14, fontweight='bold')
                    plt.tight_layout()
                    pdf_path = os.path.join(pdf_dir, '04d_fertilizer_diff_maps.pdf')
                    fig.savefig(pdf_path, bbox_inches='tight')
                    section4_figures.append({
                        'pdf_name': os.path.basename(pdf_path),
                        'caption': ('Spatial difference maps for the most changed crop types. '
                                    'Red = increase, Blue = decrease.'),
                        'base64': fig_to_base64(fig)
                    })
                    plt.close(fig)

    figures_data.append({
        'id': 'cft-comparison',
        'title': 'Crop Functional Types Comparison',
        'description': ('Domain-mean CFT and fertilizer comparison and spatial difference maps.'
                        if is_regional else
                        'Comparison of Crop Functional Type (CFT) distributions and fertilizer '
                        'application rates within the crop landunit.'),
        'figures': section4_figures
    })

    # =========================================================================
    # SECTION 5: Soil Properties Comparison
    # =========================================================================
    print("Creating Section 5: Soil Properties Comparison...")
    section5_figures = []

    if is_regional:
        # PCT_SAND, PCT_CLAY, ORGANIC shape: (nlevsoi, lsmlat, lsmlon)
        raw_sand1 = np.array(nc1.variables['PCT_SAND'][:], dtype=float)
        raw_sand2 = np.array(nc2.variables['PCT_SAND'][:], dtype=float)
        raw_clay1 = np.array(nc1.variables['PCT_CLAY'][:], dtype=float)
        raw_clay2 = np.array(nc2.variables['PCT_CLAY'][:], dtype=float)
        raw_org1  = np.array(nc1.variables['ORGANIC'][:],  dtype=float)
        raw_org2  = np.array(nc2.variables['ORGANIC'][:],  dtype=float)
        n_lev = raw_sand1.shape[0]

        # Domain-mean profiles
        sand1 = np.array([float(np.nanmean(np.where(land_mask, raw_sand1[l], np.nan)))
                          for l in range(n_lev)])
        sand2 = np.array([float(np.nanmean(np.where(land_mask, raw_sand2[l], np.nan)))
                          for l in range(n_lev)])
        clay1 = np.array([float(np.nanmean(np.where(land_mask, raw_clay1[l], np.nan)))
                          for l in range(n_lev)])
        clay2 = np.array([float(np.nanmean(np.where(land_mask, raw_clay2[l], np.nan)))
                          for l in range(n_lev)])
        org1  = np.array([float(np.nanmean(np.where(land_mask, raw_org1[l], np.nan)))
                          for l in range(n_lev)])
        org2  = np.array([float(np.nanmean(np.where(land_mask, raw_org2[l], np.nan)))
                          for l in range(n_lev)])
        depths = np.array(SOIL_DEPTHS[:n_lev])

        # Domain-mean profile comparison
        fig, axes = plt.subplots(1, 3, figsize=(15, 6))
        plot_difference_profile(axes[0], depths, sand1, sand2, 'Sand Content (domain mean)', '%', label1, label2)
        plot_difference_profile(axes[1], depths, clay1, clay2, 'Clay Content (domain mean)', '%', label1, label2)
        plot_difference_profile(axes[2], depths, org1, org2, 'Organic Matter (domain mean)', 'kg/m\u00b3', label1, label2)
        fig.suptitle('Soil Properties \u2013 Domain-Mean Profiles', fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '05_soil_profiles.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section5_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Domain-mean soil profiles with shaded difference areas.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

        # Depth-mean difference maps
        sand_dm1 = np.nanmean(raw_sand1, axis=0)
        sand_dm2 = np.nanmean(raw_sand2, axis=0)
        clay_dm1 = np.nanmean(raw_clay1, axis=0)
        clay_dm2 = np.nanmean(raw_clay2, axis=0)
        org_dm1  = np.nanmean(raw_org1,  axis=0)
        org_dm2  = np.nanmean(raw_org2,  axis=0)

        fig, axes = plt.subplots(1, 3, figsize=(14, 4), squeeze=False)
        axes_flat = axes.flatten()
        plot_diff_map(axes_flat[0], sand_dm2 - sand_dm1, lons, lats, '\u0394 Sand (depth mean)', '%')
        plot_diff_map(axes_flat[1], clay_dm2 - clay_dm1, lons, lats, '\u0394 Clay (depth mean)', '%')
        plot_diff_map(axes_flat[2], org_dm2  - org_dm1,  lons, lats, '\u0394 Organic (depth mean)', 'kg/m\u00b3')
        fig.suptitle(f'Soil Difference Maps ({label2} \u2212 {label1})',
                     fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '05b_soil_diff_maps.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section5_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': ('Depth-mean difference maps for soil properties. '
                        'Red = increase, Blue = decrease.'),
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    else:
        sand1 = get_1d_array(nc1.variables['PCT_SAND'])
        sand2 = get_1d_array(nc2.variables['PCT_SAND'])
        clay1 = get_1d_array(nc1.variables['PCT_CLAY'])
        clay2 = get_1d_array(nc2.variables['PCT_CLAY'])
        org1  = get_1d_array(nc1.variables['ORGANIC'])
        org2  = get_1d_array(nc2.variables['ORGANIC'])
        depths = np.array(SOIL_DEPTHS)

        fig, axes = plt.subplots(1, 3, figsize=(15, 6))
        plot_difference_profile(axes[0], depths, sand1, sand2, 'Sand Content', '%', label1, label2)
        plot_difference_profile(axes[1], depths, clay1, clay2, 'Clay Content', '%', label1, label2)
        plot_difference_profile(axes[2], depths, org1, org2, 'Organic Matter', 'kg/m3', label1, label2)

        fig.suptitle('Soil Properties Comparison by Depth', fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '05_soil_comparison.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section5_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Vertical profiles of soil properties with shaded areas showing differences between files.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

        # Soil difference table
        fig, ax = plt.subplots(figsize=(14, 8))

        soil_layer_data = []
        for i, depth in enumerate(SOIL_DEPTHS):
            soil_layer_data.append((f'Sand @ {depth:.2f}m', sand1[i], sand2[i], '%'))
            soil_layer_data.append((f'Clay @ {depth:.2f}m', clay1[i], clay2[i], '%'))
            soil_layer_data.append((f'Organic @ {depth:.2f}m', org1[i], org2[i], 'kg/m3'))

        diff_layers = [(n, v1, v2, u) for n, v1, v2, u in soil_layer_data if abs(v2 - v1) > 0.01]

        if diff_layers:
            create_comparison_table(ax, diff_layers[:15], 'Soil Properties with Differences', label1, label2)
        else:
            ax.text(0.5, 0.5, 'No significant differences in soil properties',
                    ha='center', va='center', transform=ax.transAxes, fontsize=14)
            ax.axis('off')

        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '05b_soil_diff_table.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section5_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Table of soil properties showing layers with significant differences.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    figures_data.append({
        'id': 'soil-comparison',
        'title': 'Soil Properties Comparison',
        'description': ('Domain-mean soil profiles and depth-mean difference maps.'
                        if is_regional else
                        'Comparison of soil texture (sand, clay) and organic matter content across depth layers.'),
        'figures': section5_figures
    })

    # =========================================================================
    # SECTION 5b: Soil Hydraulic Parameters Comparison (optional)
    # =========================================================================
    # Accumulator for summary section: list of (name, v1, v2, units)
    summary_hyd_entries = []

    hyd_info1 = detect_soil_hydraulic_params(nc1)
    hyd_info2 = detect_soil_hydraulic_params(nc2)

    if hyd_info1 is not None or hyd_info2 is not None:
        print("Creating Section 5b: Soil Hydraulic Parameters Comparison...")
        section5b_figures = []

        # Use metadata from whichever file has the parameters; prefer nc1
        hyd_info = hyd_info1 or hyd_info2
        suffix = hyd_info['suffix']
        n_lev  = hyd_info['n_lev']
        depths = np.array(SOIL_DEPTHS[:n_lev])
        suffix_note = (f'_adj variant \u2013 first {n_lev} soil layers'
                       if suffix == '_adj' else f'{n_lev} soil layers')

        if is_regional:
            for base, display, units_str, log_scale in HYD_PARAM_SPECS:
                vname = f'{base}{suffix}'
                has1 = vname in nc1.variables
                has2 = vname in nc2.variables
                if not has1 and not has2:
                    continue

                if has1:
                    raw1 = np.array(nc1.variables[vname][:n_lev], dtype=float)
                    if hasattr(raw1, 'mask'):
                        raw1 = np.ma.filled(raw1, np.nan)
                    prof1 = np.array([
                        float(np.nanmean(np.where(land_mask, raw1[l], np.nan)))
                        for l in range(n_lev)
                    ])
                else:
                    raw1  = None
                    prof1 = np.full(n_lev, np.nan)

                if has2:
                    raw2 = np.array(nc2.variables[vname][:n_lev], dtype=float)
                    if hasattr(raw2, 'mask'):
                        raw2 = np.ma.filled(raw2, np.nan)
                    prof2 = np.array([
                        float(np.nanmean(np.where(land_mask, raw2[l], np.nan)))
                        for l in range(n_lev)
                    ])
                else:
                    raw2  = None
                    prof2 = np.full(n_lev, np.nan)

                fig, axes = plt.subplots(1, 2, figsize=(12, 6))
                plot_difference_profile(axes[0], depths, prof1, prof2,
                                        f'{display} (domain mean)', units_str,
                                        label1, label2, log_scale=log_scale)
                if raw1 is not None and raw2 is not None:
                    diff_dm = np.nanmean(raw2, axis=0) - np.nanmean(raw1, axis=0)
                    plot_diff_map(axes[1], diff_dm, lons, lats,
                                  f'\u0394 {display} (depth mean)', units_str)
                else:
                    axes[1].axis('off')
                    missing = label1 if not has1 else label2
                    axes[1].text(0.5, 0.5, f'Variable absent in {missing}',
                                 ha='center', va='center', transform=axes[1].transAxes,
                                 fontsize=12)
                fig.suptitle(f'{display} \u2013 Comparison ({label2} \u2212 {label1})',
                             fontsize=13, fontweight='bold')
                plt.tight_layout()
                safe_name = base.lower()
                pdf_path = os.path.join(pdf_dir, f'05h_{safe_name}_comparison.pdf')
                fig.savefig(pdf_path, bbox_inches='tight')
                section5b_figures.append({
                    'pdf_name': os.path.basename(pdf_path),
                    'caption': (f'{display}: domain-mean profile comparison and depth-mean '
                                f'difference map ({label2} \u2212 {label1}).'),
                    'base64': fig_to_base64(fig)
                })
                plt.close(fig)

                # Accumulate per-layer values for the summary section
                for i in range(n_lev):
                    summary_hyd_entries.append((
                        f'{display} @ {SOIL_DEPTHS[i]:.2f}m',
                        float(prof1[i]) if np.isfinite(prof1[i]) else np.nan,
                        float(prof2[i]) if np.isfinite(prof2[i]) else np.nan,
                        units_str,
                    ))

        else:
            # Single-site: combined profile comparison figure + per-layer table
            available_params = []
            for base, display, units_str, log_scale in HYD_PARAM_SPECS:
                vname = f'{base}{suffix}'
                has1 = vname in nc1.variables
                has2 = vname in nc2.variables
                if not has1 and not has2:
                    continue
                prof1 = (get_1d_array(nc1.variables[vname])[:n_lev]
                         if has1 else np.full(n_lev, np.nan))
                prof2 = (get_1d_array(nc2.variables[vname])[:n_lev]
                         if has2 else np.full(n_lev, np.nan))
                available_params.append((base, display, units_str, log_scale, prof1, prof2))
                # Accumulate per-layer values for the summary section
                for i in range(n_lev):
                    summary_hyd_entries.append((
                        f'{display} @ {depths[i]:.2f}m',
                        float(prof1[i]) if np.isfinite(prof1[i]) else np.nan,
                        float(prof2[i]) if np.isfinite(prof2[i]) else np.nan,
                        units_str,
                    ))

            if available_params:
                n_p = len(available_params)
                fig, axes = plt.subplots(1, n_p, figsize=(n_p * 4, 7), squeeze=False)
                for idx, (base, display, units_str, log_scale, prof1, prof2) in enumerate(available_params):
                    plot_difference_profile(axes[0][idx], depths, prof1, prof2,
                                            display, units_str, label1, label2,
                                            log_scale=log_scale)
                fig.suptitle('Soil Hydraulic Parameters Comparison',
                             fontsize=13, fontweight='bold')
                plt.tight_layout()
                pdf_path = os.path.join(pdf_dir, '05h_soil_hydraulic_profiles.pdf')
                fig.savefig(pdf_path, bbox_inches='tight')
                section5b_figures.append({
                    'pdf_name': os.path.basename(pdf_path),
                    'caption': (f'Vertical profile comparison of soil hydraulic parameters '
                                f'({suffix_note}). Shaded area shows the difference.'),
                    'base64': fig_to_base64(fig)
                })
                plt.close(fig)

                # Per-layer difference table (rows with non-trivial differences)
                tbl_data = []
                for base, display, units_str, log_scale, prof1, prof2 in available_params:
                    for i, d in enumerate(depths):
                        v1 = float(prof1[i]) if np.isfinite(prof1[i]) else 0.0
                        v2 = float(prof2[i]) if np.isfinite(prof2[i]) else 0.0
                        if abs(v2 - v1) > 1e-10:
                            tbl_data.append((f'{display} @ {d:.2f}m', v1, v2, units_str))

                fig, ax = plt.subplots(figsize=(16, max(5, len(tbl_data[:20]) * 0.6 + 2)))
                if tbl_data:
                    create_comparison_table(ax, tbl_data[:20],
                                            'Soil Hydraulic Parameter Differences by Layer',
                                            label1, label2)
                else:
                    ax.text(0.5, 0.5,
                            'No significant differences in soil hydraulic parameters',
                            ha='center', va='center', transform=ax.transAxes, fontsize=14)
                    ax.axis('off')
                plt.tight_layout()
                pdf_path = os.path.join(pdf_dir, '05h_soil_hydraulic_table.pdf')
                fig.savefig(pdf_path, bbox_inches='tight')
                section5b_figures.append({
                    'pdf_name': os.path.basename(pdf_path),
                    'caption': 'Layer-by-layer comparison table for soil hydraulic parameters.',
                    'base64': fig_to_base64(fig)
                })
                plt.close(fig)

        if section5b_figures:
            figures_data.append({
                'id': 'soil-hydraulic-comparison',
                'title': 'Soil Hydraulic Parameters',
                'description': (
                    f'Comparison of soil hydraulic parameters '
                    f'(PSIS_SAT{suffix}, THETAS{suffix}, SHAPE_PARAM{suffix}, KSAT{suffix}). '
                    'Derived from perturbed soil textures via Clapp-Hornberger pedotransfer '
                    'functions; present only in ensemble members generated by '
                    'soil_params_perturb.py.'
                ),
                'figures': section5b_figures
            })

    # =========================================================================
    # SECTION 6: Monthly Vegetation Comparison
    # =========================================================================
    print("Creating Section 6: Monthly Vegetation Comparison...")
    section6_figures = []

    lai1 = np.array(nc1.variables['MONTHLY_LAI'][:], dtype=float)
    lai2 = np.array(nc2.variables['MONTHLY_LAI'][:], dtype=float)

    all_pft_names = {**NATPFT_NAMES, **CFT_NAMES}
    n_pft_lai = lai1.shape[1]

    # ------------------------------------------------------------------
    # Helpers for the additional monthly vegetation variables
    # ------------------------------------------------------------------
    def _read_monthly_var(var_name):
        """Read a (time, pft, lat, lon) variable from both files as float."""
        if var_name not in nc1.variables or var_name not in nc2.variables:
            return None, None
        a1 = nc1.variables[var_name][:]
        a2 = nc2.variables[var_name][:]
        if hasattr(a1, 'mask'):
            a1 = np.ma.filled(a1, np.nan)
        if hasattr(a2, 'mask'):
            a2 = np.ma.filled(a2, np.nan)
        return np.array(a1, dtype=float), np.array(a2, dtype=float)

    def _monthly_domain_means(arr):
        """Return (12, n_pft) domain-mean values for regional or single-site data."""
        if is_regional:
            return np.array([
                [float(np.nanmean(np.where(land_mask, arr[m, p], np.nan)))
                 for p in range(arr.shape[1])]
                for m in range(12)
            ])
        return np.array([
            [float(arr[m, p, 0, 0]) for p in range(arr.shape[1])]
            for m in range(12)
        ])

    def _active_pfts(dm1, dm2):
        return [p for p in range(dm1.shape[1])
                if np.any(dm1[:, p] > 0) or np.any(dm2[:, p] > 0)]

    def _plot_monthly_pft_comparison(var_name, display, units, pdf_name, caption):
        a1, a2 = _read_monthly_var(var_name)
        if a1 is None:
            return
        dm1 = _monthly_domain_means(a1)
        dm2 = _monthly_domain_means(a2)
        active = _active_pfts(dm1, dm2)
        n_plots = min(6, len(active))
        if n_plots == 0:
            return
        months = range(12)
        fig, axes_grid = plt.subplots(2, 3, figsize=(15, 10))
        axes_grid = axes_grid.flatten()
        suffix = ' (domain mean)' if is_regional else ''
        for i, pft_idx in enumerate(active[:n_plots]):
            pft_name = all_pft_names.get(pft_idx, f'PFT {pft_idx}')[:30]
            ax = axes_grid[i]
            ax.plot(months, dm1[:, pft_idx], 'o-', color='#4299e1',
                    linewidth=2, markersize=6, label=label1)
            ax.plot(months, dm2[:, pft_idx], 's-', color='#ed8936',
                    linewidth=2, markersize=6, label=label2)
            ax.fill_between(months, dm1[:, pft_idx], dm2[:, pft_idx],
                            alpha=0.3, color='#a0aec0')
            ax.set_xticks(months)
            ax.set_xticklabels(MONTH_NAMES, rotation=45, ha='right', fontsize=7)
            ax.set_ylabel(f'[{units}]')
            ax.set_title(f'{display} \u2013 {pft_name}', fontsize=9, fontweight='bold')
            ax.legend(fontsize=7)
            ax.grid(alpha=0.3)
        for i in range(n_plots, 6):
            axes_grid[i].axis('off')
        fig.suptitle(f'{display}{suffix} Comparison', fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, pdf_name)
        fig.savefig(pdf_path, bbox_inches='tight')
        section6_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': caption,
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    def _plot_monthly_diff_heatmap(var_name, display, units, pdf_name, caption):
        a1, a2 = _read_monthly_var(var_name)
        if a1 is None:
            return
        dm1 = _monthly_domain_means(a1)
        dm2 = _monthly_domain_means(a2)
        active = _active_pfts(dm1, dm2)
        if not active:
            return
        shown = active[:15]
        diff_matrix = dm2[:, shown].T - dm1[:, shown].T
        vmax = float(np.nanmax(np.abs(diff_matrix))) or 1.0
        fig, ax = plt.subplots(figsize=(14, 8))
        im = ax.imshow(diff_matrix, cmap='RdBu_r', aspect='auto', vmin=-vmax, vmax=vmax)
        ax.set_xticks(range(12))
        ax.set_xticklabels(MONTH_NAMES)
        ax.set_yticks(range(len(shown)))
        ax.set_yticklabels([all_pft_names.get(p, f'PFT {p}')[:25] for p in shown],
                           fontsize=8)
        suffix = 'domain mean, ' if is_regional else ''
        ax.set_title(f'{display} Difference ({suffix}{label2} \u2212 {label1})',
                     fontsize=12, fontweight='bold')
        plt.colorbar(im, ax=ax, label=f'{display} diff ({units})')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, pdf_name)
        fig.savefig(pdf_path, bbox_inches='tight')
        section6_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': caption,
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    def _plot_canopy_height_comparison():
        top1, top2 = _read_monthly_var('MONTHLY_HEIGHT_TOP')
        bot1, bot2 = _read_monthly_var('MONTHLY_HEIGHT_BOT')
        if top1 is None or bot1 is None:
            return
        dmt1 = _monthly_domain_means(top1)
        dmt2 = _monthly_domain_means(top2)
        dmb1 = _monthly_domain_means(bot1)
        dmb2 = _monthly_domain_means(bot2)
        active = _active_pfts(dmt1, dmt2)
        n_plots = min(3, len(active))
        if n_plots == 0:
            return
        months = range(12)
        fig, axes = plt.subplots(2, n_plots, figsize=(5 * n_plots, 8), squeeze=False)
        suffix = ' (domain mean)' if is_regional else ''
        for i, pft_idx in enumerate(active[:n_plots]):
            pft_name = all_pft_names.get(pft_idx, f'PFT {pft_idx}')[:30]
            for row, (d1, d2, label) in enumerate([
                (dmt1, dmt2, 'Top Height'),
                (dmb1, dmb2, 'Bottom Height'),
            ]):
                ax = axes[row][i]
                ax.plot(months, d1[:, pft_idx], 'o-', color='#4299e1',
                        linewidth=2, markersize=6, label=label1)
                ax.plot(months, d2[:, pft_idx], 's-', color='#ed8936',
                        linewidth=2, markersize=6, label=label2)
                ax.fill_between(months, d1[:, pft_idx], d2[:, pft_idx],
                                alpha=0.3, color='#a0aec0')
                ax.set_xticks(months)
                ax.set_xticklabels(MONTH_NAMES, rotation=45, ha='right', fontsize=7)
                ax.set_ylabel('[m]')
                ax.set_title(f'{label} \u2013 {pft_name}', fontsize=9, fontweight='bold')
                ax.legend(fontsize=7)
                ax.grid(alpha=0.3)
        fig.suptitle(f'Canopy Heights{suffix} Comparison', fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '06e_canopy_height_comparison.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section6_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': ('Monthly canopy top and bottom height comparison for active PFTs. '
                        'Shaded area shows the difference.'),
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)


    if is_regional:
        # Domain-mean LAI per PFT per month: (12, n_pft)
        dm_lai1 = np.array([
            [float(np.nanmean(np.where(land_mask, lai1[m, p], np.nan)))
             for p in range(n_pft_lai)]
            for m in range(12)
        ])
        dm_lai2 = np.array([
            [float(np.nanmean(np.where(land_mask, lai2[m, p], np.nan)))
             for p in range(n_pft_lai)]
            for m in range(12)
        ])

        # Active PFTs (non-zero domain-mean in either file)
        active_pfts = [p for p in range(n_pft_lai)
                       if np.any(dm_lai1[:, p] > 0) or np.any(dm_lai2[:, p] > 0)]

        # Time-series comparison for up to 6 active PFTs
        n_plots = min(6, len(active_pfts))
        if n_plots > 0:
            fig, axes_grid = plt.subplots(2, 3, figsize=(15, 10))
            axes_grid = axes_grid.flatten()
            months = range(12)
            for i, pft_idx in enumerate(active_pfts[:n_plots]):
                pft_name = all_pft_names.get(pft_idx, f'PFT {pft_idx}')[:30]
                ax = axes_grid[i]
                ax.plot(months, dm_lai1[:, pft_idx], 'o-', color='#4299e1',
                        linewidth=2, markersize=6, label=label1)
                ax.plot(months, dm_lai2[:, pft_idx], 's-', color='#ed8936',
                        linewidth=2, markersize=6, label=label2)
                ax.fill_between(months, dm_lai1[:, pft_idx], dm_lai2[:, pft_idx],
                                alpha=0.3, color='#a0aec0')
                ax.set_xticks(months)
                ax.set_xticklabels(MONTH_NAMES, rotation=45, ha='right', fontsize=7)
                ax.set_ylabel('[m\u00b2/m\u00b2]')
                ax.set_title(f'LAI \u2013 {pft_name}', fontsize=9, fontweight='bold')
                ax.legend(fontsize=7)
                ax.grid(alpha=0.3)
            for i in range(n_plots, 6):
                axes_grid[i].axis('off')
            fig.suptitle('Monthly LAI Comparison (domain mean) by PFT',
                         fontsize=14, fontweight='bold')
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '06_lai_comparison.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section6_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': ('Domain-mean monthly LAI comparison for active PFTs. '
                            'Shaded area shows the difference.'),
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)

        # Domain-mean LAI difference heatmap
        fig, ax = plt.subplots(figsize=(14, 8))
        if active_pfts:
            shown = active_pfts[:15]
            lai_diff_matrix = dm_lai2[:, shown].T - dm_lai1[:, shown].T  # (n_shown, 12)
            vmax = float(np.nanmax(np.abs(lai_diff_matrix))) or 1.0
            im = ax.imshow(lai_diff_matrix, cmap='RdBu_r', aspect='auto',
                           vmin=-vmax, vmax=vmax)
            ax.set_xticks(range(12))
            ax.set_xticklabels(MONTH_NAMES)
            ax.set_yticks(range(len(shown)))
            ax.set_yticklabels([all_pft_names.get(p, f'PFT {p}')[:25] for p in shown], fontsize=8)
            ax.set_title(f'LAI Difference (domain mean, {label2} \u2212 {label1})',
                         fontsize=12, fontweight='bold')
            plt.colorbar(im, ax=ax, label='LAI diff (m\u00b2/m\u00b2)')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '06b_lai_diff_heatmap.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section6_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': ('Heatmap of domain-mean LAI differences by PFT and month. '
                        'Blue = decrease, Red = increase in File 2.'),
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    else:
        # Active PFTs (single-site: index [0, 0])
        active_pfts = []
        for pft in range(n_pft_lai):
            if np.any(lai1[:, pft, 0, 0] > 0) or np.any(lai2[:, pft, 0, 0] > 0):
                active_pfts.append(pft)

        n_plots = min(6, len(active_pfts))
        if n_plots > 0:
            fig, axes_grid = plt.subplots(2, 3, figsize=(15, 10))
            axes_grid = axes_grid.flatten()

            for i, pft_idx in enumerate(active_pfts[:n_plots]):
                pft_name = all_pft_names.get(pft_idx, f'PFT {pft_idx}')[:30]
                plot_monthly_comparison(axes_grid[i], lai1, lai2, pft_idx,
                                        'LAI', 'm2/m2', label1, label2, pft_name)

            for i in range(n_plots, 6):
                axes_grid[i].axis('off')

            fig.suptitle('Monthly LAI Comparison by PFT', fontsize=14, fontweight='bold')
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '06_lai_comparison.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section6_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': 'Monthly Leaf Area Index (LAI) comparison for active PFTs. Shaded area shows the difference.',
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)

        # LAI difference heatmap
        fig, ax = plt.subplots(figsize=(14, 8))
        if active_pfts:
            shown = active_pfts[:15]
            lai_diff_matrix = np.zeros((len(shown), 12))
            for i, pft in enumerate(shown):
                lai_diff_matrix[i, :] = lai2[:, pft, 0, 0] - lai1[:, pft, 0, 0]

            vmax = float(np.nanmax(np.abs(lai_diff_matrix))) or 1.0
            im = ax.imshow(lai_diff_matrix, cmap='RdBu_r', aspect='auto',
                           vmin=-vmax, vmax=vmax)
            ax.set_xticks(range(12))
            ax.set_xticklabels(MONTH_NAMES)
            ax.set_yticks(range(len(shown)))
            ax.set_yticklabels([all_pft_names.get(p, f'PFT {p}')[:25] for p in shown], fontsize=8)
            ax.set_title('LAI Difference (File2 - File1)', fontsize=12, fontweight='bold')
            plt.colorbar(im, ax=ax, label='LAI difference (m2/m2)')

        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '06b_lai_diff_heatmap.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section6_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': 'Heatmap of LAI differences by PFT and month. Blue = decrease, Red = increase in File 2.',
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    # Additional monthly vegetation variables: SAI and canopy heights
    _plot_monthly_pft_comparison(
        'MONTHLY_SAI', 'Monthly SAI', 'm\u00b2/m\u00b2', '06c_sai_comparison.pdf',
        ('Domain-mean monthly SAI comparison for active PFTs. '
         'Shaded area shows the difference.' if is_regional else
         'Monthly Stem Area Index (SAI) comparison for active PFTs. '
         'Shaded area shows the difference.'))
    _plot_monthly_diff_heatmap(
        'MONTHLY_SAI', 'SAI', 'm\u00b2/m\u00b2', '06d_sai_diff_heatmap.pdf',
        ('Heatmap of domain-mean SAI differences by PFT and month. '
         'Blue = decrease, Red = increase in File 2.'))
    _plot_canopy_height_comparison()

    figures_data.append({
        'id': 'lai-comparison',
        'title': 'Monthly Vegetation Comparison',
        'description': ('Domain-mean monthly LAI/SAI timeseries comparison, difference heatmaps, '
                        'and canopy height comparison.' if is_regional else
                        'Comparison of monthly Leaf/Stem Area Index values and canopy heights '
                        'for active Plant Functional Types.'),
        'figures': section6_figures
    })

    # =========================================================================
    # SECTION 7: Urban Parameters Comparison
    # =========================================================================
    print("Creating Section 7: Urban Parameters Comparison...")
    section7_figures = []

    def _urban_dmean(nc, var_name, urban_idx):
        """Domain-mean of a (numurbl, lat, lon) urban variable for one urban class."""
        d = np.array(nc.variables[var_name][:], dtype=float)
        return float(np.nanmean(np.where(land_mask, d[urban_idx], np.nan)))

    n_urban = len(URBAN_TYPES)

    def _urban_var_values(nc, var_name, level=None):
        """Per-urban-class values for (numurbl, lat, lon) or
        (numrad|nlevurb, numurbl, lat, lon) variables."""
        if is_regional:
            d = nc.variables[var_name][:]
            if hasattr(d, 'mask'):
                d = np.ma.filled(d, np.nan)
            d = np.squeeze(np.array(d, dtype=float))
            if level is not None:
                d = d[level]
            if d.ndim == 2:
                return np.array([float(np.nanmean(np.where(land_mask, d, np.nan)))])
            return np.array([
                float(np.nanmean(np.where(land_mask, d[i], np.nan)))
                for i in range(min(n_urban, d.shape[0]))
            ])
        d = np.asarray(get_1d_array(nc.variables[var_name]), dtype=float)
        if level is not None:
            d = d[level]
        return np.atleast_1d(d)[:n_urban]

    def _urban_panel_figure(specs, suptitle, pdf_name, caption):
        """Create a grid of side-by-side urban-variable comparisons."""
        panels = []
        for spec in specs:
            var_name, display, units, level = spec[:4]
            scale = spec[4] if len(spec) > 4 else 1.0
            if var_name in nc1.variables and var_name in nc2.variables:
                panels.append((var_name, display, units, level, scale))
        if not panels:
            return
        ncols = min(3, len(panels))
        nrows = max(1, (len(panels) + ncols - 1) // ncols)
        fig, axes = plt.subplots(nrows, ncols,
                                 figsize=(ncols * 5.2, nrows * 4.0), squeeze=False)
        axes_flat = axes.flatten()
        for ax, (var_name, display, units, level, scale) in zip(axes_flat, panels):
            v1 = _urban_var_values(nc1, var_name, level) * scale
            v2 = _urban_var_values(nc2, var_name, level) * scale
            plot_comparison_bars(ax, URBAN_TYPES, v1, v2, display, units, label1, label2)
        for ax in axes_flat[len(panels):]:
            ax.axis('off')
        fig.suptitle(suptitle, fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, pdf_name)
        fig.savefig(pdf_path, bbox_inches='tight')
        section7_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': caption,
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    if is_regional:
        pct_urban1 = np.array([_urban_dmean(nc1, 'PCT_URBAN', i) for i in range(n_urban)])
        pct_urban2 = np.array([_urban_dmean(nc2, 'PCT_URBAN', i) for i in range(n_urban)])
        hwr1 = np.array([_urban_dmean(nc1, 'CANYON_HWR', i) for i in range(n_urban)])
        hwr2 = np.array([_urban_dmean(nc2, 'CANYON_HWR', i) for i in range(n_urban)])
        ht1  = np.array([_urban_dmean(nc1, 'HT_ROOF',    i) for i in range(n_urban)])
        ht2  = np.array([_urban_dmean(nc2, 'HT_ROOF',    i) for i in range(n_urban)])
        tb1  = np.array([_urban_dmean(nc1, 'T_BUILDING_MIN', i) for i in range(n_urban)]) - 273.15
        tb2  = np.array([_urban_dmean(nc2, 'T_BUILDING_MIN', i) for i in range(n_urban)]) - 273.15
        rf1  = np.array([_urban_dmean(nc1, 'WTLUNIT_ROOF', i) for i in range(n_urban)])
        rf2  = np.array([_urban_dmean(nc2, 'WTLUNIT_ROOF', i) for i in range(n_urban)])
        pr1  = np.array([_urban_dmean(nc1, 'WTROAD_PERV',  i) for i in range(n_urban)])
        pr2  = np.array([_urban_dmean(nc2, 'WTROAD_PERV',  i) for i in range(n_urban)])
    else:
        pct_urban1 = get_1d_array(nc1.variables['PCT_URBAN'])
        pct_urban2 = get_1d_array(nc2.variables['PCT_URBAN'])
        hwr1 = get_1d_array(nc1.variables['CANYON_HWR'])
        hwr2 = get_1d_array(nc2.variables['CANYON_HWR'])
        ht1  = get_1d_array(nc1.variables['HT_ROOF'])
        ht2  = get_1d_array(nc2.variables['HT_ROOF'])
        tb1  = get_1d_array(nc1.variables['T_BUILDING_MIN']) - 273.15
        tb2  = get_1d_array(nc2.variables['T_BUILDING_MIN']) - 273.15
        rf1  = get_1d_array(nc1.variables['WTLUNIT_ROOF'])
        rf2  = get_1d_array(nc2.variables['WTLUNIT_ROOF'])
        pr1  = get_1d_array(nc1.variables['WTROAD_PERV'])
        pr2  = get_1d_array(nc2.variables['WTROAD_PERV'])

    fig, axes = plt.subplots(2, 3, figsize=(15, 10))
    plot_comparison_bars(axes[0, 0], URBAN_TYPES, pct_urban1, pct_urban2,
                         'Urban Fraction' + (' (domain mean)' if is_regional else ''),
                         '%', label1, label2)
    plot_comparison_bars(axes[0, 1], URBAN_TYPES, hwr1, hwr2,
                         'Canyon H/W Ratio' + (' (domain mean)' if is_regional else ''),
                         'ratio', label1, label2)
    plot_comparison_bars(axes[0, 2], URBAN_TYPES, ht1, ht2,
                         'Roof Height' + (' (domain mean)' if is_regional else ''),
                         'm', label1, label2)
    plot_comparison_bars(axes[1, 0], URBAN_TYPES, tb1, tb2,
                         'Min Building Temp' + (' (domain mean)' if is_regional else ''),
                         '\u00b0C', label1, label2)
    plot_comparison_bars(axes[1, 1], URBAN_TYPES, rf1, rf2,
                         'Roof Fraction' + (' (domain mean)' if is_regional else ''),
                         'fraction', label1, label2)
    plot_comparison_bars(axes[1, 2], URBAN_TYPES, pr1, pr2,
                         'Pervious Road Fraction' + (' (domain mean)' if is_regional else ''),
                         'fraction', label1, label2)

    fig.suptitle('Urban Parameters Comparison', fontsize=14, fontweight='bold')
    plt.tight_layout()
    pdf_path = os.path.join(pdf_dir, '07_urban_comparison.pdf')
    fig.savefig(pdf_path, bbox_inches='tight')
    section7_figures.append({
        'pdf_name': os.path.basename(pdf_path),
        'caption': ('Domain-mean urban parameter comparison across three density classes.'
                    if is_regional else
                    'Comparison of urban parameters across three density classes.'),
        'base64': fig_to_base64(fig)
    })
    plt.close(fig)

    # Extended urban properties: thickness, emissivity, albedo, thermal
    _urban_panel_figure(
        [
            ('THICK_ROOF', 'Roof Thickness', 'm', None),
            ('THICK_WALL', 'Wall Thickness', 'm', None),
            ('EM_IMPROAD', 'Impervious Road Emissivity', 'fraction', None),
            ('EM_PERROAD', 'Pervious Road Emissivity', 'fraction', None),
            ('EM_ROOF', 'Roof Emissivity', 'fraction', None),
            ('EM_WALL', 'Wall Emissivity', 'fraction', None),
        ],
        'Urban Building Thickness & Emissivity Comparison',
        '07b_urban_extended_comparison.pdf',
        ('Comparison of building element thicknesses and surface emissivities '
         'across the three urban density classes.'))

    _urban_panel_figure(
        [
            ('ALB_IMPROAD_DIR', 'Impervious Road Albedo (VIS)', 'fraction', 0),
            ('ALB_PERROAD_DIR', 'Pervious Road Albedo (VIS)', 'fraction', 0),
            ('ALB_ROOF_DIR', 'Roof Albedo (VIS)', 'fraction', 0),
            ('ALB_WALL_DIR', 'Wall Albedo (VIS)', 'fraction', 0),
        ],
        'Urban Direct Albedo Comparison (Visible Band)',
        '07c_urban_albedo_comparison.pdf',
        ('Comparison of direct visible-band albedos for the four urban surfaces.'))

    _urban_panel_figure(
        [
            ('TK_ROOF', 'Roof Thermal Conductivity', 'W/m\u00b7K', 0),
            ('TK_WALL', 'Wall Thermal Conductivity', 'W/m\u00b7K', 0),
            ('TK_IMPROAD', 'Impervious Road Thermal Conductivity', 'W/m\u00b7K', 0),
            ('CV_ROOF', 'Roof Heat Capacity', 'MJ/m\u00b3\u00b7K', 0, 1e-6),
            ('CV_WALL', 'Wall Heat Capacity', 'MJ/m\u00b3\u00b7K', 0, 1e-6),
            ('CV_IMPROAD', 'Impervious Road Heat Capacity', 'MJ/m\u00b3\u00b7K', 0, 1e-6),
        ],
        'Urban Thermal Properties Comparison (Layer 1)',
        '07d_urban_thermal_comparison.pdf',
        ('Comparison of thermal conductivity and volumetric heat capacity '
         'for the first urban surface layer.'))

    figures_data.append({
        'id': 'urban-comparison',
        'title': 'Urban Parameters Comparison',
        'description': ('Domain-mean urban canyon, building, radiative, and thermal '
                        'parameter comparison.' if is_regional else
                        'Comparison of urban canyon, building, radiative, and thermal '
                        'parameters for three density classes.'),
        'figures': section7_figures
    })

    # =========================================================================
    # SECTION 8: Emission Factors & Other Parameters Comparison
    # =========================================================================
    print("Creating Section 8: Emission Factors & Other Parameters Comparison...")
    section8_figures = []

    # --- Biogenic emission factors ---
    ef_vars = ['EF1_BTR', 'EF1_FET', 'EF1_FDT', 'EF1_SHR', 'EF1_GRS', 'EF1_CRP']
    ef_labels = ['Broadleaf Trees', 'Fineleaf Evergreen Trees',
                 'Fineleaf Deciduous Trees', 'Shrubs', 'Grasses', 'Crops']
    ef_present = [v for v in ef_vars if v in nc1.variables and v in nc2.variables]

    if ef_present:
        ef_display = [ef_labels[ef_vars.index(v)] for v in ef_present]
        if is_regional:
            diff_data, diff_titles = [], []
            for var_name in ef_present:
                d1 = get_field_2d(nc1.variables[var_name])
                d2 = get_field_2d(nc2.variables[var_name])
                diff_data.append(d2 - d1)
                diff_titles.append(f'\u0394 {var_name}')
            n = len(diff_data)
            ncols = 3
            nrows = max(1, (n + ncols - 1) // ncols)
            fig, axes = plt.subplots(nrows, ncols,
                                     figsize=(ncols * 4.2, nrows * 3.2), squeeze=False)
            axes_flat = axes.flatten()
            for i in range(n):
                plot_diff_map(axes_flat[i], diff_data[i], lons, lats,
                              diff_titles[i], 'unitless')
            for i in range(n, len(axes_flat)):
                axes_flat[i].axis('off')
            fig.suptitle(f'Isoprene Emission Factors \u2013 Difference ({label2} \u2212 {label1})',
                         fontsize=14, fontweight='bold')
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '08_emission_diff_maps.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section8_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': ('Difference maps of isoprene emission factors. '
                            'Red = increase, Blue = decrease.'),
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)
        else:
            ef1 = [get_scalar_value(nc1.variables[v]) for v in ef_present]
            ef2 = [get_scalar_value(nc2.variables[v]) for v in ef_present]
            fig, ax = plt.subplots(figsize=(14, 6))
            plot_comparison_bars(ax, ef_display, ef1, ef2,
                                 'Isoprene Emission Factors', 'unitless', label1, label2)
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '08_emission_comparison.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section8_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': 'Comparison of isoprene emission factors by vegetation type.',
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)

    # --- Constant harvest rates ---
    harvest_vars = ['CONST_HARVEST_VH1', 'CONST_HARVEST_VH2', 'CONST_HARVEST_SH1',
                    'CONST_HARVEST_SH2', 'CONST_HARVEST_SH3']
    harvest_labels = ['Primary Forest', 'Primary Non-Forest', 'Sec. Mature Forest',
                      'Sec. Young Forest', 'Sec. Non-Forest']
    harvest_present = [v for v in harvest_vars
                       if v in nc1.variables and v in nc2.variables]

    if harvest_present:
        harvest_display = [harvest_labels[harvest_vars.index(v)] for v in harvest_present]
        if is_regional:
            diff_data, diff_titles = [], []
            for var_name in harvest_present:
                d1 = get_field_2d(nc1.variables[var_name])
                d2 = get_field_2d(nc2.variables[var_name])
                diff_data.append(d2 - d1)
                diff_titles.append(f'\u0394 {var_name}')
            n = len(diff_data)
            ncols = 3
            nrows = max(1, (n + ncols - 1) // ncols)
            fig, axes = plt.subplots(nrows, ncols,
                                     figsize=(ncols * 4.2, nrows * 3.2), squeeze=False)
            axes_flat = axes.flatten()
            for i in range(n):
                plot_diff_map(axes_flat[i], diff_data[i], lons, lats,
                              diff_titles[i], 'gC/m\u00b2/yr')
            for i in range(n, len(axes_flat)):
                axes_flat[i].axis('off')
            fig.suptitle(f'Constant Harvest Rates \u2013 Difference ({label2} \u2212 {label1})',
                         fontsize=14, fontweight='bold')
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '08b_harvest_diff_maps.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section8_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': ('Difference maps of constant harvest rates. '
                            'Red = increase, Blue = decrease.'),
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)
        else:
            h1 = [get_scalar_value(nc1.variables[v]) for v in harvest_present]
            h2 = [get_scalar_value(nc2.variables[v]) for v in harvest_present]
            fig, ax = plt.subplots(figsize=(12, 6))
            plot_comparison_bars(ax, harvest_display, h1, h2,
                                 'Constant Harvest Rates', 'gC/m\u00b2/yr', label1, label2)
            plt.tight_layout()
            pdf_path = os.path.join(pdf_dir, '08b_harvest_comparison.pdf')
            fig.savefig(pdf_path, bbox_inches='tight')
            section8_figures.append({
                'pdf_name': os.path.basename(pdf_path),
                'caption': 'Comparison of constant harvest rates for different land cover types.',
                'base64': fig_to_base64(fig)
            })
            plt.close(fig)

    # --- Glacier elevation classes ---
    if all(v in nc1.variables and v in nc2.variables
           for v in ['GLC_MEC', 'PCT_GLC_MEC', 'TOPO_GLC_MEC']):
        glc_mec = get_1d_array(nc1.variables['GLC_MEC'])
        if is_regional:
            raw_pct1 = np.array(np.ma.filled(nc1.variables['PCT_GLC_MEC'][:], np.nan),
                                dtype=float)
            raw_pct2 = np.array(np.ma.filled(nc2.variables['PCT_GLC_MEC'][:], np.nan),
                                dtype=float)
            raw_topo1 = np.array(np.ma.filled(nc1.variables['TOPO_GLC_MEC'][:], np.nan),
                                 dtype=float)
            raw_topo2 = np.array(np.ma.filled(nc2.variables['TOPO_GLC_MEC'][:], np.nan),
                                 dtype=float)
            n_glc = raw_pct1.shape[0]
            pct1 = np.array([float(np.nanmean(np.where(land_mask, raw_pct1[i], np.nan)))
                             for i in range(n_glc)])
            pct2 = np.array([float(np.nanmean(np.where(land_mask, raw_pct2[i], np.nan)))
                             for i in range(n_glc)])
            topo1 = np.array([float(np.nanmean(np.where(land_mask, raw_topo1[i], np.nan)))
                              for i in range(n_glc)])
            topo2 = np.array([float(np.nanmean(np.where(land_mask, raw_topo2[i], np.nan)))
                              for i in range(n_glc)])
        else:
            pct1 = np.asarray(get_1d_array(nc1.variables['PCT_GLC_MEC']), dtype=float)
            pct2 = np.asarray(get_1d_array(nc2.variables['PCT_GLC_MEC']), dtype=float)
            topo1 = np.asarray(get_1d_array(nc1.variables['TOPO_GLC_MEC']), dtype=float)
            topo2 = np.asarray(get_1d_array(nc2.variables['TOPO_GLC_MEC']), dtype=float)
            n_glc = min(len(pct1), len(pct2), len(topo1), len(topo2))

        if len(glc_mec) == n_glc + 1:
            glc_labels = [f'{glc_mec[i]:.0f}\u2013{glc_mec[i + 1]:.0f} m'
                          for i in range(n_glc)]
        else:
            glc_labels = [f'Class {i}' for i in range(n_glc)]

        fig, axes = plt.subplots(1, 2, figsize=(16, 6))
        plot_comparison_bars(axes[0], glc_labels, pct1[:n_glc], pct2[:n_glc],
                             'Glacier Fraction by Elevation Class' +
                             (' (domain mean)' if is_regional else ''),
                             '%', label1, label2)
        plot_comparison_bars(axes[1], glc_labels, topo1[:n_glc], topo2[:n_glc],
                             'Mean Elevation by Glacier Class' +
                             (' (domain mean)' if is_regional else ''),
                             'm', label1, label2)
        fig.suptitle('Glacier Elevation Classes Comparison', fontsize=14, fontweight='bold')
        plt.tight_layout()
        pdf_path = os.path.join(pdf_dir, '08c_glacier_comparison.pdf')
        fig.savefig(pdf_path, bbox_inches='tight')
        section8_figures.append({
            'pdf_name': os.path.basename(pdf_path),
            'caption': ('Comparison of glacier fraction and mean elevation across '
                        'the glacier elevation classes.'),
            'base64': fig_to_base64(fig)
        })
        plt.close(fig)

    if section8_figures:
        figures_data.append({
            'id': 'other-parameters',
            'title': 'Emission Factors & Other Parameters',
            'description': ('Biogenic emission factors, constant harvest rates, and '
                            'glacier elevation classes.' if is_regional else
                            'Biogenic emission factors, constant harvest rates, and '
                            'glacier elevation classes for the site.'),
            'figures': section8_figures
        })

    # =========================================================================
    # SECTION 9: Summary of All Differences
    # =========================================================================
    print("Creating Section 9: Summary of Differences...")
    section9_figures = []

    # --- Scalar parameters ---
    summary_vars = ['AREA', 'FMAX', 'zbedrock', 'SLOPE', 'STD_ELEV',
                    'PCT_NATVEG', 'PCT_CROP', 'PCT_LAKE', 'PCT_WETLAND', 'PCT_GLACIER',
                    'SOIL_COLOR', 'peatf', 'gdp', 'LAKEDEPTH']
    scalar_diffs = []
    for var in summary_vars:
        try:
            if is_regional:
                v1 = _dmean(nc1, var)
                v2 = _dmean(nc2, var)
            else:
                v1 = get_scalar_value(nc1.variables[var])
                v2 = get_scalar_value(nc2.variables[var])
            diff = abs(v2 - v1)
            if diff > 0.001:
                scalar_diffs.append((var, v1, v2, diff))
        except Exception:
            pass

    # --- Additional 2-D parameters from Section 8 (emission factors, harvest) ---
    n_extra_scalar_total = 0
    for var in ef_vars + harvest_vars:
        if var not in nc1.variables or var not in nc2.variables:
            continue
        n_extra_scalar_total += 1
        try:
            if is_regional:
                v1 = _dmean(nc1, var)
                v2 = _dmean(nc2, var)
            else:
                v1 = get_scalar_value(nc1.variables[var])
                v2 = get_scalar_value(nc2.variables[var])
            diff = abs(v2 - v1)
            if diff > 0.001:
                scalar_diffs.append((var, v1, v2, diff))
        except Exception:
            pass

    # --- Fertilizer diffs (CONST_FERTNITRO_CFT, active CFTs only) ---
    fert_diffs = []
    n_fert_total = 0
    fert1 = np.array([])
    fert2 = np.array([])
    fert_active = []
    if ('CONST_FERTNITRO_CFT' in nc1.variables and
            'CONST_FERTNITRO_CFT' in nc2.variables):
        if is_regional:
            raw_fert1 = np.array(np.ma.filled(
                nc1.variables['CONST_FERTNITRO_CFT'][:], np.nan), dtype=float)
            raw_fert2 = np.array(np.ma.filled(
                nc2.variables['CONST_FERTNITRO_CFT'][:], np.nan), dtype=float)
            n_fert = raw_fert1.shape[0]
            fert1 = np.array([
                float(np.nanmean(np.where(land_mask, raw_fert1[c], np.nan)))
                for c in range(n_fert)
            ])
            fert2 = np.array([
                float(np.nanmean(np.where(land_mask, raw_fert2[c], np.nan)))
                for c in range(n_fert)
            ])
        else:
            fert1 = np.asarray(get_1d_array(nc1.variables['CONST_FERTNITRO_CFT']),
                               dtype=float)
            fert2 = np.asarray(get_1d_array(nc2.variables['CONST_FERTNITRO_CFT']),
                               dtype=float)
            n_fert = min(len(fert1), len(fert2), len(cft_indices))

        fert_active = [c for c in range(n_fert) if fert1[c] > 0 or fert2[c] > 0]
        n_fert_total = len(fert_active)
        for c in fert_active:
            v1 = float(fert1[c])
            v2 = float(fert2[c])
            diff = abs(v2 - v1)
            if diff > 0.001:
                cft_name = CFT_NAMES.get(int(cft_indices[c]),
                                         f'CFT {cft_indices[c]}')[:25]
                fert_diffs.append((f'Fertilizer {cft_name}', v1, v2, diff))

    # --- Glacier class diffs (PCT_GLC_MEC) ---
    glc_diffs = []
    n_glc_total = 0
    pct1 = np.array([])
    pct2 = np.array([])
    glc_labels = []
    if all(v in nc1.variables and v in nc2.variables
           for v in ['GLC_MEC', 'PCT_GLC_MEC']):
        if is_regional:
            raw_pct1 = np.array(np.ma.filled(nc1.variables['PCT_GLC_MEC'][:], np.nan),
                                dtype=float)
            raw_pct2 = np.array(np.ma.filled(nc2.variables['PCT_GLC_MEC'][:], np.nan),
                                dtype=float)
            n_glc = min(raw_pct1.shape[0], raw_pct2.shape[0])
            pct1 = np.array([float(np.nanmean(np.where(land_mask, raw_pct1[i], np.nan)))
                             for i in range(n_glc)])
            pct2 = np.array([float(np.nanmean(np.where(land_mask, raw_pct2[i], np.nan)))
                             for i in range(n_glc)])
        else:
            pct1 = np.asarray(get_1d_array(nc1.variables['PCT_GLC_MEC']), dtype=float)
            pct2 = np.asarray(get_1d_array(nc2.variables['PCT_GLC_MEC']), dtype=float)
            n_glc = min(len(pct1), len(pct2))
        n_glc_total = n_glc
        glc_mec = get_1d_array(nc1.variables['GLC_MEC'])
        if len(glc_mec) == n_glc + 1:
            glc_labels = [f'{glc_mec[i]:.0f}\u2013{glc_mec[i + 1]:.0f} m'
                          for i in range(n_glc)]
        else:
            glc_labels = [f'Class {i}' for i in range(n_glc)]
        for i in range(n_glc):
            v1 = float(pct1[i])
            v2 = float(pct2[i])
            diff = abs(v2 - v1)
            if diff > 0.001:
                glc_diffs.append((f'Glacier class {i}', v1, v2, diff))

    # --- Soil texture diffs (sand1/clay1/org1 computed in Section 5) ---
    n_soil_lev = len(sand1)
    soil_texture_diffs = []
    for i in range(n_soil_lev):
        d = SOIL_DEPTHS[i]
        for _name, _a1, _a2 in [
            (f'Sand @ {d:.2f}m',    float(sand1[i]), float(sand2[i])),
            (f'Clay @ {d:.2f}m',    float(clay1[i]), float(clay2[i])),
            (f'Organic @ {d:.2f}m', float(org1[i]),  float(org2[i])),
        ]:
            if abs(_a2 - _a1) > 0.001:
                soil_texture_diffs.append((_name, _a1, _a2, abs(_a2 - _a1)))

    # --- Soil hydraulic diffs ---
    # Structural difference: hydraulic params present in one file but not the other
    hyd_only_in_1 = hyd_info1 is not None and hyd_info2 is None
    hyd_only_in_2 = hyd_info1 is None and hyd_info2 is not None
    hyd_structural_diff = hyd_only_in_1 or hyd_only_in_2

    hyd_value_diffs = []
    for _hname, _hv1, _hv2, _hunits in summary_hyd_entries:
        _v1 = float(_hv1) if np.isfinite(_hv1) else 0.0
        _v2 = float(_hv2) if np.isfinite(_hv2) else 0.0
        if abs(_v2 - _v1) > 1e-10:
            hyd_value_diffs.append((_hname, _v1, _v2, abs(_v2 - _v1)))

    # Combined list for top-differences table (sorted by magnitude later)
    all_diffs = (scalar_diffs + soil_texture_diffs + hyd_value_diffs
                 + fert_diffs + glc_diffs)

    # --- Category summary ---
    land_changes = np.array(land_vals2) - np.array(land_vals1)
    pft_diffs = pct_nat_pft2 - pct_nat_pft1

    n_hyd_total = len(summary_hyd_entries)
    n_soil_texture_total = 3 * n_soil_lev
    # If structural diff, count all hyd entries as changed (they are categorically different)
    n_hyd_changed = n_hyd_total if hyd_structural_diff else len(hyd_value_diffs)

    cat_names = ['Scalar\nparams', 'Land\ncover', 'PFTs', 'Soil\ntexture']
    cat_changed = [
        len(scalar_diffs),
        int(np.sum(np.abs(land_changes) > 0.01)),
        int(np.sum(np.abs(pft_diffs) > 0.1)),
        len(soil_texture_diffs),
    ]
    cat_total = [
        len(summary_vars) + n_extra_scalar_total,
        len(land_labels),
        len(pft_diffs),
        n_soil_texture_total,
    ]
    # Only include hydraulics category when at least one file has them
    if n_hyd_total > 0 or hyd_structural_diff:
        cat_names.append('Soil\nhydraulics')
        cat_changed.append(n_hyd_changed)
        cat_total.append(max(n_hyd_total, 1))  # avoid zero-width bar
    if n_fert_total > 0:
        cat_names.append('Fertilizer\n(CFTs)')
        cat_changed.append(len(fert_diffs))
        cat_total.append(n_fert_total)
    if n_glc_total > 0:
        cat_names.append('Glacier\nclasses')
        cat_changed.append(len(glc_diffs))
        cat_total.append(n_glc_total)

    fig = plt.figure(figsize=(16, 16))

    # Category breakdown bar chart (replaces the old approximate pie chart)
    ax1 = fig.add_subplot(3, 2, 1)
    y = np.arange(len(cat_names))
    unchanged_counts = [max(0, t - c) for t, c in zip(cat_total, cat_changed)]
    ax1.barh(y, unchanged_counts, color='#48bb78', label='Unchanged', edgecolor='#2d3748')
    ax1.barh(y, cat_changed, left=unchanged_counts, color='#e53e3e', label='Changed',
             edgecolor='#2d3748')
    # Flag hydraulic structural difference prominently
    if hyd_structural_diff and 'Soil\nhydraulics' in cat_names:
        missing_lbl = label2 if hyd_only_in_1 else label1
        hyd_idx = cat_names.index('Soil\nhydraulics')
        ax1.annotate(
            f'\u26a0 absent in {missing_lbl}',
            xy=(cat_total[hyd_idx], hyd_idx),
            xytext=(cat_total[hyd_idx] + 0.5, hyd_idx),
            fontsize=8, color='#c05621', fontweight='bold', va='center',
        )
    ax1.set_yticks(y)
    ax1.set_yticklabels(cat_names, fontsize=9)
    ax1.set_xlabel('Number of parameters / layers')
    ax1.set_title('Parameter Changes by Category', fontsize=12, fontweight='bold')
    ax1.legend(loc='lower right', fontsize=8)
    ax1.grid(axis='x', alpha=0.3)

    # Top differences table
    ax2 = fig.add_subplot(3, 2, 2)
    ax2.axis('off')
    if all_diffs:
        sorted_diffs = sorted(all_diffs, key=lambda x: x[3], reverse=True)[:10]
        top_diff_data = [(name, v1, v2, 'various') for name, v1, v2, _ in sorted_diffs]
        create_comparison_table(ax2, top_diff_data,
                                'Top Differences (domain mean)' if is_regional else 'Top 10 Differences',
                                label1, label2)
    else:
        ax2.text(0.5, 0.5, 'No significant differences found',
                 ha='center', va='center', fontsize=14)

    # Land cover change summary
    ax3 = fig.add_subplot(3, 2, 3)
    colors = [get_change_color(d, 0.01) for d in land_changes]
    ax3.barh(land_labels, land_changes, color=colors, edgecolor='#2d3748')
    ax3.axvline(x=0, color='black', linestyle='-', linewidth=0.5)
    ax3.set_xlabel('Change in Coverage (%)' + (' [domain mean]' if is_regional else ''))
    ax3.set_title('Land Cover Changes Summary', fontsize=12, fontweight='bold')
    ax3.grid(axis='x', alpha=0.3)

    # PFT change summary
    ax4 = fig.add_subplot(3, 2, 4)
    significant_pft_changes = [(NATPFT_NAMES.get(i, f'PFT {i}')[:20], pft_diffs[i])
                               for i in range(len(pft_diffs)) if abs(pft_diffs[i]) > 0.1]
    if significant_pft_changes:
        lbls, values = zip(*significant_pft_changes)
        colors = [get_change_color(v, 0.1) for v in values]
        ax4.barh(range(len(lbls)), values, color=colors, edgecolor='#2d3748')
        ax4.set_yticks(range(len(lbls)))
        ax4.set_yticklabels(lbls, fontsize=9)
        ax4.axvline(x=0, color='black', linestyle='-', linewidth=0.5)
        ax4.set_xlabel('Change in PFT Coverage (%)' + (' [domain mean]' if is_regional else ''))
        ax4.set_title('Significant PFT Changes', fontsize=12, fontweight='bold')
        ax4.grid(axis='x', alpha=0.3)
    else:
        ax4.text(0.5, 0.5, 'No significant PFT changes',
                 ha='center', va='center', fontsize=14)
        ax4.axis('off')

    # Fertilizer change summary
    ax5 = fig.add_subplot(3, 2, 5)
    fert_changes = (np.array([fert2[c] - fert1[c] for c in fert_active])
                    if fert_active else np.array([]))
    if fert_changes.size and np.any(np.abs(fert_changes) > 0.001):
        order = np.argsort(np.abs(fert_changes))[::-1][:15]
        fert_lbls = [
            CFT_NAMES.get(int(cft_indices[fert_active[i]]),
                          f'CFT {cft_indices[fert_active[i]]}')[:22]
            for i in order
        ]
        fert_vals = fert_changes[order]
        colors = [get_change_color(v, 0.01) for v in fert_vals]
        ax5.barh(range(len(fert_vals)), fert_vals, color=colors, edgecolor='#2d3748')
        ax5.set_yticks(range(len(fert_vals)))
        ax5.set_yticklabels(fert_lbls, fontsize=8)
        ax5.axvline(x=0, color='black', linestyle='-', linewidth=0.5)
        ax5.set_xlabel('Change in N Fertilizer [gN/m\u00b2/yr]')
        ax5.set_title('Nitrogen Fertilizer Changes by CFT', fontsize=12, fontweight='bold')
        ax5.grid(axis='x', alpha=0.3)
    else:
        ax5.text(0.5, 0.5, 'No fertilizer differences', ha='center', va='center',
                 transform=ax5.transAxes, fontsize=12)
        ax5.axis('off')

    # Glacier class change summary
    ax6 = fig.add_subplot(3, 2, 6)
    glc_changes = (pct2[:n_glc_total] - pct1[:n_glc_total]
                   if n_glc_total else np.array([]))
    if glc_changes.size and np.any(np.abs(glc_changes) > 0.001):
        colors = [get_change_color(v, 0.01) for v in glc_changes]
        ax6.barh(range(len(glc_changes)), glc_changes, color=colors, edgecolor='#2d3748')
        ax6.set_yticks(range(len(glc_changes)))
        ax6.set_yticklabels(glc_labels[:n_glc_total], fontsize=8)
        ax6.axvline(x=0, color='black', linestyle='-', linewidth=0.5)
        ax6.set_xlabel('Change in Glacier Fraction [%]')
        ax6.set_title('Glacier Class Changes', fontsize=12, fontweight='bold')
        ax6.grid(axis='x', alpha=0.3)
    else:
        ax6.text(0.5, 0.5, 'No glacier-class differences', ha='center', va='center',
                 transform=ax6.transAxes, fontsize=12)
        ax6.axis('off')

    fig.suptitle('Summary of All Differences', fontsize=14, fontweight='bold')
    plt.tight_layout()
    pdf_path = os.path.join(pdf_dir, '09_summary.pdf')
    fig.savefig(pdf_path, bbox_inches='tight')
    section9_figures.append({
        'pdf_name': os.path.basename(pdf_path),
        'caption': 'Summary overview of all differences between the two surface data files.',
        'base64': fig_to_base64(fig)
    })
    plt.close(fig)

    figures_data.append({
        'id': 'summary',
        'title': 'Summary of Differences',
        'description': 'A comprehensive summary of all parameter differences for quick reference.',
        'figures': section9_figures
    })

    # Close NetCDF files
    nc1.close()
    nc2.close()

    # Generate HTML report
    print("Generating HTML report...")
    html_file = create_html_report(figures_data, args.file1, args.file2, label1, label2, output_dir, output_name)

    print(f"\nComparison complete!")
    print(f"PDF figures saved in: {pdf_dir}")
    print(f"HTML report saved as: {html_file}")

    return html_file


if __name__ == '__main__':
    main()
