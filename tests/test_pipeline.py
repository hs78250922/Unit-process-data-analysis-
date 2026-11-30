from u600.config import STANDARD_SCHEMA
from u600.equipment import build_log_sheet, build_registry, unit_boundary
from u600.ingest.pipeline import refresh_folder


def test_store_schema_and_rows(store):
    df = store.query("SELECT * FROM process_data LIMIT 5")
    assert list(df.columns[:5]) == list(STANDARD_SCHEMA)
    assert len(store.tags()) >= 2


def test_equipment_registry(store):
    reg = build_registry(store.tags())
    assert not reg.empty
    assert "C-6001" in reg["equipment"].values
    c6 = reg[reg["equipment"] == "C-6001"].iloc[0]
    assert c6["family"] == "compressor"
    bnd = unit_boundary(reg)
    assert bnd["boundary_tags"]


def test_log_sheet(store):
    long = store.query("SELECT timestamp, tag, value, quality, section FROM process_data")
    sheet = build_log_sheet(long, "C-6001", freq="1D")
    assert not sheet.empty
    assert {"period", "tag", "n", "v_mean"}.issubset(sheet.columns)


def test_refresh_is_incremental(data_root, store):
    first = refresh_folder(data_root, store,
                           state_path=data_root / ".state.json",
                           log=lambda *_: None)
    assert first["files_seen"] > 0
    second = refresh_folder(data_root, store,
                            state_path=data_root / ".state.json",
                            log=lambda *_: None)
    assert second["files_seen"] == 0
