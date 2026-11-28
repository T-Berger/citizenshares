import json
import os
import subprocess
import sys
from pathlib import Path


def test_installed_rehearsal_uses_fresh_storage_and_reconciles_each_outcome(tmp_path: Path) -> None:
    account_dir = tmp_path / "existing-residents"
    account_dir.mkdir()
    account_store = account_dir / "accounts.sqlite3"
    offer_store = tmp_path / "existing-offers.sqlite3"
    for path in (account_store, offer_store):
        path.write_bytes(b"Existing user data stays untouched")
    env = os.environ | {
        "CITIZENSHARES_DATA_DIR": str(account_dir),
        "CITIZENSHARES_DB_PATH": str(offer_store),
        "CITIZENSHARES_DISABLE_SAMPLE_APPEALS": "1",
    }
    result = subprocess.run(
        [str(Path(sys.executable).with_name("citizenshares")), "rehearse"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=150,
        check=True,
    )
    report = json.loads(result.stdout)
    assert report["published_solar"]["price_minor"] == 2500
    assert report["published_solar"]["one_share_withdrawn"] is True
    baseline, gifts = report["without_appeal"], report["with_appeal"]
    assert baseline["investment"] == gifts["investment"]
    assert baseline["investment"]["holder_units"] == 10
    assert (baseline["investment"]["forecast_kwh"], baseline["investment"]["actual_kwh"]) == (
        1200,
        1140,
    )
    success, failure = baseline["closings"]
    assert (
        success["committed_minor"],
        success["proceeds_minor"],
        success["confirmed_returns_minor"],
    ) == (30000, 10000, [10000])
    assert failure["proceeds_minor"] == 0 and failure["confirmed_returns_minor"] == [10000, 10000]
    assert baseline["charity_statement"] is None
    charity = gifts["charity_statement"]
    assert (
        charity["gross_minor"] == charity["refund_minor"] == 500 and charity["retained_minor"] == 0
    )
    assert report["investment_records_match"]
    assert (
        account_store.read_bytes()
        == offer_store.read_bytes()
        == b"Existing user data stays untouched"
    )
