import json

import pandas as pd
from pypdf import PdfReader

import run_scenario
from tests.conftest import LEGACY_OUT, ROOT


def test_cli_reproduces_legacy_and_writes_reports(tmp_path):
    out = run_scenario.main(["--config", str(ROOT / "config" / "demo_scenario.json"), "--out", str(tmp_path)])
    ref = pd.read_csv(LEGACY_OUT / "field_strategy_comparison.csv")
    new = pd.read_csv(out / "field_strategy_comparison.csv")
    m = ref.merge(new, on=["scope", "strategy"], suffixes=("_r", "_n"))
    assert (abs(m["harvested_area_ha_in_planning_window_r"] - m["harvested_area_ha_in_planning_window_n"]) < 1e-9).all()
    man = json.loads((out / "run_manifest.json").read_text())
    assert len(man["inputs"]["AREA_1"]["grid"]["sha256"]) == 64
    assert "NOT confirmed" in man["evidence_notes"]["yield_map"]
    for f in ("area_1_report.pdf", "area_2_report.pdf"):
        text = " ".join(p.extract_text() for p in PdfReader(out / f).pages)
        assert "NOT YET CONFIRMED" in text
        assert "SYNTHETIC" in text            # readiness built from synthetic demo digs is labelled
        assert "literature sensitivity" in text.lower()
    assert (out / "decisions_SYNTHETIC_DEMO.csv").exists()


def test_cli_level2_outputs_and_decision_report(tmp_path):
    out = run_scenario.main(["--config", str(ROOT / "config" / "demo_scenario.json"), "--out", str(tmp_path)])
    dec = pd.read_csv(out / "decisions_SYNTHETIC_DEMO.csv")
    assert {"Harvest candidate", "Test-dig", "Monitor"} <= set(dec["state"])
    assert (pd.read_csv(out / "decision_log_SYNTHETIC_DEMO.csv")["data_source"] == "synthetic demo").all()
    cmp_ = pd.read_csv(out / "actual_vs_plan_SYNTHETIC_DEMO.csv")
    assert {"start_vs_plan_days", "estimate_error_pct", "labour_vs_plan_pct", "kg_per_worker_hour"} <= set(cmp_.columns)
    text = " ".join(" ".join(p.extract_text() for p in PdfReader(out / "harvest_decision_report_SYNTHETIC_DEMO.pdf").pages).split())
    for q in ("Which area should be harvested next?", "Which area needs another test dig?",
              "How much area and production are involved?", "How many workers and days are needed?",
              "What operational constraints should be considered?", "What happened compared with the recommendation?"):
        assert q in text
    assert "SYNTHETIC" in text and "not evidence of a labour or economic benefit" in text
