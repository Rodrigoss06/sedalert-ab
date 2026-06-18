"""SedAlert-AB · SWAT+ CLI.

Comandos:
  generate-synthetic   → Genera outputs SWAT+ sintéticos (demo/CI sin binario real)
  run                  → Ejecuta el binario SWAT+ en el directorio del proyecto
  parse                → Parsea outputs existentes y muestra estadísticas
  import-db            → Parsea outputs e inserta en PostgreSQL/TimescaleDB

Uso rápido (demo):
  python -m src.cli generate-synthetic --start 2021-01-01 --end 2023-12-31
  python -m src.cli import-db --output-dir /data/outputs --run-name "demo_2021-2023" --synthetic

Uso con proyecto real:
  python -m src.cli run --project-dir /data/swat_project
  python -m src.cli import-db --output-dir /data/swat_project/Scenarios/Default/TxtInOut
"""

from __future__ import annotations

import subprocess
import sys
from datetime import date
from pathlib import Path

import click

from .parser import merge_outputs, parse_swat_output, records_to_dataframe
from .synthetic import generate_synthetic_outputs


@click.group()
def cli():
    """SedAlert-AB · SWAT+ processing pipeline."""


# ── generate-synthetic ────────────────────────────────────────────────────────

@cli.command("generate-synthetic")
@click.option("--start",       default="2021-01-01", show_default=True,
              help="Inicio del período de simulación (YYYY-MM-DD)")
@click.option("--end",         default="2023-12-31", show_default=True,
              help="Fin del período de simulación (YYYY-MM-DD)")
@click.option("--output-dir",  default="/data/outputs", show_default=True,
              help="Directorio donde se escriben los archivos SWAT+ sintéticos")
@click.option("--seed",        default=42, show_default=True, type=int,
              help="Semilla aleatoria para reproducibilidad")
def generate_synthetic(start: str, end: str, output_dir: str, seed: int):
    """
    Genera archivos SWAT+ sintéticos (basin_sd_day.txt, channel_sd_day.txt,
    basin_wb_day.txt) para la cuenca alta del Chili / subcuenca Sumbay.

    Los datos siguen la estacionalidad andina real y el rango de valores
    reportado por Daneshvar et al. (2021) para El Frayle.
    No requiere el binario SWAT+ instalado.
    """
    start_d = date.fromisoformat(start)
    end_d   = date.fromisoformat(end)
    n_days  = (end_d - start_d).days + 1

    click.echo(f"Generando {n_days} días × 5 subcuencas → {output_dir}")

    paths = generate_synthetic_outputs(start_d, end_d, Path(output_dir), seed=seed)

    for key, p in paths.items():
        n_lines = sum(1 for _ in open(p)) - 2  # descontar headers
        click.echo(f"  ✓ {p.name} ({n_lines:,} registros)")

    click.echo(f"\nOutputs listos en: {output_dir}")
    click.echo("Siguiente paso: python -m src.cli import-db --output-dir <dir>")


# ── run ───────────────────────────────────────────────────────────────────────

@cli.command("run")
@click.option("--project-dir", required=True,
              help="Directorio raíz del proyecto SWAT+ (contiene file.cio)")
@click.option("--binary",      default="swatplus", show_default=True,
              help="Nombre o ruta del binario SWAT+")
@click.option("--timeout",     default=3600, show_default=True, type=int,
              help="Timeout en segundos para la ejecución del modelo")
def run_swat(project_dir: str, binary: str, timeout: int):
    """
    Ejecuta el binario SWAT+ en el directorio del proyecto.

    El directorio debe tener la estructura estándar:
      project_dir/
        file.cio      ← archivo maestro de control
        time.sim      ← período de simulación
        print.prt     ← opciones de output
        *.dat         ← archivos de parámetros

    Ver docs/methodology/swat-calibration.md para la configuración manual.
    """
    proj = Path(project_dir)
    cio_file = proj / "file.cio"

    if not cio_file.exists():
        click.echo(
            f"Error: no se encontró file.cio en {proj}\n"
            "Configure el proyecto SWAT+ manualmente (ver docs/methodology/swat-calibration.md)",
            err=True,
        )
        sys.exit(1)

    click.echo(f"Ejecutando SWAT+ en: {proj}")
    click.echo(f"Binario: {binary}")

    try:
        result = subprocess.run(
            [binary],
            cwd=str(proj),
            capture_output=False,
            timeout=timeout,
            check=True,
        )
        click.echo("✓ SWAT+ completó la simulación sin errores.")
    except FileNotFoundError:
        click.echo(
            f"Error: binario '{binary}' no encontrado.\n"
            "Compila SWAT+ desde source o coloca el binario en /usr/local/bin/swatplus.\n"
            "Ver: https://github.com/swat-model/swatplus",
            err=True,
        )
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        click.echo(f"Error SWAT+ (código {e.returncode}). Revisa los logs del modelo.", err=True)
        sys.exit(1)
    except subprocess.TimeoutExpired:
        click.echo(f"Timeout ({timeout}s). Incrementa --timeout si la cuenca es grande.", err=True)
        sys.exit(1)


# ── parse ─────────────────────────────────────────────────────────────────────

@cli.command("parse")
@click.option("--output-dir", required=True,
              help="Directorio con los archivos de output SWAT+")
@click.option("--verbose", is_flag=True, default=False)
def parse_cmd(output_dir: str, verbose: bool):
    """
    Parsea los archivos SWAT+ y muestra estadísticas sin importar a la DB.
    Útil para verificar que el parser lee correctamente los outputs.
    """
    d = Path(output_dir)
    records_all = []

    for fname, label in [
        ("basin_sd_day.txt",   "basin_sd"),
        ("channel_sd_day.txt", "channel_sd"),
        ("basin_wb_day.txt",   "basin_wb"),
    ]:
        p = d / fname
        if not p.exists():
            click.echo(f"  (no encontrado) {fname}")
            continue
        recs = parse_swat_output(p)
        click.echo(f"  ✓ {fname}: {len(recs):,} registros")
        records_all.extend(recs)

    if not records_all:
        click.echo("No se encontraron outputs. ¿Corriste generate-synthetic o run?", err=True)
        sys.exit(1)

    if verbose:
        df = records_to_dataframe(records_all[:20])
        click.echo("\nPrimeros 20 registros:")
        click.echo(df.to_string())

    gids = sorted({r.gis_id for r in records_all})
    click.echo(f"\nSubcuencas: {gids}")
    click.echo(f"Período: {min(r.fecha for r in records_all)} → {max(r.fecha for r in records_all)}")

    q_vals   = [r.q_simulado  for r in records_all if r.q_simulado  > 0]
    sed_vals = [r.sed_simulado for r in records_all if r.sed_simulado > 0]

    if q_vals:
        click.echo(f"Q simulado (m³/s): min={min(q_vals):.3f} mean={sum(q_vals)/len(q_vals):.3f} max={max(q_vals):.3f}")
    if sed_vals:
        click.echo(f"Sed simulado (t/ha): min={min(sed_vals):.4f} mean={sum(sed_vals)/len(sed_vals):.4f} max={max(sed_vals):.4f}")


# ── import-db ─────────────────────────────────────────────────────────────────

@cli.command("import-db")
@click.option("--output-dir", required=True,
              help="Directorio con los archivos de output SWAT+")
@click.option("--run-name",   required=True,
              help="Nombre identificador del run (ej. 'demo_2021-2023')")
@click.option("--synthetic",  is_flag=True, default=False,
              help="Marcar el run como sintético en la DB")
@click.option("--project",    default="chili-upper", show_default=True,
              help="Proyecto SWAT+ (debe tener subcuencas registradas en swat_subbasins)")
@click.option("--start",      default=None,
              help="Fecha inicio para filtrar registros (YYYY-MM-DD)")
@click.option("--end",        default=None,
              help="Fecha fin para filtrar registros (YYYY-MM-DD)")
@click.option("--dsn",        default=None, envvar="DATABASE_URL",
              help="PostgreSQL DSN (default: env DATABASE_URL)")
def import_db(
    output_dir: str, run_name: str, synthetic: bool,
    project: str, start: str | None, end: str | None, dsn: str | None,
):
    """
    Parsea outputs SWAT+ e inserta en PostgreSQL/TimescaleDB (tabla swat_outputs).

    Crea automáticamente un registro en swat_runs y resuelve los subbasin_id
    por gis_id desde la tabla swat_subbasins.
    """
    from .db import create_run, import_records, mark_run_complete

    d = Path(output_dir)
    click.echo(f"Leyendo outputs desde: {d}")

    # Parsear los 3 archivos disponibles
    basin_sd = channel_sd = basin_wb = None
    for fname, key in [
        ("basin_sd_day.txt",   "basin_sd"),
        ("channel_sd_day.txt", "channel_sd"),
        ("basin_wb_day.txt",   "basin_wb"),
    ]:
        p = d / fname
        if p.exists():
            recs = parse_swat_output(p)
            click.echo(f"  ✓ {fname}: {len(recs):,} registros")
            if key == "basin_sd":   basin_sd   = recs
            if key == "channel_sd": channel_sd = recs
            if key == "basin_wb":   basin_wb   = recs
        else:
            click.echo(f"  (no encontrado) {fname}")

    if not basin_sd:
        click.echo("Error: basin_sd_day.txt es obligatorio.", err=True)
        sys.exit(1)

    records = merge_outputs(basin_sd, channel_sd, basin_wb)

    # Filtrar por fechas si se proporcionaron
    if start:
        start_d = date.fromisoformat(start)
        records = [r for r in records if r.fecha >= start_d]
    if end:
        end_d = date.fromisoformat(end)
        records = [r for r in records if r.fecha <= end_d]

    if not records:
        click.echo("No hay registros para importar después de aplicar filtros.", err=True)
        sys.exit(1)

    dates = [r.fecha for r in records]
    period_start, period_end = min(dates), max(dates)

    click.echo(f"\nCreando run '{run_name}' ({period_start} → {period_end}) ...")
    run_id = create_run(
        run_name=run_name,
        period_start=period_start,
        period_end=period_end,
        project_path=str(d),
        is_synthetic=synthetic,
        notes=f"Importado desde {d.name}",
        dsn=dsn,
    )
    click.echo(f"  run_id: {run_id}")

    click.echo(f"Importando {len(records):,} registros en swat_outputs ...")
    n = import_records(records, run_id=run_id, project=project, dsn=dsn)

    mark_run_complete(run_id, dsn=dsn)
    click.echo(f"✓ Importados {n:,} registros. Run completado.")
    click.echo(f"\nVer en el dashboard: pestaña SWAT → run_id = {run_id}")


def main():
    cli()


if __name__ == "__main__":
    main()
