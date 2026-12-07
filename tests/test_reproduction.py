"""Checks that need no datasets: archived tables, prompts, configuration, splits."""
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

from semantic_packing import experiment as ex
from semantic_packing.packing import packer as up

REPO = Path(__file__).resolve().parents[1]


def test_published_tables_regenerate_from_archive(tmp_path):
    raw = sorted(str(p) for p in (REPO / "results" / "benchmark").glob("*.jsonl"))
    subprocess.run([sys.executable, str(REPO / "scripts" / "generate_tables.py"), "--raw", *raw,
                    "--out", str(tmp_path)], check=True, capture_output=True)
    for name in ["table_benchmark.csv", "table_benchmark.tex", "table_runtime.csv", "table_runtime.tex",
                 "table_stability.csv", "table_stability.tex"]:
        assert (tmp_path / name).read_bytes() == (REPO / "results" / "benchmark" / "tables" / name).read_bytes(), name


def test_manuscript_tables_match_published_values(tmp_path):
    """Tables 1-2, IR-BPP comparison, runtime, fragile fall rate and Figs. 4/6 values."""
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "manuscript_tables.py"), "--out", str(tmp_path),
                        "--no-figures"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    for name in ["table1_cross_dataset", "table2_cost_benefit", "table_irbpp_comparison", "table_runtime",
                 "table_fragile_fall_rate"]:
        for ext in ("csv", "tex"):
            f = f"{name}.{ext}"
            assert (tmp_path / f).read_bytes() == (REPO / "results" / "manuscript" / f).read_bytes(), f


def test_archive_is_complete_and_valid():
    for ds in ["ycb", "ir_bpp_kitchen", "opa"]:
        recs = [json.loads(l) for l in open(REPO / "results" / "benchmark" / f"{ds}.jsonl")]
        keys = {(r["seed"], r["config"]) for r in recs}
        assert keys == {(s, c) for s in range(10) for c in ex.ALL_CONFIGS}
        assert not any(r.get("INVALID") for r in recs)
        assert all(r["enforce_fit"] for r in recs)
        assert all(len(r["llm_decisions"]) == r["llm_stats"].get("calls", 0) for r in recs)


def test_splits_match_archive():
    for ds in ["ycb", "ir_bpp_kitchen", "opa"]:
        split = json.load(open(REPO / "data" / "splits" / f"{ds}.json"))
        recs = [json.loads(l) for l in open(REPO / "results" / "benchmark" / f"{ds}.jsonl")]
        for inst in split["instances"]:
            for r in recs:
                if r["seed"] == inst["seed"]:
                    assert r["batch_ids"] == inst["object_ids"]


def test_prompt_files_match_code():
    src = (REPO / "src" / "semantic_packing" / "packing" / "packer.py").read_text()
    for name, start in [("property_enrichment.txt", "You are a physics engineer"),
                        ("candidate_selection.txt", "You are a physics-aware")]:
        m = re.search(r'prompt = f"""(' + re.escape(start) + r'.*?)"""', src, re.S)
        code = m.group(1).replace("{{", "{").replace("}}", "}")
        assert (REPO / "prompts" / name).read_text().rstrip("\n") == code


def test_config_file_matches_code():
    cfg = yaml.safe_load(open(REPO / "configs" / "experiment.yaml"))
    assert tuple(cfg["protocol"]["container_m"]) == ex.CONTAINER.size
    assert cfg["protocol"]["objects_per_instance"] == ex.NUM_ITEMS
    assert cfg["protocol"]["enforce_container_fit"] == up.ENFORCE_CONTAINER_FIT
    assert cfg["llm_selection"]["model"] == ex.DEFAULT_LLM_MODEL
    space = up.HeightmapSpace((0.32, 0.32, 0.20))
    assert space.res_h == cfg["geometry"]["heightmap_resolution_m"]
    assert space.res_act == cfg["geometry"]["action_resolution_m"]
    import inspect
    from semantic_packing.datasets import sampling
    d = inspect.signature(sampling.biased_sample).parameters
    s = cfg["stress_sampling"]
    assert (d["n_fragile"].default, d["n_heavy"].default, d["n_heavy_count"].default,
            d["n_rollable"].default, d["n_sharp"].default) == \
           (s["n_fragile"], s["heavy_threshold_kg"], s["n_heavy"], s["n_rollable"], s["n_sharp"])


def test_frozen_annotations_cover_all_objects():
    props = json.load(open(REPO / "data" / "annotations" / "llm_properties_cache.json"))
    for ds in ["ycb", "ir_bpp_kitchen", "opa"]:
        split = json.load(open(REPO / "data" / "splits" / f"{ds}.json"))
        for inst in split["instances"]:
            assert all(i in props for i in inst["object_ids"])
