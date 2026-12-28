"""
FAST_MODEL_TEST - how much faster can the CURRENT model run on this GPU,
and does it still find the same defects?

Standalone test (not a service). Uses the production model, weights and defect
rules. Writes only to its own output folder: no DB, no MQTT, no RESULT /
TRASH / live.json, nothing deleted.

What it does:
  1. stage times: where one GPU call spends its time today
  2. speed of each variant, back to back on frames already in memory
  3. defects of each variant on the same frames, compared with "current"

Variants:
  current     the model as it runs today
  ws-masks    masks only for white spots, the only class whose mask is used
              (live switch: SINGLE_WS_MASKS_ONLY=1)
  boxes300    300 candidate boxes per image instead of 1000
              (live switch: SINGLE_CANDIDATE_BOXES=300)
  light       both of the above
  tensorrt    the heavy network parts in TensorRT (test only, no live switch yet)
  tensorrt+light
Without TensorRT installed, the last two are skipped.

TensorRT runs the backbone, the region-proposal head and the box head. All
box selection, masks and rules stay the original Detectron2 / LOGIC code.

Run from SCRIPTS/ with the Logic service STOPPED (it needs the GPU alone):
    python3 FAST_MODEL_TEST.py <TRASH folder of one camera> [--n 800]

TensorRT goes into its own Python environment, so the packages the live
services use are not touched (needs a CUDA 12 build of torch, which the
script checks):
    python3 -m venv --system-site-packages ~/trt_test
    ~/trt_test/bin/pip install tensorrt-cu12==10.13.3.9.post1
    ~/trt_test/bin/python FAST_MODEL_TEST.py <folder>
Remove it with: rm -r ~/trt_test
The first run builds the TensorRT engines, which can take several minutes.
They are kept in the output folder for the next run.
"""

import argparse
import csv
import inspect
import os
import subprocess
import sys
import time

import cv2

import SINGLE_LIVE_LOGIC as S          # model, preprocessing, label builder (library use only)
from STRIP_PACK_TEST import defects, draw, match

L = S.L                                # production defect rules
torch = S.torch

try:
    import tensorrt as trt
except ImportError:
    trt = None

FEATURES = ("p2", "p3", "p4", "p5", "p6")


# =========================================================================
# TensorRT
# =========================================================================
class TrtRunner:
    """Runs one TensorRT engine on torch GPU tensors (no copy to the CPU)."""

    def __init__(self, engine_path, max_batch):
        self.max_batch = max_batch
        with open(engine_path, "rb") as f:
            self.engine = trt.Runtime(trt.Logger(trt.Logger.ERROR)).deserialize_cuda_engine(f.read())
        self.ctx = self.engine.create_execution_context()
        self.outputs = []                         # (name, shape without batch)
        for i in range(self.engine.num_io_tensors):
            name = self.engine.get_tensor_name(i)
            if self.engine.get_tensor_mode(name) == trt.TensorIOMode.OUTPUT:
                self.outputs.append((name, tuple(self.engine.get_tensor_shape(name))[1:]))
        self.outputs.sort()

    def __call__(self, x):
        """x: float32 N x ... on the GPU, 1 <= N <= max_batch. Outputs in name order."""
        x = x.contiguous()
        self.ctx.set_input_shape("x", tuple(x.shape))
        self.ctx.set_tensor_address("x", x.data_ptr())
        outs = []
        for name, shape in self.outputs:
            o = torch.empty((x.shape[0],) + shape, dtype=torch.float32, device=x.device)
            self.ctx.set_tensor_address(name, o.data_ptr())
            outs.append(o)
        # same stream as torch: ordered with the code before and after
        if not self.ctx.execute_async_v3(torch.cuda.current_stream().cuda_stream):
            raise RuntimeError("TensorRT execution failed")
        return outs


def build_runner(name, module, example, max_batch, out_dir, tag):
    """torch module -> ONNX -> FP16 TensorRT engine (cached) -> TrtRunner."""
    path = os.path.join(out_dir, f"{name}_{tag}_b{max_batch}.engine")
    if not os.path.exists(path):
        print(f"  building TensorRT engine '{name}' (can take several minutes)...", flush=True)
        onnx_path = path[:-7] + ".onnx"
        n_out = export_onnx(module, example, onnx_path)
        logger = trt.Logger(trt.Logger.ERROR)
        builder = trt.Builder(logger)
        network = builder.create_network(0)
        parser = trt.OnnxParser(network, logger)
        if not parser.parse_from_file(onnx_path):
            raise RuntimeError("ONNX not accepted: " + "; ".join(
                str(parser.get_error(i)) for i in range(parser.num_errors)))
        config = builder.create_builder_config()
        config.set_flag(trt.BuilderFlag.FP16)
        profile = builder.create_optimization_profile()
        rest = tuple(example.shape[1:])
        profile.set_shape("x", (1,) + rest, (max_batch,) + rest, (max_batch,) + rest)
        config.add_optimization_profile(profile)
        blob = builder.build_serialized_network(network, config)
        if blob is None:
            raise RuntimeError(f"TensorRT could not build '{name}'")
        with open(path + ".tmp", "wb") as f:
            f.write(blob)
        os.replace(path + ".tmp", path)
        os.remove(onnx_path)
        assert n_out == network.num_outputs
    return TrtRunner(path, max_batch)


def export_onnx(module, example, path):
    """Returns the number of outputs (named o00, o01, ... in order)."""
    with torch.no_grad():
        n_out = len(module(example))
    names = [f"o{i:02d}" for i in range(n_out)]
    kw = {"dynamo": False} if "dynamo" in inspect.signature(torch.onnx.export).parameters else {}
    torch.onnx.export(module, (example,), path, opset_version=17,
                      input_names=["x"], output_names=names,
                      dynamic_axes={n: {0: "n"} for n in ["x"] + names}, **kw)
    return n_out


class ImagePart(torch.nn.Module):
    """backbone + FPN + region-proposal head: normalised images -> flat tuple."""

    def __init__(self, model):
        super().__init__()
        self.backbone = model.backbone
        self.head = model.proposal_generator.rpn_head
        self.names = model.proposal_generator.in_features

    def forward(self, x):
        f = self.backbone(x)
        logits, deltas = self.head([f[n] for n in self.names])
        return tuple(f[n] for n in FEATURES) + tuple(logits) + tuple(deltas)


class BoxPart(torch.nn.Module):
    """box head + class/box predictor: ROI features -> (scores, deltas)."""

    def __init__(self, model):
        super().__init__()
        self.head = model.roi_heads.box_head
        self.pred = model.roi_heads.box_predictor

    def forward(self, x):
        return tuple(self.pred(self.head(x)))


class FastModel:
    """Swaps the heavy parts of the loaded model for TensorRT and back."""

    BOX_CHUNK = 2000             # ROI crops per box-head call

    def __init__(self, engine, input_shape, out_dir):
        self.model = engine.model
        self.half = engine.use_amp
        rh = self.model.roi_heads
        weights = engine.cfg.MODEL.WEIGHTS
        tag = f"{input_shape[1]}x{input_shape[2]}_{int(os.path.getmtime(weights))}"
        dev = engine.device
        self.batch = S.BATCH_SIZE
        self.image = build_runner("image", ImagePart(self.model).eval(),
                                  torch.zeros((2,) + tuple(input_shape), device=dev), self.batch, out_dir, tag)
        res = rh.box_pooler.output_size
        chans = self.model.backbone.output_shape()[rh.box_in_features[0]].channels
        self.box = build_runner("box", BoxPart(self.model).eval(),
                                torch.zeros((2, chans) + tuple(res), device=dev), self.BOX_CHUNK, out_dir, tag)
        self.levels = len(self.model.proposal_generator.in_features)
        self._rpn = None

    def _backbone(self, x):
        parts = [self.image(x[i:i + self.batch].float()) for i in range(0, len(x), self.batch)]
        outs = [torch.cat(p) if len(p) > 1 else p[0] for p in zip(*parts)]
        n = len(FEATURES)
        self._rpn = (outs[n:n + self.levels], outs[n + self.levels:])
        # same precision as the original path hands on under autocast
        return {k: (o.half() if self.half else o) for k, o in zip(FEATURES, outs)}

    def _rpn_head(self, _features):
        return self._rpn

    def _box_predict(self, x):
        if len(x) == 0:
            return self._orig_pred(self._orig_head(x))
        parts = [self.box(x[i:i + self.BOX_CHUNK].float()) for i in range(0, len(x), self.BOX_CHUNK)]
        return tuple(torch.cat(p) if len(p) > 1 else p[0] for p in zip(*parts))

    def __enter__(self):
        m = self.model
        self._orig_head = m.roi_heads.box_head.forward
        self._orig_pred = m.roi_heads.box_predictor.forward
        m.backbone.forward = self._backbone
        m.proposal_generator.rpn_head.forward = self._rpn_head
        m.roi_heads.box_head.forward = lambda x: x          # done in the predictor call
        m.roi_heads.box_predictor.forward = self._box_predict
        return self

    def __exit__(self, *exc):
        m = self.model
        for part in (m.backbone, m.proposal_generator.rpn_head, m.roi_heads.box_head, m.roi_heads.box_predictor):
            del part.forward                                # back to the class method


# =========================================================================
# Measuring
# =========================================================================
def sync(engine):
    if engine.device.type == "cuda":
        torch.cuda.synchronize()


def stage_times(engine, batches):
    """ms per image for each stage of the current model."""
    m = engine.model
    spots = [("backbone + FPN", m.backbone, "forward"),
             ("region proposals", m.proposal_generator, "forward"),
             ("box head", m.roi_heads, "_forward_box"),
             ("mask head", m.roi_heads, "_forward_mask")]
    acc = {name: 0.0 for name, _, _ in spots}

    def timed(name, fn):
        def run(*a, **k):
            sync(engine)
            t0 = time.time()
            out = fn(*a, **k)
            sync(engine)
            acc[name] += time.time() - t0
            return out
        return run

    for name, obj, attr in spots:
        setattr(obj, attr, timed(name, getattr(obj, attr)))
    total, n = 0.0, 0
    try:
        for imgs, rs in batches:
            sync(engine)
            t0 = time.time()
            engine.infer(imgs, rs)
            sync(engine)
            total += time.time() - t0
            n += len(imgs)
    finally:
        for _, obj, attr in spots:
            delattr(obj, attr)
    acc["rest (upload, full-size masks, copy back)"] = total - sum(acc.values())
    return {k: 1000 * v / n for k, v in acc.items()}, 1000 * total / n


def ask_gpu(query):
    try:
        out = subprocess.run(["nvidia-smi", f"--id={S.GPU_ID}", query, "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
    return [x.strip() for x in out.stdout.splitlines() if x.strip()]


def other_programs():
    """Compute programs of others on this GPU (e.g. the Logic service)."""
    return [x for x in ask_gpu("--query-compute-apps=pid,name,used_memory") if not x.startswith(f"{os.getpid()},")]


def gpu_state():
    state = "; ".join(ask_gpu("--query-gpu=pstate,clocks.sm,clocks.max.sm,power.draw,temperature.gpu")) or "unknown"
    others = other_programs()
    return f"{state} | " + ("ALSO RUNNING: " + "; ".join(others) if others else "no other compute program")


def input_shape(engine, imgs, rs):
    """(C, H, W) the backbone really gets, after padding."""
    got = []
    h = engine.model.backbone.register_forward_pre_hook(lambda _m, a: got.append(tuple(a[0].shape[1:])))
    try:
        engine.infer(imgs, rs)
    finally:
        h.remove()
    return got[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--n", type=int, default=800, help="frames to test, spread over the coil")
    ap.add_argument("--skip", type=int, default=400,
                    help="leave out the first frames (older CAPTURE saved ~300 frames from before START)")
    ap.add_argument("--boxes", type=int, default=300, help="candidate boxes per image for the 'boxes' variant")
    ap.add_argument("--secs", type=float, default=6, help="seconds per speed measurement")
    ap.add_argument("--share-gpu", action="store_true",
                    help="run although another program uses the GPU (speeds are then wrong, and it is slowed down)")
    ap.add_argument("--iou", type=float, default=0.5, help="overlap that counts as the same defect")
    ap.add_argument("--out", help="output folder (default DEBUGS/TEMP_IMG/FAST_MODEL)")
    args = ap.parse_args()

    others = other_programs()
    if others and not args.share_gpu:
        print("Another program is using the GPU: " + "; ".join(others))
        print("The speeds would be wrong and that program would be slowed down.")
        print("Stop Logic in MANAGE when no coil is running, then start this test again.")
        return 1

    files = sorted((f for f in os.listdir(args.folder) if f.lower().endswith((".jpg", ".jpeg", ".png"))),
                   key=S.frame_key)
    files = files[args.skip:] if len(files) > args.skip else files
    if not files:
        print(f"No images in {args.folder}")
        return 1
    files = files[::max(1, len(files) // args.n)][:args.n]
    out_dir = args.out or os.path.join(L.BASE_FILE_PATH, "DEBUGS", "TEMP_IMG", "FAST_MODEL")
    os.makedirs(out_dir, exist_ok=True)

    engine = S.BatchedMaskRCNN()
    rpn = engine.model.proposal_generator
    topk = rpn.post_nms_topk[False]               # False = inference
    engine.ws_masks_only = False
    B = S.BATCH_SIZE

    def load(names):
        got = [(f, cv2.imread(os.path.join(args.folder, f))) for f in names]
        got = [(f, im) for f, im in got if im is not None]
        return [f for f, _ in got], [im for _, im in got], [engine.preprocess(im) for _, im in got]

    _, w_imgs, w_rs = load(files[:B])
    shape = input_shape(engine, w_imgs, w_rs)
    print(f"\n{len(files)} frames, model input {shape[2]}x{shape[1]}, batch {B}, FP16={engine.use_amp}, "
          f"{topk} candidate boxes per image")

    # ---- 1. stages ----
    batches = [(im, rs) for _, im, rs in (load(files[i:i + B]) for i in range(0, min(len(files), 10 * B), B))]
    engine.infer(*batches[0])
    stages, total = stage_times(engine, batches)
    del batches
    print("\nWHERE THE TIME GOES (current model, ms per image)")
    for k, v in stages.items():
        print(f"  {k:<44}{v:7.2f}  {100 * v / total:4.0f}%")
    print(f"  {'total':<44}{total:7.2f}")

    # ---- TensorRT ----
    fast = None
    if trt is None:
        print("\nTensorRT is not installed in this Python: testing without it (see the top of this file).")
    elif engine.device.type != "cuda" or not str(torch.version.cuda).startswith("12"):
        print(f"\nTensorRT skipped: it needs torch built for CUDA 12, this one has {torch.version.cuda}.")
    else:
        print(f"\nTensorRT {trt.__version__}")
        try:
            fast = FastModel(engine, shape, out_dir)
        except Exception as e:
            print(f"  TensorRT could not be prepared, testing without it: {e}")

    # name -> (TensorRT, masks only for shape classes, candidate boxes)
    variants = {"current": (False, False, topk),
                "ws-masks": (False, True, topk),
                f"boxes{args.boxes}": (False, False, args.boxes),
                "light": (False, True, args.boxes)}
    if fast is not None:
        variants["tensorrt"] = (True, False, topk)
        variants["tensorrt+light"] = (True, True, args.boxes)

    def run(name, imgs, rs):
        use_trt, ws_only, boxes = variants[name]
        engine.ws_masks_only = ws_only
        rpn.post_nms_topk[False] = boxes
        try:
            if use_trt:
                with fast:
                    return engine.infer(imgs, rs)
            return engine.infer(imgs, rs)
        finally:
            engine.ws_masks_only = False
            rpn.post_nms_topk[False] = topk

    # ---- 2. speed: no disk or CPU work in between, so the GPU stays at full clock ----
    print(f"\nSPEED: {args.secs:.0f} s per variant, twice", flush=True)
    pick = files[::max(1, len(files) // (8 * B))][:8 * B]
    batches = [b[1:] for b in (load(pick[i:i + B]) for i in range(0, len(pick), B)) if b[1]]
    speed = {v: [] for v in variants}
    for order in (list(variants), list(variants)[::-1]):
        for name in order:
            t_warm = time.time()
            while time.time() - t_warm < args.secs / 3:
                run(name, *batches[0])
            sync(engine)
            n, t0 = 0, time.time()
            while time.time() - t0 < args.secs:
                for imgs, rs in batches:
                    run(name, imgs, rs)
                    n += len(imgs)
            sync(engine)
            speed[name].append(n / (time.time() - t0))
            if name == "current":
                print("  GPU now: " + gpu_state(), flush=True)
    del batches

    # ---- 3. defects on the same frames ----
    tot = {v: {} for v in variants}               # variant -> class -> [same, missing, extra]
    dscore = {v: [] for v in variants}
    rows, n_done, n_draw = [], 0, {v: 0 for v in variants}
    for i in range(0, len(files), B):
        names, imgs, rs = load(files[i:i + B])
        if not imgs:
            continue
        ref = None
        for name in variants:
            found = [defects(r, im) for r, im in zip(run(name, imgs, rs), imgs)]
            if ref is None:
                ref = found
            for f, im, a, b in zip(names, imgs, ref, found):
                pairs, missing, extra = match(a, b, args.iou)
                dscore[name] += [abs(x[5] - y[5]) for x, y in pairs]
                for ds, col in (([x for x, _ in pairs], 0), (missing, 1), (extra, 2)):
                    for d in ds:
                        tot[name].setdefault(d[0], [0, 0, 0])[col] += 1
                        if col:
                            rows.append([f, name, ("same", "missing", "extra")[col], *d])
                if (missing or extra) and n_draw[name] < 40:
                    n_draw[name] += 1
                    draw(im, a, b, 0, im.shape[0] - 1, os.path.join(out_dir, f"diff_{name}_{f}"), tag_b=name)
        n_done += len(imgs)
        print(f"  {n_done}/{len(files)} frames", end="\r", flush=True)

    with open(os.path.join(out_dir, "fast_model.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["frame", "variant", "result", "class", "x1", "y1", "x2", "y2", "score_pct"])
        w.writerows(rows)

    fps = {v: sum(x) / len(x) for v, x in speed.items()}
    n_ref = sum(c[0] for c in tot["current"].values())
    print(f"\n\nRESULT (defects: {n_done} frames compared with the current model, production rules)")
    print(f"  {'variant':<16}{'images/s':>9}  {'(two runs)':<15}{'speed-up':>9}{'same':>8}{'missing':>9}{'extra':>7}{'score change':>14}")
    for name in variants:
        same, missing, extra = (sum(c[k] for c in tot[name].values()) for k in range(3))
        ds = f"{sum(dscore[name]) / len(dscore[name]):.1f}" if dscore[name] else "-"
        runs = "(" + " / ".join(f"{x:.1f}" for x in speed[name]) + ")"
        print(f"  {name:<16}{fps[name]:>9.1f}  {runs:<15}{fps[name] / fps['current']:>8.2f}x"
              f"{same:>8}{missing:>9}{extra:>7}{ds:>14}")
    for name in list(variants)[1:]:
        for cls, c in sorted(tot[name].items()):
            if c[1] or c[2]:
                print(f"    {name}: {L.DEFECT_CONFIG[cls]['name']} same {c[0]}, missing {c[1]}, extra {c[2]}")
    if n_ref < 100:
        print(f"\n  Only {n_ref} defects in these frames: too few to judge accuracy. Use more frames or another coil.")
    print("\n  images/s is the GPU call alone. A live coil runs slower than this.")
    print(f"  Changed defects: {out_dir}/fast_model.csv, pictures diff_*.jpg (first 40 per variant)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
