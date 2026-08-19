import csv
from pathlib import Path

from wineroutes.ops.fl_importers import load_fl_importers


def test_load_filters_to_florida_wine_names(tmp_path: Path):
    src = tmp_path / "ttb.csv"
    src.write_text(
        "Permit_Number,Owner_Name,Operating_Name,Street,City,Prem_Zip,Prem_County,New_Permit_Flag\n"
        "FL-I-1,ALDAY WINES LLC,ALDAY WINES,1 MAIN,MIAMI,33101,MIAMI-DADE,0\n"
        "NY-I-1,SKURNIK WINES,SKURNIK,2 MAIN,NEW YORK,10001,NEW YORK,0\n"
        "FL-I-2,BACARDI USA INC,BACARDI,3 MAIN,MIAMI,33101,MIAMI-DADE,0\n"
        "FL-I-3,SOME VODKA CO,SOME VODKA,4 MAIN,TAMPA,33601,HILLSBOROUGH,0\n",
        encoding="utf-8",
    )
    rows = load_fl_importers(src, wine_only=True)
    names = {r["name"] for r in rows}
    assert "ALDAY WINES" in names
    assert "SKURNIK" not in names
    assert "BACARDI" not in names
    assert "SOME VODKA" not in names
