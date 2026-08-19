from wineroutes.ops.cleanup import (
    clear_low_evidence_fl_majors,
    sweep_junk_orphans,
    sweep_national_book_junk,
)


def test_sweep_deletes_junk_keeps_estates(conn):
    conn.execute(
        "INSERT INTO producers (producer_id, producer_name) VALUES (?,?)",
        ("p1", "This site is still under construction."),
    )
    conn.execute(
        "INSERT INTO producers (producer_id, producer_name) VALUES (?,?)",
        ("p2", "Domaine Tempier"),
    )
    conn.commit()
    result = sweep_junk_orphans(conn)
    names = [r[0] for r in conn.execute("SELECT producer_name FROM producers")]
    assert "This site is still under construction." not in names
    assert "Domaine Tempier" in names
    assert result["kept_real_orphans"] == 1


def test_clears_importer_default_sg_keeps_state_book(conn):
    conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)", ("p1", "Domaine A"))
    conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)", ("p2", "Domaine B"))
    conn.execute("INSERT INTO importers (importer_id, importer_name) VALUES (?,?)", ("i1", "Skurnik"))
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
        "confidence, source_name, needs_review) VALUES (?,?,?,?,?,?,?,0)",
        ("d1", "p1", "i1", "FL", "Southern Glazer's Wine & Spirits", "high", "skurnik"),
    )
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
        "confidence, source_name, needs_review) VALUES (?,?,?,?,?,?,?,0)",
        ("d2", "p2", "i1", "FL", "Southern Glazer's Wine & Spirits", "high", "sglazers_fl"),
    )
    conn.commit()
    result = clear_low_evidence_fl_majors(conn)
    a = conn.execute("SELECT distributor_name, needs_review FROM distributions WHERE dist_id='d1'").fetchone()
    b = conn.execute("SELECT distributor_name FROM distributions WHERE dist_id='d2'").fetchone()
    assert a["distributor_name"] is None
    assert a["needs_review"] == 1
    assert b["distributor_name"] == "Southern Glazer's Wine & Spirits"
    assert result["cleared"] == 1
    assert result["kept"] == 1


def test_keeps_fl_wheretobuy_sg(conn):
    conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)", ("p1", "Domaine C"))
    conn.execute("INSERT INTO importers (importer_id, importer_name) VALUES (?,?)", ("i1", "Wildman"))
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, "
        "confidence, source_name, notes, needs_review) VALUES (?,?,?,?,?,?,?,?,0)",
        (
            "d1",
            "p1",
            "i1",
            "FL",
            "Southern Glazer's Wine & Spirits",
            "high",
            "fl_wheretobuy",
            "fl_wheretobuy:Southern Glazer's Wine & Spirits",
        ),
    )
    conn.commit()
    result = clear_low_evidence_fl_majors(conn)
    row = conn.execute("SELECT distributor_name FROM distributions WHERE dist_id='d1'").fetchone()
    assert row["distributor_name"] == "Southern Glazer's Wine & Spirits"
    assert result["kept"] == 1
    assert result["cleared"] == 0


def test_sweep_national_book_filter_ui(conn):
    conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)", ("p1", "Burgundy (233) Apply Burgundy filter"))
    conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)", ("p2", "Domaine Tempier"))
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, state, source_name) VALUES (?,?,?,?)",
        ("d1", "p1", "FL", "national_book"),
    )
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, state, source_name) VALUES (?,?,?,?)",
        ("d2", "p2", "FL", "national_book"),
    )
    conn.commit()
    result = sweep_national_book_junk(conn)
    names = [r[0] for r in conn.execute("SELECT producer_name FROM producers")]
    assert "Burgundy (233) Apply Burgundy filter" not in names
    assert "Domaine Tempier" in names
    assert len(result["deleted"]) == 1
