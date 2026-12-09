"""
Re-annotate object classes once with an LLM (protocol v2, branch relabel-gemini-4-neon).

    GEMINI_API_KEY=... python scripts/relabel_classes.py --model gemini-4-neon

Writes data/annotations_v2/class_labels.json (labels + prompts + raw responses).
"""
import argparse, json, os, sys, time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from semantic_packing import experiment as ex                       # noqa: E402
from semantic_packing.datasets.relabel import class_key, all_items  # noqa: E402

DATASET_DESC = {"YCB-Stress": "YCB Object and Model Set",
                "IR-BPP-Kitchen-Stress": "IR-BPP kitchen object set (household kitchen items)",
                "OPA-Full-Stress": "OPA-Pack household object set"}
KEYS = ["fragility", "fragile", "sharp", "rollable", "max_load_kg", "material", "size_cm", "mass_kg"]


def collect():
    classes = []
    for ds in ex.DATASETS.values():
        groups = {}
        for it in all_items(ex.load_pool(ds, relabel=False)):
            groups.setdefault(class_key(ds, it.id), []).append(it.id)
        for k in sorted(groups):
            classes.append({"dataset": ds, "class": k, "examples": groups[k][:3], "n": len(groups[k])})
    return classes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemini-4-neon")
    ap.add_argument("--batch", type=int, default=20)
    ap.add_argument("--out", default=str(REPO / "data" / "annotations_v2" / "class_labels.json"))
    a = ap.parse_args()
    import google.genai as genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    head = (REPO / "prompts" / "relabel_classes.txt").read_text()
    classes = collect()
    print(f"{len(classes)} classes")
    labels, calls = {}, []
    for i in range(0, len(classes), a.batch):
        chunk = classes[i:i + a.batch]
        lines = [f'- dataset "{c["dataset"]}" ({DATASET_DESC[c["dataset"]]}), class "{c["class"]}"'
                 f' (example ids: {", ".join(c["examples"])})' for c in chunk]
        prompt = head + "\n".join(lines) + "\n"
        for attempt in range(5):
            try:
                r = client.models.generate_content(model=a.model, contents=prompt,
                                                   config={"response_mime_type": "application/json"})
                arr = json.loads(r.text)
                assert len(arr) == len(chunk), f"{len(arr)} != {len(chunk)}"
                for c, lab in zip(chunk, arr):
                    assert lab["class"] == c["class"], (lab["class"], c["class"])
                    labels.setdefault(c["dataset"], {})[c["class"]] = {k: lab[k] for k in KEYS}
                um = getattr(r, "usage_metadata", None)
                calls.append({"prompt": prompt, "response": r.text,
                              "tokens_in": getattr(um, "prompt_token_count", None),
                              "tokens_out": getattr(um, "candidates_token_count", None),
                              "tokens_thought": getattr(um, "thoughts_token_count", None)})
                print(f"batch {i // a.batch + 1}: ok", flush=True)
                break
            except Exception as e:
                print(f"batch {i // a.batch + 1} attempt {attempt + 1}: {e}", flush=True)
                time.sleep(5 * (attempt + 1))
        else:
            sys.exit("labelling failed")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"model": a.model, "created": datetime.now(timezone.utc).isoformat(),
                                       "n_classes": len(classes), "classes": classes,
                                       "labels": labels, "calls": calls}, indent=1))
    print("written", a.out)


if __name__ == "__main__":
    main()
