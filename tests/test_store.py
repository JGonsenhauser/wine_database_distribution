from wineroutes.store.api import Candidate, write_candidates


def test_rejects_junk(conn):
    result = write_candidates(
        conn,
        [Candidate(producer_name="This site is still under construction.", state="FL")],
        source_id="test",
    )
    assert result.rejected == 1
    assert conn.execute("SELECT COUNT(*) FROM producers").fetchone()[0] == 0


def test_strips_suffix_and_dedupes(conn):
    result = write_candidates(
        conn,
        [
            Candidate(producer_name="Domaine Dupont S.A.R.L.", country="France", state="FL",
                      importer_name="Test Imp", distributor_name="ACE Wine and Spirits",
                      evidence_kind="portfolio_upload", allow_single_word=True),
            Candidate(producer_name="Domaine Dupont", country="France", state="FL",
                      importer_name="Test Imp", distributor_name="ACE Wine and Spirits",
                      evidence_kind="portfolio_upload"),
        ],
        source_id="test",
    )
    assert result.rejected == 0
    names = [r[0] for r in conn.execute("SELECT producer_name FROM producers")]
    assert names == ["Domaine Dupont"]


def test_importer_book_does_not_set_distributor(conn):
    write_candidates(
        conn,
        [Candidate(
            producer_name="Domaine Tempier",
            importer_name="Kermit Lynch",
            state="FL",
            distributor_name="Southern Glazer's Wine & Spirits",
            evidence_kind="importer_book",
        )],
        source_id="kermit",
    )
    row = conn.execute("SELECT distributor_name, importer_id FROM distributions").fetchone()
    assert row["distributor_name"] is None
    assert row["importer_id"] is not None


def test_portfolio_upload_sets_fl_distributor(conn):
    write_candidates(
        conn,
        [Candidate(
            producer_name="Domaine Tempier",
            state="FL",
            distributor_name="ACE Wine and Spirits",
            evidence_kind="portfolio_upload",
            confidence="high",
        )],
        source_id="upload",
    )
    row = conn.execute("SELECT distributor_name, state FROM distributions").fetchone()
    assert row["distributor_name"] == "ACE Wine and Spirits"
    assert row["state"] == "FL"


def test_write_uses_canonical_region_label(conn):
    write_candidates(
        conn,
        [
            Candidate(producer_name="Domaine Alias", country="France", region="Loire", state="FL"),
            Candidate(producer_name="Domaine Chablis", country="France", region="Chablis", state="FL"),
        ],
        source_id="test",
    )
    regions = {
        r[0]: r[1]
        for r in conn.execute("SELECT producer_name, producer_region FROM producers")
    }
    assert regions["Domaine Alias"] == "Loire Valley"
    assert regions["Domaine Chablis"] == "Chablis"
