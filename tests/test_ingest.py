import pandas as pd

from u600.ingest.readers import read_dcs_file, read_lab_xlsx, read_parquet_file
from u600.ingest.scanner import scan_folder
from u600.jalali import format_jalali, jalali_to_datetime


def test_jalali_conversion():
    dt = jalali_to_datetime(1403, 1, 1)
    assert dt.year == 2024 and dt.month == 3
    assert format_jalali(pd.Timestamp("2024-03-20")) == "1403/01/01"


def test_scan_finds_all_kinds(data_root):
    records = scan_folder(data_root)
    kinds = {r.kind for r in records}
    assert {"dcs_xls", "parquet", "equipment_xlsx", "lab_xlsx", "knowledge"} <= kinds


def test_read_dcs_xlsx(data_root):
    df = read_dcs_file(data_root / "DCS/OSS1/W01_LOG600/D20240101.xlsx",
                       tag="LOG600", source="OSS1")
    assert set(df.columns) == {"timestamp", "tag", "value", "quality", "section"}
    assert (df["tag"] == "LOG600").all()
    assert len(df) == 48


def test_read_dcs_html_export(data_root):
    df = read_dcs_file(data_root / "DCS/OSS1/W01_LOG600/S20240102.xls",
                       tag="LOG600", source="OSS1")
    assert len(df) == 10


def test_read_energy_parquet(data_root):
    df = read_parquet_file(data_root / "PARQUET/energy_data_2024-2025.parquet")
    assert set(df["tag"].unique()) == {"ENERGY|TOTAL", "ENERGY|STEAM"}
    assert df["section"].eq("ENERGY").all()


def test_read_lab_jalali(data_root):
    df = read_lab_xlsx(data_root / "LAB-1401-1405/U600-1403-01-03.xlsx")
    assert df["tag"].str.startswith("LAB|").all()
    assert df["timestamp"].dt.year.eq(2024).all()
