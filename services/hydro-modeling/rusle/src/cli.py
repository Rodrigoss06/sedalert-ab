"""SedAlert-AB · RUSLE CLI.

Uso:
    # Demo con datos sintéticos (sin datos reales ni MinIO)
    python -m src.cli ls-factor --synthetic
    python -m src.cli rusle --synthetic

    # Con DEM en MinIO
    python -m src.cli ls-factor --dem-key dem/alos_sumbay_utm.tif
    python -m src.cli rusle --dem-key dem/alos_sumbay_utm.tif

    # Dry-run (genera localmente, no sube a MinIO)
    python -m src.cli rusle --synthetic --dry-run
"""

from __future__ import annotations

import argparse
import datetime
import logging
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform_bounds

from .compute_erosion import (
    classify_erosion,
    compute_rusle,
    erosion_class_to_png,
    erosion_stats,
)
from .factors.c_factor import make_synthetic_c
from .factors.k_factor import make_synthetic_k
from .factors.ls_factor import (
    calculate_ls_factor,
    ls_to_png,
    make_synthetic_dem,
    read_dem,
    write_ls_geotiff,
)
from .factors.p_factor import make_synthetic_p
from .factors.r_factor import make_synthetic_r
from .io.minio_io import (
    download_file,
    object_exists,
    upload_bytes,
    upload_file,
    upload_json,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [rusle-cli] %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

BUCKET = "rasters"


def _geo_bounds(dem_path: str, crs_src) -> dict:
    with rasterio.open(dem_path) as src:
        bounds = src.bounds
        if crs_src and not crs_src.is_geographic:
            b = transform_bounds(crs_src, "EPSG:4326", *bounds)
        else:
            b = bounds
    return {"west": b[0], "south": b[1], "east": b[2], "north": b[3]}


def cmd_ls_factor(args: argparse.Namespace) -> None:
    output_layer = args.output

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        dem_path = tmp / "dem.tif"

        # ── Obtener DEM ───────────────────────────────────────────────────────
        if args.synthetic:
            log.info("Generando DEM sintético Andino (demo mode)...")
            dem_arr, profile, transform = make_synthetic_dem(
                rows=120, cols=120, cell_size=12.5
            )
            write_ls_geotiff(dem_arr, profile, dem_path)
            dem_key = "synthetic"

        elif args.dem_local:
            dem_path = Path(args.dem_local)
            dem_key = args.dem_local
            log.info("Usando DEM local: %s", dem_path)

        else:
            dem_key = args.dem_key
            if not object_exists(BUCKET, dem_key):
                log.error("DEM no encontrado en MinIO: %s/%s", BUCKET, dem_key)
                sys.exit(1)
            download_file(BUCKET, dem_key, dem_path)

        # ── Leer DEM ─────────────────────────────────────────────────────────
        dem, profile, _ = read_dem(dem_path)
        cell_size = abs(profile["transform"][0])
        nodata = profile.get("nodata") or -9999.0

        log.info(
            "DEM: %dx%d px · cell=%.1fm · elev [%.0f–%.0f m]",
            profile["width"], profile["height"], cell_size,
            np.nanmin(np.where(dem == nodata, np.nan, dem)),
            np.nanmax(np.where(dem == nodata, np.nan, dem)),
        )

        # ── Calcular LS ───────────────────────────────────────────────────────
        log.info("Calculando factor LS...")
        ls = calculate_ls_factor(dem.astype(float), cell_size=cell_size, nodata=nodata)

        valid = ls[~np.isnan(ls)]
        log.info(
            "LS: min=%.2f | mean=%.2f | p95=%.2f | max=%.2f",
            valid.min(), valid.mean(), np.percentile(valid, 95), valid.max(),
        )

        # ── Guardar outputs ───────────────────────────────────────────────────
        ls_tif = tmp / f"{output_layer}.tif"
        write_ls_geotiff(ls, profile, ls_tif)

        png_path = tmp / "preview.png"
        ls_to_png(ls, png_path)

        bounds = _geo_bounds(str(dem_path), rasterio.open(str(dem_path)).crs)

        metadata = {
            "layer": output_layer,
            "description": "Factor LS (Longitud-Pendiente) — RUSLE",
            "bounds": bounds,
            "stats": {
                "min":  float(valid.min()),
                "mean": float(valid.mean()),
                "p95":  float(np.percentile(valid, 95)),
                "max":  float(valid.max()),
            },
            "source_dem": dem_key,
            "cell_size_m": float(cell_size),
            "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
            "rusle_refs": [
                "Renard et al. (1997) USDA Handbook 703",
                "McCool et al. (1987, 1989)",
            ],
        }

        # ── Subir a MinIO (o dry-run) ─────────────────────────────────────────
        if args.dry_run:
            log.info("Dry-run — archivos generados en %s", tmpdir)
            import json
            log.info("Metadata: %s", json.dumps(metadata, indent=2))
            return

        log.info("Subiendo a MinIO [bucket=%s, layer=%s]...", BUCKET, output_layer)
        upload_file(ls_tif, BUCKET, f"{output_layer}/{output_layer}.tif")
        upload_file(png_path, BUCKET, f"{output_layer}/preview.png")
        upload_json(metadata, BUCKET, f"{output_layer}/metadata.json")
        log.info("✓ Factor LS disponible en MinIO.")


def cmd_rusle(args: argparse.Namespace) -> None:
    """Pipeline completo RUSLE: A = R × K × LS × C × P."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        dem_path = tmp / "dem.tif"

        # ── Obtener DEM ───────────────────────────────────────────────────────
        if args.synthetic:
            rows, cols, cell_size = 120, 120, 12.5
            log.info("Generando factores RUSLE sintéticos (%dx%d px)...", rows, cols)
            dem_arr, profile, _ = make_synthetic_dem(rows, cols, cell_size=cell_size)
            write_ls_geotiff(dem_arr, profile, dem_path)
            dem_key = "synthetic"
        elif args.dem_local:
            dem_path = Path(args.dem_local)
            dem_key = args.dem_local
            dem_arr, profile, _ = read_dem(dem_path)
            cell_size = abs(profile["transform"][0])
            rows, cols = profile["height"], profile["width"]
        else:
            dem_key = args.dem_key
            if not object_exists(BUCKET, dem_key):
                log.error("DEM no encontrado en MinIO: %s/%s", BUCKET, dem_key)
                sys.exit(1)
            download_file(BUCKET, dem_key, dem_path)
            dem_arr, profile, _ = read_dem(dem_path)
            cell_size = abs(profile["transform"][0])
            rows, cols = profile["height"], profile["width"]

        nodata = profile.get("nodata") or -9999.0

        # ── Calcular los 5 factores ───────────────────────────────────────────
        log.info("Factor LS...")
        ls = calculate_ls_factor(dem_arr.astype(float), cell_size=cell_size, nodata=nodata)
        ls_f32 = np.where(np.isnan(ls), 0.0, ls).astype(np.float32)

        log.info("Factor R (sintético)...")
        R = make_synthetic_r(rows, cols)

        log.info("Factor K (sintético)...")
        K = make_synthetic_k(rows, cols)

        log.info("Factor C (NDVI sintético, RN-16)...")
        C = make_synthetic_c(rows, cols)

        log.info("Factor P (placeholder = 1.0)...")
        P = make_synthetic_p(rows, cols)

        # ── RUSLE A = R × K × LS × C × P ────────────────────────────────────
        log.info("Calculando A = R × K × LS × C × P...")
        A = compute_rusle(R, K, ls_f32, C, P)
        cls = classify_erosion(A)

        valid = A[~np.isnan(A)]
        log.info(
            "Erosión A: mean=%.1f | p50=%.1f | p90=%.1f | max=%.1f t/ha/año",
            np.nanmean(valid), np.nanpercentile(valid, 50),
            np.nanpercentile(valid, 90), np.nanmax(valid),
        )

        stats = erosion_stats(A, cls)
        for ec_name, ec_data in stats["classes"].items():
            log.info("  %s → %.1f%% del área", ec_name, ec_data["pct_area"])

        # ── Guardar outputs locales ───────────────────────────────────────────
        erosion_tif = tmp / "erosion.tif"
        write_ls_geotiff(A, profile, erosion_tif)  # reutiliza perfil del DEM

        png_path = tmp / "preview.png"
        erosion_class_to_png(cls, png_path)

        bounds = _geo_bounds(str(dem_path), rasterio.open(str(dem_path)).crs)

        import json
        metadata = {
            "layer": "erosion_rusle",
            "description": "Erosión RUSLE A = R×K×LS×C×P (t/ha/año) — Clasificación RN-08",
            "bounds": bounds,
            "stats": stats,
            "source_dem": dem_key,
            "cell_size_m": float(cell_size),
            "generated_at": datetime.datetime.utcnow().isoformat() + "Z",
            "rusle_refs": [
                "Wischmeier & Smith (1978) USDA Handbook 537",
                "Renard et al. (1997) USDA Handbook 703",
                "Van der Knijff et al. (2000) — C factor",
                "Williams (1995) EPIC — K factor",
            ],
            "rn08_thresholds": {"leve": 10, "moderada": 50, "severa": 200},
            "disclaimer": (
                "Mapa generado con factores sintéticos (demo). "
                "Para uso operativo reemplazar R con datos SENAMHI, "
                "K con SoilGrids y C con NDVI Sentinel-2 (RN-16)."
            ),
        }

        if args.dry_run:
            log.info("Dry-run — archivos generados en %s", tmpdir)
            log.info("Metadata:\n%s", json.dumps(metadata, indent=2, ensure_ascii=False))
            return

        # ── Subir a MinIO ─────────────────────────────────────────────────────
        layer = "erosion_rusle"
        log.info("Subiendo a MinIO [layer=%s]...", layer)
        upload_file(erosion_tif, BUCKET, f"{layer}/{layer}.tif")
        upload_file(png_path,    BUCKET, f"{layer}/preview.png")
        upload_json(metadata,    BUCKET, f"{layer}/metadata.json")
        log.info("✓ Erosión RUSLE disponible en MinIO — layer: %s", layer)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="SedAlert-AB · RUSLE processing CLI"
    )
    sub = parser.add_subparsers(title="commands", dest="command")

    # ── ls-factor ─────────────────────────────────────────────────────────────
    p_ls = sub.add_parser("ls-factor", help="Calcular factor LS desde DEM")
    src_ls = p_ls.add_mutually_exclusive_group()
    src_ls.add_argument("--dem-key", default="dem/alos_sumbay_utm.tif",
                        help="Key del DEM en MinIO bucket rasters/")
    src_ls.add_argument("--dem-local", metavar="PATH",
                        help="Ruta local al DEM (omite MinIO download)")
    src_ls.add_argument("--synthetic", action="store_true",
                        help="Usar DEM sintético Andino (demo/CI)")
    p_ls.add_argument("--output", default="ls_factor",
                      help="Nombre del layer de salida (default: ls_factor)")
    p_ls.add_argument("--dry-run", action="store_true",
                      help="No subir a MinIO, solo mostrar metadata")
    p_ls.set_defaults(func=cmd_ls_factor)

    # ── rusle (pipeline completo) ─────────────────────────────────────────────
    p_r = sub.add_parser("rusle", help="RUSLE completo A=R×K×LS×C×P + clasificación RN-08")
    src_r = p_r.add_mutually_exclusive_group()
    src_r.add_argument("--dem-key", default="dem/alos_sumbay_utm.tif",
                       help="Key del DEM en MinIO bucket rasters/")
    src_r.add_argument("--dem-local", metavar="PATH",
                       help="Ruta local al DEM (omite MinIO download)")
    src_r.add_argument("--synthetic", action="store_true",
                       help="Usar DEM sintético + factores sintéticos (demo/CI)")
    p_r.add_argument("--dry-run", action="store_true",
                     help="No subir a MinIO, solo calcular y loggear")
    p_r.set_defaults(func=cmd_rusle)

    args = parser.parse_args()
    if not hasattr(args, "func"):
        parser.print_help()
        sys.exit(0)
    args.func(args)


if __name__ == "__main__":
    main()
