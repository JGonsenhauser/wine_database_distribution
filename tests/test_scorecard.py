import uuid

from wineroutes.ops.scorecard import compute_scorecard


def _pid():
    return str(uuid.uuid4())


def test_empty_db(conn):
    s = compute_scorecard(conn)
    assert s["total"] == 0
    assert s["fl_named"] == 0
    assert s["score"] == 0.0


def test_fl_route_vs_dual_state_row(conn):
    p1, p2, p3 = _pid(), _pid(), _pid()
    imp = _pid()
    conn.execute("INSERT INTO importers (importer_id, importer_name) VALUES (?,?)", (imp, "Test Imp"))
    conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)", (p1, "Domaine Alpha"))
    conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)", (p2, "Domaine Beta"))
    conn.execute("INSERT INTO producers (producer_id, producer_name) VALUES (?,?)", (p3, "Domaine Gamma"))
    # p1: complete FL+NY named
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, needs_review) "
        "VALUES (?,?,?,?,?,?,0)",
        (_pid(), p1, imp, "FL", "ACE Wine and Spirits", "high"),
    )
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, needs_review) "
        "VALUES (?,?,?,?,?,?,0)",
        (_pid(), p1, imp, "NY", "Bowler Wine", "high"),
    )
    # p2: FL row exists but distributor is null — legacy coverage would count this
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, needs_review) "
        "VALUES (?,?,?,?,NULL,'medium',1)",
        (_pid(), p2, imp, "FL"),
    )
    conn.execute(
        "INSERT INTO distributions (dist_id, producer_id, importer_id, state, distributor_name, confidence, needs_review) "
        "VALUES (?,?,?,?,NULL,'medium',1)",
        (_pid(), p2, imp, "NY"),
    )
    # p3: no rows
    s = compute_scorecard(conn)
    assert s["total"] == 3
    assert s["dual_state_rows"] == 2
    assert s["fl_named"] == 1
    assert s["fl_route"] == 1
    assert s["fl_high_conf"] == 1
    assert s["route_complete"] == 1
    assert s["queues"]["no_distribution"] == 1
    assert s["queues"]["null_distributor"] == 2
