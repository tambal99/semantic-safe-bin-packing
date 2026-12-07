"""
Prepare and verify the datasets used in the manuscript.

  python scripts/setup_datasets.py --check            # verify files against the manifest (SHA-256)
  python scripts/setup_datasets.py --download-ycb     # YCB meshes from the official YCB server
  python scripts/setup_datasets.py --download-opa     # Objaverse meshes of the OPA-Pack-derived set
                                                      # (requires: pip install objaverse)

IR-BPP kitchen objects are distributed by the IR-BPP authors (Google Drive link in
https://github.com/alexfrom0815/IR-BPP); they must be downloaded manually, see data/README.md.

The exact object files used in the experiments, with SHA-256 checksums, are listed in
data/annotations/dataset_manifest.json. Third-party data are not redistributed in this repository.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("SEMPACK_DATA", REPO / "data"))
MANIFEST = REPO / "data" / "annotations" / "dataset_manifest.json"
YCB_URL = "http://ycb-benchmarks.s3-website-us-east-1.amazonaws.com/data"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_files(man):
    for ds, entry in man.items():
        root = DATA / entry["root"]
        for o in entry["objects"]:
            rel = o.get("mesh") or o.get("file")
            yield ds, o, root / rel


def check(man):
    ok = missing = bad = 0
    for ds, o, path in manifest_files(man):
        if not path.exists():
            missing += 1
            continue
        if sha256(path) == o["sha256"]:
            ok += 1
        else:
            bad += 1
            print(f"checksum mismatch: {ds} {path}")
    print(f"verified {ok} files, {missing} missing, {bad} with a different checksum")
    # The loaders read every object folder / mesh file present, so extra files change the
    # object pool and therefore the sampled instances.
    extra = 0
    ycb = DATA / man["YCB-Stress"]["root"]
    if ycb.exists():
        expected = {o["mesh"].split("/")[0] for o in man["YCB-Stress"]["objects"]}
        candidates = ["poisson/textured.obj", "tsdf/textured.obj", "{}.ply", "poisson/nontextured.ply",
                      "tsdf/nontextured.ply", "google_16k/nontextured.ply"]   # YCBLoader search order
        for d in ycb.iterdir():
            has_mesh = d.is_dir() and any((d / c.format(d.name)).exists() for c in candidates)
            if has_mesh and d.name not in expected:
                extra += 1
                print(f"extra YCB object folder (remove it): {d}")
    opa = DATA / man["OPA-Full-Stress"]["root"]
    if opa.exists():
        expected = {o["file"] for o in man["OPA-Full-Stress"]["objects"]}
        for g in opa.glob("*/*/*.glb"):
            if str(g.relative_to(opa)) not in expected:
                extra += 1
                print(f"extra OPA mesh (remove it): {g}")
    if extra:
        print(f"{extra} extra file(s)/folder(s) would change the object pool")
        bad += extra
    if not (DATA / "opa_dataset" / "annotations.json").exists():
        print("note: data/opa_dataset/annotations.json is missing (run --download-opa)")
    return missing == 0 and bad == 0


def _fetch(url, dest):
    with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def download_ycb(man):
    root = DATA / "YCB_Dataset"
    root.mkdir(parents=True, exist_ok=True)
    objs = man["YCB-Stress"]["objects"]
    for o in objs:
        obj_dir = o["mesh"].split("/")[0]
        target = root / o["mesh"]
        if target.exists() and sha256(target) == o["sha256"]:
            continue
        kind = "google" if "google_16k" in o["mesh"] else "berkeley"
        name = f"{obj_dir}_google_16k.tgz" if kind == "google" else f"{obj_dir}_berkeley_meshes.tgz"
        url = f"{YCB_URL}/google/{name}" if kind == "google" else f"{YCB_URL}/berkeley/{obj_dir}/{name}"
        print(f"downloading {url}")
        with tempfile.TemporaryDirectory() as tmp:
            tgz = Path(tmp) / name
            _fetch(url, tgz)
            with tarfile.open(tgz) as t:
                t.extractall(root, filter="data")
        if not target.exists() or sha256(target) != o["sha256"]:
            print(f"warning: {target} missing or checksum differs after download")


def download_opa(man):
    try:
        import objaverse
    except ImportError:
        sys.exit("pip install objaverse  (needed for --download-opa)")
    root = DATA / "opa_dataset"
    root.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / "data" / "annotations" / "opa_annotations.json", root / "annotations.json")
    objs = man["OPA-Full-Stress"]["objects"]
    todo = [o for o in objs if not (root / o["file"]).exists()]
    if todo:
        paths = objaverse.load_objects(uids=[o["objaverse_uid"] for o in todo])
        for o in todo:
            dst = root / o["file"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(paths[o["objaverse_uid"]], dst)
    try:   # record the license of every Objaverse object next to the data
        ann = objaverse.load_annotations([o["objaverse_uid"] for o in objs])
        lic = {u: {"license": a.get("license"), "uri": a.get("uri") or a.get("viewerUrl")} for u, a in ann.items()}
        (root / "objaverse_licenses.json").write_text(json.dumps(lic, indent=1))
        print(f"wrote {root / 'objaverse_licenses.json'}")
    except Exception as e:
        print(f"could not fetch Objaverse license metadata: {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--download-ycb", action="store_true")
    ap.add_argument("--download-opa", action="store_true")
    a = ap.parse_args()
    man = json.loads(MANIFEST.read_text())
    if a.download_ycb:
        download_ycb(man)
    if a.download_opa:
        download_opa(man)
    if a.check or not (a.download_ycb or a.download_opa):
        sys.exit(0 if check(man) else 1)


if __name__ == "__main__":
    main()
