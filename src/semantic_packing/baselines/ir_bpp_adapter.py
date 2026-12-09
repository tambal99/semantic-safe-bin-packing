"""
Adapter: run IR-BPP (Zhao et al., "Learning Physically Realizable Skills for Online Packing
of General 3D Shapes", ACM TOG 42(5), 2023; reference [5] of the manuscript) on our instances.

The IR-BPP code (https://github.com/alexfrom0815/IR-BPP, MIT License, commit
0951c4cccc10695b3d4dfd4f75e301ba51772e82) is imported unmodified from ``IRBPP_ROOT``
(default: third_party/IR-BPP). Only compatibility shims for Python 3.11 / numpy 2 are
added (third_party/irbpp_shims: a minimal ``gym`` stub; numpy aliases restored below).
The released pretrained ONLINE location policies are used:
  IR-BPP-Kitchen  -> kitchen_online.pt   (trained on this very object set)
  YCB, OPA        -> general_online.pt   (trained on IR-BPP's 'general' set)

Per object, exactly as IR-BPP's PackingGame (environment/physics0/binPhy.py):
  1. Space.get_possible_position (heightmap, 8 Z-rotations, 2 cm action grid)
  2. getConvexHullActions -> up to 500 candidates (sorted by height)
  3. observation = [candidates(500x5), item vec(9), heightmap(32x32)]
  4. DQN (eval mode) -> expected Q per candidate, invalid masked
  5. place in PyBullet (IR-BPP Interface, scale x100), simulate to quasi-static
  6. heightmap re-shot from the simulated scene (globalView)

Protocol alignment with our paper (documented deviations):
  * bin 0.32 x 0.32 x 0.20 m (IR-BPP uses height 0.30; XY and resolutions equal)
  * sequence = our biased-sampled 30 objects in the same order
  * an object with no feasible candidate is SKIPPED and packing continues
    (IR-BPP would end the episode); same rule as our L0-L4 (paper Alg. 1)
  * an object that falls out of the bin in IR-BPP's simulation is removed
    (IR-BPP behaviour) and counted as a failed placement
  * object pose: IR-BPP-Kitchen meshes already are planar-stable poses (as in
    IR-BPP); for YCB/OPA the most probable planar-stable pose of the convex
    hull is used (trimesh.poses.compute_stable_poses), then 8 Z-rotations.

Semantic plug-in on top of [5] (packer-agnostic use of our framework):
  * mode 'L1'  : candidates ranked by IR-BPP Q; the first that passes our
                 deterministic rules (check_hard_rules, identical to paper L1)
  * mode 'LLM' : top-3 rule-passing candidates by Q, positional dedup 2 cm,
                 the LLM chooses with the identical L3 prompt if >1 remains
                 (analogue of L3/L4: LLM selects among a packer-provided shortlist)
"""
import os
import sys
import time
import types
from pathlib import Path

import numpy as np

_REPO = Path(__file__).resolve().parents[3]
REF5 = Path(os.getenv("IRBPP_ROOT", _REPO / "third_party" / "IR-BPP"))
SHIMS = _REPO / "third_party" / "irbpp_shims"
WEIGHTS = Path(os.getenv("IRBPP_WEIGHTS", _REPO / "third_party" / "IR-BPP-weights" / "IR_BPP_Model"))

# numpy-2 removed aliases used by IR-BPP
if not hasattr(np, "float"):
    np.float = float
if not hasattr(np, "int"):
    np.int = int
for pth in (str(SHIMS), str(REF5)):
    if pth not in sys.path:
        sys.path.insert(0, pth)
os.environ.setdefault("MPLBACKEND", "Agg")

import torch                                           # noqa: E402
import trimesh                                         # noqa: E402
import transforms3d                                    # noqa: E402
import pybullet as p                                   # noqa: E402
from tools import getRotationMatrix, shot_item, gen_ray_origin_direction  # noqa: E402
from agent import Agent                                # noqa: E402
from environment.physics0.space import Space           # noqa: E402
from environment.physics0.Interface import Interface   # noqa: E402
from environment.physics0.cvTools import getConvexHullActions  # noqa: E402

from ..schemas import Placement, Pose6D, PackingResult, PackingMetrics  # noqa: E402
from ..geometry.mesh import TwoLevelGeometry  # noqa: E402
from ..packing import packer as up                    # noqa: E402
from ..evaluation.instrumentation import REC           # noqa: E402
from ..evaluation.diagnostics import DIAG, ENABLED as DIAG_ENABLED, summarise_rule_scan  # noqa: E402
from ..packing.context import build_records, contextual_det_choice  # noqa: E402

RES_A, RES_H, ZROT, NSEL = 0.02, 0.01, 8, 500
SCALE = [100, 100, 100]          # IR-BPP simulation scale (as in IR-BPP)
NPTS = 20000

_AGENTS = {}


def _args(bin_dim, model_path, device):
    a = types.SimpleNamespace()
    a.action_space = NSEL; a.selectedAction = NSEL; a.atoms = 31; a.V_min = -1; a.V_max = 8
    a.batch_size = 64; a.multi_step = 3; a.discount = 0.99; a.norm_clip = 10
    a.learning_rate = 0.0000625; a.adam_eps = 1.5e-4; a.hidden_size = 128; a.noisy_std = 0.5
    a.level = 'location'; a.heightMap = True; a.ZRotNum = ZROT; a.bin_dimension = bin_dim
    a.resolutionH = RES_H; a.bufferSize = 1; a.samplePointsNum = 1024; a.device = device
    a.model = str(model_path); a.shapeArray = np.zeros((1, NPTS, 3), dtype=np.float32)
    return a


def get_agent(weights_name, bin_dim):
    key = (weights_name, tuple(bin_dim))
    if key not in _AGENTS:
        device = torch.device('cpu')
        ag = Agent(_args(bin_dim, WEIGHTS / weights_name, device))
        ag.online_net.eval()
        _AGENTS[key] = ag
    return _AGENTS[key]


def _quat_transforms():
    DownFaceList, ZRotList = getRotationMatrix(1, ZROT)
    quats, mats = [], []
    for d in DownFaceList:
        for z in ZRotList:
            m = np.dot(z, d)[0:3, 0:3]
            q = transforms3d.quaternions.mat2quat(m)
            quats.append([q[1], q[2], q[3], q[0]])   # xyzw
            mats.append(m)
    return np.array(quats), mats


QUATS, ZMATS = _quat_transforms()


class Ref5Shape:
    """IR-BPP representation of one of our items."""

    def __init__(self, item, dataset, mesh_dir, kitchen_root=None):
        self.item = item
        base = TwoLevelGeometry(item.mesh_path).mesh.copy()      # our frame (min corner 0)
        self.base = base
        self.R_s = np.eye(3)
        self.name = f"{abs(hash(item.mesh_path)) % 10**12}_{Path(item.mesh_path).stem}"[:120]
        obj_path = Path(mesh_dir) / f"{self.name}.obj"
        pc = None
        if dataset == "IR-BPP-Kitchen-Stress":
            # IR-BPP's own planar-stable mesh and its pre-sampled point cloud
            mp = Path(item.mesh_path)
            rel = f"{mp.parent.name}/{mp.stem}"
            npz = Path(kitchen_root) / "pointCloud" / f"{rel}.npz"
            if npz.exists():
                pc = np.load(npz)["points"]
            stable = base
            if not obj_path.exists():
                os.symlink(mp.resolve(), obj_path)
        else:
            hull = base.convex_hull
            # Degenerate (near-flat) hulls give a NaN centre of mass, and trimesh's COM rejection
            # sampling then loops forever -> keep the loader pose for those.
            with np.errstate(all="ignore"):
                com = hull.center_mass if hull.volume > 1e-12 else np.full(3, np.nan)
            try:
                if not np.all(np.isfinite(com)):
                    raise ValueError("degenerate hull")
                tfs, probs = trimesh.poses.compute_stable_poses(hull, center_mass=com, n_samples=1)
                T = tfs[int(np.argmax(probs))] if len(tfs) else np.eye(4)
            except Exception:
                T = np.eye(4)
            self.R_s = T[:3, :3].copy()
            stable = base.copy()
            Tr = np.eye(4); Tr[:3, :3] = self.R_s
            stable.apply_transform(Tr)
            stable.apply_translation(-stable.bounds[0])
            if not obj_path.exists():
                h = stable.convex_hull
                h.export(str(obj_path))
        self.stable = stable
        if pc is None:
            pc = trimesh.sample.sample_surface(stable, NPTS, seed=0)[0]
            pc = pc - stable.bounds[0]
        idx = np.random.RandomState(0).randint(len(pc), size=NPTS)
        self.pc = np.asarray(pc[idx], dtype=np.float32)
        # 8 Z-rotated meshes (IR-BPP load_mesh_plain semantics: rotate about centroid, then FLB->0)
        m0 = stable.copy(); m0.apply_translation(-m0.centroid)
        self.meshes = []
        for zm in ZMATS:
            mm = m0.copy(); T4 = np.eye(4); T4[:3, :3] = zm
            mm.apply_transform(T4)
            self.meshes.append(mm)
        self.shots = None

    def shot_info(self, ray_o, ray_d):
        if self.shots is None:
            self.shots = []
            for m in self.meshes:
                bs = np.round(m.extents, 6)
                rx, ry = np.ceil(bs[0:2] / RES_H).astype(np.int32)
                self.shots.append(shot_item(m, ray_o, ray_d, rx, ry))
        return self.shots


def _runtime_env(interface, bin_dim, dataset):
    """Effective simulation domain of IR-BPP's in-loop physics, read back at runtime."""
    prm = p.getPhysicsEngineParameters()
    sc = np.asarray(interface.defaultScale, float)
    return {"bin_sim_units": [float(v) for v in interface.bin],
            "bin_m": [float(v) for v in np.asarray(interface.bin) / sc],
            "bin_m_requested": [float(v) for v in bin_dim],
            "wall_height_m": float(interface.bin[2] / sc[2]), "wall_thickness_m": 1.0 / sc[0],
            "floor_thickness_m": 1.0 / sc[2], "floor_bodies": 5,
            "simulation_scale": [float(v) for v in sc], "gravity_sim_units": list(interface.g),
            "timestep_s": prm.get("fixedTimeStep"), "solver_iterations": prm.get("numSolverIterations"),
            "settle_rule": "simulateToQuasistatic: <=5 batches x 100 steps, stop when the NEW body's "
                           "linear/angular velocity < 0.01; fail if the new body's AABB centre leaves the bin",
            "collision_geometry": ("IR-BPP mesh file (dynamic GEOM_MESH -> convex hull in PyBullet)"
                                   if dataset == "IR-BPP-Kitchen-Stress" else
                                   "convex hull of the stable-pose mesh (exported by the adapter)"),
            "policy_training_bin_m": [0.32, 0.32, 0.30]}


def _body_bounds(shape, interface, body_id):
    """World bounds (m) of the object's full mesh at the body's current pose."""
    pos_base, quat = p.getBasePositionAndOrientation(body_id)
    flb, _ = interface.get_Wraped_Position_And_Orientation(body_id, inner=False)
    R_final = np.array(p.getMatrixFromQuaternion(quat)).reshape(3, 3)
    v = shape.base.vertices @ (R_final @ shape.R_s).T
    v = v - v.min(0) + np.asarray(flb, float)
    return v.min(0), v.max(0)


def _stage_pose(shape, interface, body_id):
    pos_base, quat = p.getBasePositionAndOrientation(body_id)
    lo, hi = _body_bounds(shape, interface, body_id)
    return {"quat_xyzw": [round(float(v), 6) for v in quat],
            "lo": [round(float(v), 5) for v in lo], "hi": [round(float(v), 5) for v in hi]}


def _placement_from_body(shape, interface, body_id, rot_label=-1):
    """Final simulated pose of a body -> our Placement (AABB at placed orientation)."""
    pos_base, quat = p.getBasePositionAndOrientation(body_id)
    R_final = np.array(p.getMatrixFromQuaternion(quat)).reshape(3, 3)
    R_total = R_final @ shape.R_s
    m = shape.base.copy(); T4 = np.eye(4); T4[:3, :3] = R_total
    m.apply_transform(T4)
    flb, _ = interface.get_Wraped_Position_And_Orientation(body_id, inner=False)
    return Placement(item_id=shape.item.id, container_id="Box",
                     pose=Pose6D(float(flb[0]), float(flb[1]), float(flb[2]), 0, 0, 0),
                     rotation_idx=rot_label, aabb_rotated=tuple(float(v) for v in m.extents),
                     rotation_matrix=R_total)


def pack_ref5(items, container, dataset, weights_name, mesh_dir, kitchen_root=None,
              semantic=None, llm_config=None, seed=0, selector="llm"):
    """semantic in {None, 'L1', 'LLM'}. selector='det' (with semantic='LLM'): the same
    Q-ranked rule-passing shortlist and trigger, decided by packer.DeterministicSelector
    (REF5_DET_MATCHED). Returns PackingResult (+ .ref5_info)."""
    t_start = time.time()
    np.random.seed(seed); torch.manual_seed(seed)
    bin_dim = np.round(np.array(container.size), 6)
    agent = get_agent(weights_name, bin_dim)
    net = agent.online_net

    item_properties = up.build_all_properties(items)
    for it in items:
        up.sync_tags_from_properties(it, item_properties[it.id])
    llm = None
    if semantic is not None:
        if selector in ("ctx_llm", "ctx_det"):
            from ..packing.context import make_contextual_selectors
            CL, CD = make_contextual_selectors(up.LLMSelector, up.DeterministicSelector)
            llm = CL(llm_config) if selector == "ctx_llm" else CD()
        else:
            llm = (up.DeterministicSelector() if selector == "det"
                   else up.LLMSelector(llm_config))      # same enrichment + same prompt as L1-L4
        item_properties = llm.enrich_properties(items, item_properties)
        for it in items:
            up.sync_tags_from_properties(it, item_properties[it.id])
    if semantic != 'LLM':
        llm_for_choice = None
    else:
        llm_for_choice = llm

    Path(mesh_dir).mkdir(parents=True, exist_ok=True)
    shapes = [Ref5Shape(it, dataset, mesh_dir, kitchen_root) for it in items]
    net.shapeArray = torch.tensor(np.stack([s.pc for s in shapes]), dtype=torch.float)
    net.orginArray = net.shapeArray

    rx_c, ry_c = np.ceil(bin_dim[0:2] / RES_H).astype(np.int32)
    ray_o, ray_d = gen_ray_origin_direction(rx_c, ry_c, RES_H, False)
    shot_info = {k: s.shot_info(ray_o, ray_d) for k, s in enumerate(shapes)}
    space = Space(bin_dim, RES_A, RES_H, False, ZROT, shot_info, SCALE)
    space.reset()
    interface = Interface(bin=bin_dim, foldername=str(mesh_dir), visual=False,
                          scale=SCALE, simulationScale=1, maxBatch=2)
    support = agent.support

    packed = []        # (shape, body_id)
    info = {"no_candidate": 0, "fell_out": 0, "rule_blocked_all": 0, "llm_choices": 0}
    info["runtime_env"] = _runtime_env(interface, bin_dim, dataset)
    stages = []        # per attempted object: planned / accepted (pre-release) / in-loop settled
    info["stages"] = stages
    try:
        for k, shape in enumerate(shapes):
            with REC.obj(shape.item.id) as rec:
                DIAG.begin(item_id=shape.item.id, mass_kg=shape.item.mass_kg,
                           fragility=item_properties[shape.item.id].fragility,
                           max_load_kg=item_properties[shape.item.id].max_load_kg,
                           tags=sorted(shape.item.tags), n_placed_before=len(packed),
                           n_allowed_rot=ZROT, placed=False)
                _tstep = time.perf_counter()
                t0 = time.perf_counter()
                naive = space.get_possible_position(k, shape.meshes, NSEL)
                cands = getConvexHullActions(space.posZValid, space.naiveMask, RES_H)
                if cands is not None:
                    if len(cands) > NSEL:
                        cands = cands[np.argsort(cands[:, 3])[:NSEL]]
                    elif len(cands) < NSEL:
                        cands = np.concatenate((cands, np.zeros((NSEL - len(cands), 5))), 0)
                rec["geo_s"] += time.perf_counter() - t0
                if cands is None or naive.sum() == 0 or cands[:, 4].sum() == 0:
                    info["no_candidate"] += 1
                    continue
                item_vec = np.zeros(9); item_vec[0] = k
                obs = np.concatenate((cands.reshape(-1), item_vec, space.heightmapC.reshape(-1)))
                t0 = time.perf_counter()
                with torch.no_grad():
                    st = torch.FloatTensor(obs).reshape(1, -1)
                    q = (net(st) * support).sum(2).reshape(-1).numpy()
                rec["net_s"] += time.perf_counter() - t0
                mask = cands[:, 4] > 0
                q[~mask] = -np.inf
                order = [int(i) for i in np.argsort(-q) if np.isfinite(q[i])]

                chosen = order[0]
                t_sem = time.perf_counter()
                if DIAG_ENABLED:
                    placed_d = [_placement_from_body(s, interface, b) for s, b in packed]
                    scan = []
                    for a in order:
                        rot, lx, ly = cands[a][0:3].astype(int)
                        posZ = float(space.posZmap[rot, lx, ly])
                        aabb = tuple(float(v) for v in np.round(shape.meshes[rot].extents, 6))
                        ctx = up.get_5side_context((lx * RES_A, ly * RES_A, posZ), aabb, placed_d,
                                                   item_properties, container)
                        scan.append(((int(rot), int(lx), int(ly)),
                                     up.all_rule_violations(shape.item, item_properties[shape.item.id],
                                                            ctx, item_properties)))
                    DIAG.set(**summarise_rule_scan(scan),
                             trigger="none (REF5: top-Q candidate)" if semantic is None else None)
                if semantic is not None:
                    placed_pl = [_placement_from_body(s, interface, b) for s, b in packed]
                    passing = []
                    for a in order:
                        rot, lx, ly = cands[a][0:3].astype(int)
                        posZ = float(space.posZmap[rot, lx, ly])
                        aabb = tuple(float(v) for v in np.round(shape.meshes[rot].extents, 6))
                        xyz = (lx * RES_A, ly * RES_A, posZ)
                        ctx = up.get_5side_context(xyz, aabb, placed_pl, item_properties, container)
                        ok, _ = up.check_hard_rules(shape.item, item_properties[shape.item.id],
                                                     ctx, item_properties)
                        if ok:
                            pl = Placement(item_id=shape.item.id, container_id="Box",
                                           pose=Pose6D(*xyz, 0, 0, 0), rotation_idx=int(rot),
                                           aabb_rotated=aabb)
                            pl._prov = {"source": "IR-BPP", "rank": len(passing) + 1, "raw_score": float(q[a]),
                                        "q_rank": int(order.index(a)) + 1, "rot": int(rot), "cell": [int(lx), int(ly)]}
                            passing.append((a, pl, float(q[a]), ctx))
                            if semantic == 'L1' or len(passing) >= 3:
                                break
                    if not passing:
                        info["rule_blocked_all"] += 1
                        rec["sem_s"] += time.perf_counter() - t_sem
                        continue
                    chosen = passing[0][0]
                    if semantic == 'LLM':
                        uniq, seen = [], []
                        for c in passing:
                            pos = np.array([c[1].pose.x, c[1].pose.y, c[1].pose.z])
                            # v2: duplicates must also share the rotation (8 Z-rotations; no
                            # symmetry information is used for IR-BPP's rotations)
                            if not any(np.linalg.norm(pos - s_[0]) < 0.02 and (not up.SHORTLIST_V2 or s_[1] == c[1].rotation_idx)
                                       for s_ in seen):
                                uniq.append(c); seen.append((pos, c[1].rotation_idx))
                        evals = [(c[1], c[2], c[3], "IR-BPP") for c in uniq]
                        if llm is not None and hasattr(llm, "state"):
                            llm.state = (placed_pl, container,
                                         {it.id: set(t.lower() for t in it.tags) for it in items},
                                         {it.id: float(it.mass_kg) for it in items})
                        if DIAG_ENABLED:
                            det = up.deterministic_choice(evals, shape.item, item_properties) if len(uniq) > 1 else None
                            if len(uniq) > 1 and hasattr(llm, "state"):
                                obj_r, recs_r = build_records(evals, shape.item, item_properties, llm.state)
                                cdet = contextual_det_choice(obj_r, recs_r)
                                DIAG.set(ctx_records=recs_r, ctx_object=obj_r, ctx_det_index=cdet["index"],
                                         ctx_det_step=cdet["deciding_step"],
                                         ctx_det_tied_all=cdet["tied_under_all_priorities"], ctx_det_keys=cdet["keys"])
                            DIAG.set(shortlist_raw=[c[1]._prov for c in passing], shortlist_kept=[c[1]._prov for c in uniq],
                                     shortlist_policy="v2" if up.SHORTLIST_V2 else "v1")
                            DIAG.set(shortlist_before_dedup=len(passing), shortlist_n=len(uniq),
                                     shortlist=[{**up.candidate_features(e, shape.item, item_properties),
                                                 "score": float(e[1])} for e in evals],
                                     trigger=(">1 distinct rule-passing Q-ranked candidates" if len(uniq) > 1
                                              else "single distinct candidate"),
                                     selector_invoked=bool(len(uniq) > 1 and llm_for_choice is not None),
                                     det_index=(det["index"] if det else 0),
                                     det_step=(det["deciding_step"] if det else "single"),
                                     det_tied_all=(det["tied_under_all_priorities"] if det else False),
                                     chosen_index=0)
                        if len(uniq) > 1 and llm_for_choice is not None:
                            n_log = len(llm_for_choice.decision_log)
                            pl_sel = llm_for_choice.choose(evals, shape.item, item_properties, "Strategy")
                            for i_c, c in enumerate(uniq):
                                if c[1] is pl_sel:
                                    chosen = c[0]
                                    DIAG.set(chosen_index=i_c)
                            new_log = llm_for_choice.decision_log[n_log:]
                            DIAG.set(selector_fallback=not new_log,
                                     selector_reason=(new_log[-1].get("reason") if new_log else "fallback to candidate A"))
                            info["llm_choices"] += 1
                    elif DIAG_ENABLED:
                        DIAG.set(shortlist_n=1, trigger="none (REF5_L1: first rule-passing candidate)")
                    rec["sem_s"] += time.perf_counter() - t_sem   # rules + context + LLM (LLM also in llm_total_s)

                # --- execute exactly like binPhy.step ---
                t0 = time.perf_counter()
                rot, lx, ly = cands[chosen][0:3].astype(int)
                targetFLB = np.round((lx * RES_A, ly * RES_A, bin_dim[2]), 6)
                ext = shape.meshes[rot].extents
                ok_pre = not (np.round(targetFLB[0] + ext[0] - bin_dim[0], 6) > 0 or
                              np.round(targetFLB[1] + ext[1] - bin_dim[1], 6) > 0)
                if not ok_pre:
                    info["no_candidate"] += 1
                    rec["physics_s"] += time.perf_counter() - t0
                    continue
                bid = interface.addObject(shape.name, targetFLB=targetFLB,
                                          rotation=list(QUATS[int(rot)]),
                                          linearDamping=0.5, angularDamping=0.5)
                interface.adjustHeight(bid, float(space.posZmap[rot, lx, ly]))
                st = {"item_id": shape.item.id, "rot": int(rot),
                      "planned_flb": [round(float(lx * RES_A), 5), round(float(ly * RES_A), 5),
                                      round(float(space.posZmap[rot, lx, ly]), 5)],
                      "accepted": _stage_pose(shape, interface, bid)}
                succ, sim_ok = interface.simulateToQuasistatic(givenId=bid, linearTol=0.01,
                                                               angularTol=0.01)
                st["in_loop_settled"] = _stage_pose(shape, interface, bid)
                st["in_loop_ok"] = bool(sim_ok)
                stages.append(st)
                if sim_ok:
                    space.shot_whole()
                    packed.append((shape, bid))
                    DIAG.set(placed=True)
                else:
                    DIAG.set(fell_out=True)
                    info["fell_out"] += 1
                    interface.objs.pop()
                    interface.removeBody(bid)
                rec["physics_s"] += time.perf_counter() - t0
                DIAG.set(step_s=round(time.perf_counter() - _tstep, 3))

        placements = [_placement_from_body(s, interface, b) for s, b in packed]
        # end-of-episode stage (IR-BPP native): containment of every retained body
        W, D, H = (float(v) for v in bin_dim)
        end = []
        for (s_, b_), pl in zip(packed, placements):
            lo, hi = _body_bounds(s_, interface, b_)
            out = max(0.0, float(-lo.min()), float(hi[0] - W), float(hi[1] - D), float(hi[2] - H))
            end.append({"item_id": s_.item.id, "lo": [round(float(v), 5) for v in lo],
                        "hi": [round(float(v), 5) for v in hi], "outside_m": round(out, 5),
                        "below_floor": bool(hi[2] < 0)})
        info["end_of_episode"] = end
    finally:
        interface.close()

    metrics = PackingMetrics(volume_utilization=0.0, weight_utilization=0.0, stability_score=0.0,
                             num_violations=0, total_items=len(items), packed_items=len(placements))
    res = PackingResult(status="completed", placements=placements, metrics=metrics,
                        containers_used=[container.id], computation_time=time.time() - t_start,
                        algorithm_used=f"IR-BPP[{weights_name}]" + (f"+{semantic}" if semantic else ""))
    res.ref5_info = info
    res.llm_stats = dict(llm.stats) if llm else {}
    res.llm_decisions = list(llm.decision_log) if llm else []
    return res
