"""Pruebas de las partes del script de descarga que no necesitan navegador."""

from datetime import date

import pytest

from scripts.descargar_portales import METRO, date_range, output_path

TODAY = date(2026, 10, 20)


def test_default_range_is_today():
    assert date_range(today=TODAY) == (TODAY, TODAY)


def test_last_n_days_includes_today():
    assert date_range(dias=7, today=TODAY) == (date(2026, 10, 14), TODAY)


def test_explicit_range_across_months():
    assert date_range("2026-09-15", "2026-10-20", today=TODAY) == (date(2026, 9, 15), TODAY)


@pytest.mark.parametrize("desde, hasta", [("2026-10-21", None), ("2026-10-10", "2026-10-01"), (None, "2026-11-01")])
def test_invalid_ranges(desde, hasta):
    with pytest.raises(ValueError):
        date_range(desde, hasta, today=TODAY)


def test_output_path_names_file_by_dates(tmp_path):
    assert output_path(METRO, TODAY, TODAY, "contactos_recibidos.xlsx", tmp_path).name == "metrocuadrado_2026-10-20.xlsx"
    name = output_path(METRO, date(2026, 10, 1), TODAY, "reporte.XLS", tmp_path).name
    assert name == "metrocuadrado_2026-10-01_a_2026-10-20.xls"
    assert output_path(METRO, TODAY, TODAY, "", tmp_path).suffix == ".xlsx"
