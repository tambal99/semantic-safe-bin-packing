"""
Run packing configurations on the stress-test instances of the manuscript.

LLM modes
  --llm replay (default, no API key, no cost)
      Labels come from the frozen property annotations. LLM candidate selections (L2-L4,
      REF5_LLM) are answered from the archived run records (--archive). Deterministic
      configurations (L0, L1, REF5, REF5_L1) need no archived decisions. A replayed LLM run
      that issues a prompt absent from the archive is marked INVALID (replay diverged).
  --llm live
      New requests to the Gemini API (GEMINI_API_KEY). Results are statistically, not exactly,
      comparable to the archived runs.

Examples
  python experiments/run_benchmark.py --dataset ir_bpp_kitchen --configs DBLF_L0,DBLF_L1 --seeds 0
  python experiments/run_benchmark.py --dataset ycb --configs META_L3 --seeds 0-9
  python experiments/run_benchmark.py --dataset opa --configs all --llm live --out results/new/opa_live

Outputs (never inside results/benchmark/): <out>/<dataset>_raw.jsonl (one record per
instance and configuration) and <out>/<dataset>_meta.json. Finished (seed, config) pairs in an
existing output file are skipped, so interrupted runs can be resumed.
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from semantic_packing import experiment as ex                 # noqa: E402
from semantic_packing.llm.replay import load_archived_records  # noqa: E402


def parse_seeds(s):
    out = []
    for part in s.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, choices=sorted(ex.DATASETS))
    ap.add_argument("--configs", default="all",
                    help="comma-separated configuration names or 'all' (" + ",".join(ex.ALL_CONFIGS) + ")")
    ap.add_argument("--seeds", default="0-9", help="e.g. 0-9 or 0,3,5")
    ap.add_argument("--llm", choices=["replay", "live"], default="replay")
    ap.add_argument("--llm-model", default=ex.DEFAULT_LLM_MODEL)
    ap.add_argument("--archive", default=None,
                    help="archived JSONL used for replay (default: results/benchmark/<dataset>.jsonl)")
    ap.add_argument("--out", default=None, help="output directory (default: results/new/<dataset>)")
    a = ap.parse_args(argv)

    dataset = ex.DATASETS[a.dataset]
    configs = ex.ALL_CONFIGS if a.configs == "all" else a.configs.split(",")
    unknown = [c for c in configs if c not in ex.KNOWN_CONFIGS]
    if unknown:
        ap.error(f"unknown configuration(s): {unknown}")
    seeds = parse_seeds(a.seeds)

    out = Path(a.out) if a.out else REPO / "results" / "new" / a.dataset
    archived_dir = (REPO / "results" / "benchmark").resolve()
    if archived_dir == out.resolve() or archived_dir in out.resolve().parents:
        ap.error("refusing to write into results/benchmark/ (archived results)")
    out.mkdir(parents=True, exist_ok=True)
    ex.use_property_cache(out / "llm_properties_cache.json")

    archive = {}
    if a.llm == "replay":
        apath = Path(a.archive) if a.archive else REPO / "results" / "benchmark" / f"{a.dataset}.jsonl"
        if any(c in ex.LLM_CONFIGS for c in configs):
            if not apath.exists():
                sys.exit(f"replay of LLM configurations needs the archived records: {apath}")
            archive = load_archived_records([apath])
        freeze_cfg = ex.replay_llm_config(a.llm_model)
    else:
        freeze_cfg = ex.live_llm_config(a.llm_model)
        ok, msg = ex.check_live_llm(freeze_cfg)
        print(f"LLM check: ok={ok} {msg}", flush=True)
        if not ok:
            sys.exit(f"live LLM mode requested but the API is not usable: {msg}")

    pool = ex.load_pool(dataset)
    freeze = ex.freeze_labels(pool, freeze_cfg)
    if freeze["n_uncached_after"] > 0:
        sys.exit(f"{freeze['n_uncached_after']} objects have no frozen property annotation; "
                 "labels would differ from the manuscript protocol.")
    safe = dataset.replace("-", "_")
    meta = ex.run_metadata(dataset, seeds, configs, a.llm, a.llm_model, freeze)
    (out / f"{safe}_meta.json").write_text(json.dumps(meta, indent=2, default=str))

    raw_path = out / f"{safe}_raw.jsonl"
    done = set()
    if raw_path.exists():
        for line in raw_path.read_text().splitlines():
            r = json.loads(line)
            done.add((r["seed"], r["config"]))

    for seed in seeds:
        batch = ex.sample_batch(pool, seed, dataset)
        oversized = ex.oversized_ids(batch)
        for name in configs:
            if (seed, name) in done:
                print(f"skip seed={seed} {name} (done)")
                continue
            if not ex.uses_llm_config(name):
                cfg = None
            elif a.llm == "replay":
                rec_arch = archive.get((dataset, seed, name), {})
                if name in ex.LLM_CONFIGS and not rec_arch:
                    print(f"skip seed={seed} {name}: no archived record to replay", flush=True)
                    continue
                cfg = ex.replay_llm_config(a.llm_model, rec_arch.get("llm_decisions", []))
            else:
                cfg = freeze_cfg
            print(f"\n=== {dataset} seed={seed} {name} ({a.llm}) ===", flush=True)
            rec = ex.run_one(name, batch, dataset, cfg, seed, oversized)
            rec["llm_mode"] = a.llm
            with open(raw_path, "a") as f:
                f.write(json.dumps(rec, default=float) + "\n")
            flag = f"  INVALID: {rec['INVALID']}" if rec.get("INVALID") else ""
            print(f"--> {name}: U={rec['uti'] * 100:.1f} Num={rec['num']} Viol={rec['viol']} "
                  f"SCS={rec['scs']:.1f} Stab={rec['stab']:.1f} wall={rec['wall_s']:.1f}s{flag}", flush=True)


if __name__ == "__main__":
    main()
