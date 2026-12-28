"""
SINGLE_LIVE_LOGIC - ONE service, ONE model, all inference.

Replaces LOGIC_LIVE.py + LOGIC_ORPHAN.py (run only this one).

Why: the split services ran 2 + up to 6 Mask R-CNN copies, each fed by its
own 24+24+24 CPU threads, with no OpenCV/PyTorch thread limits on a
64-thread box. Measured result: ~2-3.5 s of model time and ~8 s total per
frame (0.12 fps per model). This service does the opposite:

  - ONE model on the GPU, fed in BATCHES (default 8 frames per GPU call)
  - frame decode + resize in parallel CPU workers (was inside the model
    lock, one frame at a time); resize is the SAME detectron2/PIL code as
    DefaultPredictor, so the model sees bit-identical input
  - only box/score/class + white-spot mask crops come back to the CPU
    (was: every full-resolution mask, ~100 MB per frame)
  - each JPEG decoded ONCE (trash copy is a hard link to the capture file)
  - live frames arrive as FILE NAMES from CAPTURE (MQTT taloja/frames) and are
    fed continuously; the folder scan stays as a safety net for lost messages
  - more than one GPU: SINGLE_GPU_IDS=0,1 starts one worker process per entry
    (repeat an id, e.g. 0,0, for two workers on one GPU). Each frame goes to
    the least busy worker, so unequal GPUs share the load by speed. Rules,
    JSON, DB and dashboard output stay in this one service.
  - small, fixed thread pools; cv2 / torch / BLAS CPU threads capped

Scheduling (single GPU queue):
  1. LIVE coil first, always (MQTT start/stop, same topics as before)
  2. when the live coil is caught up, or no coil is running, the backlog
     (orphan cycle folders in RAW_IMG) is processed in small slices
     (BACKLOG_SLICE frames), so a live coil never waits longer than one slice
  3. a new START while the previous coil is still draining: the old coil
     moves to the backlog with its progress kept; the new coil becomes live

Outputs are the SAME as before (reused from LOGIC.py, imported as a library):
  - per-cycle JSON in DEBUGS/RESULT/<date>/<uid>/<uid>_defect_data.json
  - DEFECTS_HISTORY row, live.json (live coil only), ui/logic + health MQTT
  - TRASH copies, raw folder deleted after finalize
  - <cam>_debug.jpg: annotated live frame for the dashboard Camera Feed,
    updated with live.json (defect frames shown at once)
  - defect rules: LOGIC.process_labels (thresholds, scoring length gate,
    white-spot shape gate, dedup) - unchanged

Run (from SCRIPTS/):
    python3 SINGLE_LIVE_LOGIC.py                       # the service
    python3 SINGLE_LIVE_LOGIC.py --bench <jpg folder>  # speed test, writes nothing
    python3 SINGLE_LIVE_LOGIC.py --bench <jpg folder> --compare 30
        # also runs the OLD per-frame path on 30 frames and reports whether
        # both paths find the same defects
"""

import os

# ---- CPU thread caps: MUST be set before numpy / cv2 / torch are imported ----
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_v, "2")
# LOGIC.py starts its own trash-saver pool at import; this service has its own
# in-memory saver, so keep LOGIC's pool minimal. LOGIC's [DBG] trace off.
os.environ.setdefault("SAVE_WORKERS", "1")
os.environ.setdefault("SAVE_QUEUE_MAX", "8")
os.environ.setdefault("DEBUG_PARALLEL", "0")

import sys
import json
import time
import ctypes
import shutil
import signal
import argparse
import itertools
import multiprocessing
import threading
import traceback

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from queue import Queue, Full
from threading import Lock

import cv2
import numpy as np

cv2.setNumThreads(1)

import torch

torch.set_num_threads(int(os.environ.get("TORCH_CPU_THREADS", "4")))

from detectron2.config import get_cfg
from detectron2.modeling import build_model
from detectron2.checkpoint import DetectionCheckpointer
from detectron2.modeling.postprocessing import detector_postprocess
import detectron2.data.transforms as T

import LOGIC as L                       # library: rules, JSON, DB, live.json

from DEPENDANT.MQTT import MQTT
from DEPENDANT.LOGGING import initializeLogger
from DEPENDANT.INFERENCE import WS_MASK_PASSTHROUGH, WS_SHAPE_CLASSES
from DEPENDANT import WS_SHAPE as WSS

logger = initializeLogger("SINGLE_LIVE_LOGIC", LOGS_PATH=L.LOGS_PATH)


# =========================================================================
# Tuning (env-overridable from MANAGE.py)
# =========================================================================
MODEL_TAG        = os.environ.get("SINGLE_MODEL_TAG", "taloja1")
GPU_ID           = int(os.environ.get("SINGLE_GPU_ID", "0"))
# one inference worker process per entry; empty = infer in this process on GPU_ID
GPU_IDS          = [int(g) for g in os.environ.get("SINGLE_GPU_IDS", "").split(",") if g.strip()]
INFER_FP16       = os.environ.get("INFER_FP16", "1") == "1"   # same default as before
BATCH_SIZE       = int(os.environ.get("SINGLE_BATCH", "8"))       # frames per GPU call
# Faster inference, OFF by default. Check both with FAST_MODEL_TEST.py first.
#   SINGLE_WS_MASKS_ONLY=1   compute masks only for the classes that use them
#                            (WS_SHAPE_CLASSES); boxes and scores are unaffected
#   SINGLE_CANDIDATE_BOXES=N candidate boxes per image (0 = model default, 1000)
WS_MASKS_ONLY    = os.environ.get("SINGLE_WS_MASKS_ONLY", "0") == "1"
CANDIDATE_BOXES  = int(os.environ.get("SINGLE_CANDIDATE_BOXES", "0"))
DECODE_WORKERS   = int(os.environ.get("SINGLE_DECODE_WORKERS", "8"))
POST_WORKERS     = int(os.environ.get("SINGLE_POST_WORKERS", "4"))
TRASH_WORKERS    = int(os.environ.get("SINGLE_TRASH_WORKERS", "6"))
TRASH_QUEUE_MAX  = int(os.environ.get("SINGLE_TRASH_QUEUE", "64"))   # x ~15 MB each
# TRASH copy = hard link to the CAPTURE JPEG (same bytes, no re-encode, no
# extra disk space) when SAVE_SCALE == 1. The old q100 3-channel re-encode was
# ~1.8x larger than the capture file and added nothing (source is already q95).
# Set TRASH_HARDLINK=0 to restore the re-encode. Falls back automatically if
# RAW_IMG and TRASH are on different filesystems.
TRASH_HARDLINK   = os.environ.get("TRASH_HARDLINK", "1") == "1"
BACKLOG_SLICE    = int(os.environ.get("SINGLE_BACKLOG_SLICE", "64")) # backlog frames per pass
FILE_SETTLE_SECS = float(os.environ.get("SINGLE_FILE_SETTLE", "1.0"))  # skip files younger than this (mid-write)
# folder rescan of the live coil: safety net when CAPTURE announces its frames,
# the only source of frames when it does not (older CAPTURE.py)
RESCAN_SECS      = float(os.environ.get("SINGLE_RESCAN", "2.0"))
SCAN_SECS        = 0.3
NOTICE_TOPIC     = "taloja/frames"
STOP_GRACE_SECS  = float(os.environ.get("SINGLE_STOP_GRACE", "2.0"))   # after STOP, wait for last files
ORPHAN_IDLE_SECS = float(os.environ.get("ORPHAN_IDLE_SECS", "30"))
ORPHAN_SCAN_SECS = float(os.environ.get("ORPHAN_SCAN_INTERVAL", "15"))
STATUS_EVERY     = float(os.environ.get("SINGLE_STATUS_EVERY", "30"))

# ---- live dashboard image (DEBUGS/TEMP_IMG/TALOJA/<cam>_debug.jpg) ----
# Updated from the LIVE coil as frames are processed (alongside live.json):
#   - a frame WITH defects is shown at once (at most every LIVE_IMG_DEFECT_GAP s)
#   - a clean frame at most every LIVE_IMG_INTERVAL s, but never sooner than
#     LIVE_IMG_HOLD_DEFECT s after a defect frame (so defects stay visible)
# Written atomically (tmp + rename), so the browser never gets half a JPEG.
LIVE_IMG_INTERVAL    = float(os.environ.get("LIVE_IMG_INTERVAL", "1.0"))
LIVE_IMG_DEFECT_GAP  = float(os.environ.get("LIVE_IMG_DEFECT_GAP", "0.5"))
LIVE_IMG_HOLD_DEFECT = float(os.environ.get("LIVE_IMG_HOLD_DEFECT", "2.0"))
LIVE_IMG_SCALE       = float(os.environ.get("LIVE_IMG_SCALE", "1"))   # 2448x2048 -> 1224x1024
LIVE_IMG_QUALITY     = int(os.environ.get("LIVE_IMG_QUALITY", "100"))
LOOP_SLEEP       = 0.3
LIVE_SLEEP       = 0.02       # idle wait while a coil is live

# Model files - MUST match LOGIC._build_model
MODEL_CONFIG = os.path.join(L.MODEL_DIR, "configs/COCO-InstanceSegmentation/mask_rcnn_R_50_FPN_3x.yaml")
MODEL_FOLDER = os.path.join(L.MODEL_DIR, "TALOJA_MODEL_23OCT")
MODEL_FILE   = "model_final.pth"
CLASS_JSON   = os.path.join(L.MODEL_DIR, "TALOJA_MODEL_23OCT/TALOJA_MODEL_23OCT.json")
SCORE_THRESH = 0.50


# =========================================================================
# Batched Mask R-CNN
# =========================================================================
class BatchedMaskRCNN:
    """
    Same model, weights, thresholds and preprocessing as MASKRCNN /
    DefaultPredictor, but N frames per GPU call.

    preprocess() is DefaultPredictor's exact preprocessing (same
    ResizeShortestEdge transform, same PIL resize), run by the decode
    workers in parallel; infer() only uploads + runs the model.
    --compare checks old and new paths give the same detections.
    """

    def __init__(self, tag=MODEL_TAG, device=None):
        self.tag = tag
        if device is None:
            device = f"cuda:{GPU_ID}" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        if self.device.type == "cuda":
            torch.cuda.set_device(self.device)
            torch.backends.cudnn.benchmark = True

        with open(CLASS_JSON, "r") as f:
            label_map = json.load(f)
        self.class_array = np.array(list(label_map.values()))
        # what the model can output vs what process_labels maps (silent-drop check)
        logger.info(f"model classes ({os.path.basename(CLASS_JSON)}): {label_map}")
        logger.info(f"rules: WS_REJECT_MODE={L.WS_REJECT_MODE} WS_SHAPE_CLASSES={sorted(WS_SHAPE_CLASSES)} "
                    f"SCORING_MIN_LEN_MM={L.SCORING_MIN_LEN_MM} DEDUP_OVERLAP={L.DEDUP_OVERLAP} "
                    f"DEDUP_CROSS_CLASS={L.DEDUP_CROSS_CLASS}")
        ws_msg = (f"white spot: reject->{L.WS_REJECT_MODE} score={'on' if WSS.WS_SCORE_ENABLED else 'OFF'} "
                  f"formula={WSS.WS_SCORE_FORMULA} thr={WSS.WS_SCORE_THRESHOLD} "
                  f"ar_max={WSS.WS_AR_MAX}/{WSS.WS_AR_MAX_CLEAN} "
                  f"max_area_mm2={WSS.WS_MAX_AREA_MM2 or 'OFF'}")
        logger.info(ws_msg)
        print(ws_msg, flush=True)
        if WSS.WS_SCORE_ENABLED and WSS.WS_MAX_AREA_MM2 <= 0:
            logger.warning("white spot SIZE gate is OFF (WS_MAX_AREA_MM2=0)")

        cfg = get_cfg()
        cfg.TEST.DETECTIONS_PER_IMAGE = 20
        cfg.merge_from_file(MODEL_CONFIG)
        cfg.MODEL.DEVICE = str(self.device)
        cfg.MODEL.ROI_HEADS.NUM_CLASSES = len(label_map)
        cfg.OUTPUT_DIR = MODEL_FOLDER
        cfg.MODEL.WEIGHTS = os.path.join(MODEL_FOLDER, MODEL_FILE)
        cfg.MODEL.ROI_HEADS.SCORE_THRESH_TEST = SCORE_THRESH
        self.cfg = cfg

        self.model = build_model(cfg)
        self.model.eval()
        DetectionCheckpointer(self.model).load(cfg.MODEL.WEIGHTS)

        self.ws_masks_only = WS_MASKS_ONLY and WS_MASK_PASSTHROUGH
        self.mask_classes = [i for i, c in enumerate(self.class_array)
                             if str(c).upper() in WS_SHAPE_CLASSES]
        if CANDIDATE_BOXES > 0:
            self.model.proposal_generator.post_nms_topk[False] = CANDIDATE_BOXES   # False = inference

        self.min_size = cfg.INPUT.MIN_SIZE_TEST
        self.max_size = cfg.INPUT.MAX_SIZE_TEST
        self.flip_rgb = cfg.INPUT.FORMAT == "RGB"
        self.use_amp = INFER_FP16 and self.device.type == "cuda"
        # identical to DefaultPredictor.__init__ / __call__
        self.aug = T.ResizeShortestEdge([self.min_size, self.min_size], self.max_size)

    def preprocess(self, img):
        """DefaultPredictor.__call__ preprocessing, CPU, thread-safe.
        Returns the resized HxWx3 uint8 array the model will see."""
        if self.flip_rgb:
            img = img[:, :, ::-1]
        return self.aug.get_transform(img).apply_image(img)

    def _to_input(self, img, resized):
        h, w = img.shape[:2]
        t = torch.from_numpy(np.ascontiguousarray(resized)).to(self.device, non_blocking=True)
        # == torch.as_tensor(image.astype("float32").transpose(2, 0, 1))
        t = t.permute(2, 0, 1).float()
        return {"image": t, "height": h, "width": w}

    def _run_masks_for_shape_classes(self, inputs):
        """GeneralizedRCNN.inference, but the mask head and the full-size mask
        only run for detections whose mask is used. Result per image:
        all detections (no masks), and those of the shape classes with masks."""
        m = self.model
        images = m.preprocess_image(inputs)
        features = m.backbone(images.tensor)
        proposals, _ = m.proposal_generator(images, features, None)
        found = m.roi_heads._forward_box(features, proposals)
        shaped = []
        for inst in found:
            use = torch.zeros_like(inst.pred_classes, dtype=torch.bool)
            for c in self.mask_classes:
                use |= inst.pred_classes == c
            shaped.append(inst[use])
        if any(len(x) for x in shaped):
            shaped = m.roi_heads._forward_mask(features, shaped)
        return [{"instances": detector_postprocess(a, d["height"], d["width"]),
                 "shaped": detector_postprocess(b, d["height"], d["width"])}
                for a, b, d in zip(found, shaped, inputs)]

    @torch.inference_mode()
    def infer(self, imgs, resized=None):
        """imgs: list of HxWx3 uint8 BGR (full size). resized: matching
        preprocess() outputs (computed here if not given). Returns one 'raw'
        per image: (boxes Nx4 float32 [x1,y1,x2,y2], scores N, class_names N,
        crops: list of None | (x1, y1, uint8 mask crop) for shape classes)."""
        if resized is None:
            resized = [self.preprocess(im) for im in imgs]
        inputs = [self._to_input(im, rs) for im, rs in zip(imgs, resized)]
        with torch.autocast("cuda", dtype=torch.float16, enabled=self.use_amp):
            outs = self._run_masks_for_shape_classes(inputs) if self.ws_masks_only else self.model(inputs)

        raws = []
        for out, im in zip(outs, imgs):
            inst = out["instances"]
            n = len(inst)
            boxes = inst.pred_boxes.tensor.float().cpu().numpy()
            scores = inst.scores.float().cpu().numpy()
            classes = inst.pred_classes.cpu().numpy()
            names = self.class_array[classes] if n else self.class_array[:0]

            crops = [None] * n
            masked = out.get("shaped", inst)
            if WS_MASK_PASSTHROUGH and n and masked.has("pred_masks"):
                H, W = im.shape[:2]
                shape_rows = [i for i in range(n) if str(names[i]).upper() in WS_SHAPE_CLASSES]
                for k, i in enumerate(shape_rows):
                    if masked is inst:
                        k = i               # masks of all detections, not only the shape classes
                    # same int() truncation as INFERENCE.run_inference
                    x1 = max(0, int(boxes[i, 0])); x2 = min(W - 1, int(boxes[i, 2]))
                    y1 = max(0, int(boxes[i, 1])); y2 = min(H - 1, int(boxes[i, 3]))
                    if x2 <= x1 or y2 <= y1:
                        continue
                    sub = masked.pred_masks[k, y1:y2 + 1, x1:x2 + 1]
                    crops[i] = (x1, y1, sub.to("cpu").numpy().astype(np.uint8))
            raws.append((boxes, scores, names, crops))
        del outs, inputs
        return raws


def build_labels(raw):
    """raw -> the exact label tuples MASKRCNN.run_inference returns:
    (score, ys, ye, xs, xe, class_name, cy, cx, [w, h], polygon|None)."""
    boxes, scores, names, crops = raw
    if len(scores) == 0:
        return []
    xs = boxes[:, 0].astype(int)
    ys = boxes[:, 1].astype(int)
    xe = boxes[:, 2].astype(int)
    ye = boxes[:, 3].astype(int)
    cx = ((xs + xe) * 0.5).astype(int)
    cy = ((ys + ye) * 0.5).astype(int)
    wh = np.stack([(xe - xs), (ye - ys)], axis=1).tolist()

    polys = [None] * len(names)
    for i, c in enumerate(crops):
        if c is None:
            continue
        try:
            x1, y1, sub = c
            cnts, _ = cv2.findContours(sub, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not cnts:
                continue
            cc = max(cnts, key=cv2.contourArea)
            cc[:, :, 0] += x1
            cc[:, :, 1] += y1
            polys[i] = cc.reshape(-1, 2).tolist()
        except Exception:
            polys[i] = None

    return list(zip(scores, ys, ye, xs, xe, names, cy, cx, wh, polys))


# =========================================================================
# Frame discovery
# =========================================================================
def frame_key(name):
    """Capture order: CAPTURE names frames ...__<counter>__<timestamp>.jpg"""
    try:
        return (int(name.split("__")[2]), name)
    except Exception:
        return (10 ** 12, name)


def frame_rank(name, default):
    """Frame number within the coil = CAPTURE's counter. Taken from the name so
    it does not depend on the order in which files are saved or found."""
    k = frame_key(name)[0]
    return k if k < 10 ** 12 else default


def frame_meta(name):
    """(diameter, eg_setpoint, distance) from the CAPTURE file name."""
    try:
        meta = name.split("__")[1].split("_")
        return meta[0], meta[2], meta[4]
    except Exception:
        return "0", "0", "0"


class Job:
    """One cycle folder being processed (live coil or backlog/orphan)."""

    def __init__(self, uid, live, mqtt_triggered=True):
        self.uid = uid
        self.live = live                    # currently THE live coil
        self.started_as_live = live
        self.mqtt_triggered = mqtt_triggered
        self.base_path = os.path.join(L.RAW_PATH, L.LOCATION, uid)
        try:
            self.date_str = uid.split("_")[1][:8]
            datetime.strptime(self.date_str, "%Y%m%d")
        except Exception:
            self.date_str = datetime.now().strftime("%Y%m%d")

        self.conn = L.getDBconn()
        try:
            self.coil_id = L.get_coil_id_from_millruns(self.conn, uid)
        except Exception:
            self.coil_id = ""

        self.lock = Lock()
        self.results = []
        self.summary = {
            "cycle_uid": uid, "coil_id": self.coil_id,
            "total_frames": 0, "total_defects": 0,
            "defect_frames": 0, "total_defective_frames": 0,
            "O": 0, "W": 0, "S": 0, "D": 0, "C": 0,
        }
        self.seen = {}                      # cam -> set(names queued)
        self.next_rank = {}                 # cam -> next rank
        self.pending = deque()              # (cam, cam_path, rank, name)
        self.unsettled = 0                  # files still too new to read
        self.announced = False              # CAPTURE sends file names for this coil
        self.last_scan = 0.0
        self.stopped = False
        self.stop_time = 0.0
        self.t_start = time.time()
        self.last_new = time.time()         # last time a new file appeared
        self.done = 0
        self.defect_dirty = False
        self.last_ui = 0.0
        self.last_img = 0.0                 # last live dashboard image
        self.last_defect_img = 0.0          # last live image that had defects

    def announce(self, cam, names):
        """Queue frames CAPTURE says are completely written."""
        self.announced = True
        self.last_new = time.time()
        cam_path = os.path.join(self.base_path, cam)
        seen = self.seen.setdefault(cam, set())
        for name in names:
            if name in seen:
                continue
            seen.add(name)
            rank = frame_rank(name, self.next_rank.get(cam, 1))
            self.next_rank[cam] = max(self.next_rank.get(cam, 1), rank + 1)
            self.pending.append((cam, cam_path, rank, name))

    def scan_due(self):
        every = RESCAN_SECS if self.announced and not self.stopped else SCAN_SECS
        return time.time() - self.last_scan >= every

    def discover(self, settle=FILE_SETTLE_SECS):
        """Queue new frames found in the folder, in capture order. Files
        younger than `settle` may still be mid-write (older CAPTURE.py writes
        in place) and are left for the next pass."""
        self.last_scan = time.time()
        self.unsettled = 0
        if not os.path.isdir(self.base_path):
            return 0
        added = 0
        now = time.time()
        for cam in sorted(os.listdir(self.base_path)):
            cam_path = os.path.join(self.base_path, cam)
            if not os.path.isdir(cam_path):
                continue
            seen = self.seen.setdefault(cam, set())
            try:
                new = [n for n in os.listdir(cam_path)
                       if n not in seen and not n.endswith(".tmp")]
            except OSError:
                continue
            if not new:
                continue
            self.last_new = now
            new.sort(key=frame_key)
            rank = self.next_rank.get(cam, 1)
            for i, name in enumerate(new):
                if settle > 0:
                    try:
                        if now - os.path.getmtime(os.path.join(cam_path, name)) < settle:
                            self.unsettled += len(new) - i
                            break
                    except OSError:
                        continue
                seen.add(name)
                rank = frame_rank(name, rank)
                self.pending.append((cam, cam_path, rank, name))
                rank += 1
                added += 1
            self.next_rank[cam] = max(self.next_rank.get(cam, 1), rank)
        return added

    def take(self, n):
        out = []
        while self.pending and len(out) < n:
            out.append(self.pending.popleft())
        return out


# =========================================================================
# Pipeline: decode -> GPU batch -> defect rules -> trash copy
# =========================================================================
class Pipeline:
    """Everything that is done per frame and needs no shared state. Runs in
    the service process, or once in each GPU worker process."""

    def __init__(self, engine):
        self.engine = engine
        self.decode_pool = ThreadPoolExecutor(DECODE_WORKERS, thread_name_prefix="decode")
        self.post_pool = ThreadPoolExecutor(POST_WORKERS, thread_name_prefix="post")
        self.trash_q = Queue(maxsize=TRASH_QUEUE_MAX)
        for i in range(TRASH_WORKERS):
            threading.Thread(target=self._trash_worker, name=f"trash-{i}", daemon=True).start()

    # ---- trash copies (hard link; re-encode is the fallback) ----
    def _trash_worker(self):
        while True:
            img, path = self.trash_q.get()
            try:
                L.save_small_compressed(img, path)
            except Exception:
                logger.error(f"trash save failed {path}: {traceback.format_exc()}")
            finally:
                self.trash_q.task_done()

    def _link_trash(self, src, dst):
        """Hard-link the capture file into TRASH. True on success; False means
        the caller should use the old re-encode path."""
        if not TRASH_HARDLINK or (L.SAVE_SCALE and L.SAVE_SCALE != 1.0):
            return False
        tmp = f"{dst}.lnk{threading.get_ident()}"
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.link(src, tmp)
            os.replace(tmp, dst)            # atomic; overwrites like the old save did
            return True
        except OSError as e:
            try:
                os.remove(tmp)
            except OSError:
                pass
            if not getattr(self, "_link_warned", False):
                self._link_warned = True
                logger.warning(f"TRASH hard link failed ({e}); falling back to re-encode. "
                               f"src={src} dst={dst}")
            return False

    def _queue_trash(self, img, path):
        try:
            self.trash_q.put_nowait((img, path))
        except Full:
            t0 = time.time()
            self.trash_q.put((img, path))           # back-pressure, never drop
            waited = time.time() - t0
            if waited > 1.0:
                logger.warning(f"trash save queue full - waited {waited:.1f}s (disk slow?)")

    # ---- per-frame rules + trash copy (CPU, parallel) ----
    def _analyse(self, uid, item, img, raw, gpu_secs, done):
        """Calls done(result, img); result is None if the frame failed."""
        cam, cam_path, _rank, name = item
        res = None
        try:
            boxes, counts = L.process_labels(build_labels(raw), img.shape, img=img)
            save_path = os.path.join(L.TRASH_PATH, uid, cam, name)
            if not self._link_trash(os.path.join(cam_path, name), save_path):
                self._queue_trash(img, save_path)
            res = {"boxes": dict(boxes), "counts": counts, "shape": img.shape,
                   "img": save_path, "gpu": gpu_secs}
        except Exception:
            logger.error(f"post-processing failed {uid}/{name}: {traceback.format_exc()}")
        done(res, img)

    # ---- decode worker: read JPEG + DefaultPredictor preprocessing ----
    def _load(self, path):
        img = cv2.imread(path)
        if img is None:
            return None, None
        return img, self.engine.preprocess(img)

    # ---- GPU with fallback ----
    def _infer(self, imgs, resized):
        try:
            return self.engine.infer(imgs, resized)
        except Exception:
            logger.error(f"batch inference failed ({len(imgs)} frames), retrying one by one: "
                         f"{traceback.format_exc()}")
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            out = []
            for im, rs in zip(imgs, resized):
                try:
                    out.append(self.engine.infer([im], [rs])[0])
                except Exception:
                    logger.error(f"single-frame inference failed: {traceback.format_exc()}")
                    out.append(None)
            return out

    def run(self, next_task):
        """Process tasks until next_task() has none left. A task is
        (uid, item, done). next_task() is asked again whenever there is room,
        so frames that arrive meanwhile join the running stream."""
        inflight = deque()
        post_futs = deque()
        while True:
            while len(inflight) < BATCH_SIZE * 3:
                task = next_task()
                if task is None:
                    break
                path = os.path.join(task[1][1], task[1][3])
                inflight.append((task, self.decode_pool.submit(self._load, path)))
            if not inflight:
                break

            batch = []
            while inflight and len(batch) < BATCH_SIZE:
                task, fut = inflight.popleft()
                try:
                    img, rs = fut.result()
                except Exception:
                    img, rs = None, None
                if img is None:
                    logger.warning(f"unreadable frame skipped: {os.path.join(task[1][1], task[1][3])}")
                    task[2](None, None)
                    continue
                batch.append((task, img, rs))
            if not batch:
                continue

            t0 = time.time()
            raws = self._infer([b[1] for b in batch], [b[2] for b in batch])
            gpu_secs = (time.time() - t0) / len(batch)

            for ((uid, item, done), img, _rs), raw in zip(batch, raws):
                if raw is None:
                    done(None, None)
                    continue
                post_futs.append(self.post_pool.submit(
                    self._analyse, uid, item, img, raw, gpu_secs, done))
            while len(post_futs) > BATCH_SIZE * 4:          # bound RAM
                post_futs.popleft().result()

        while post_futs:
            post_futs.popleft().result()


# =========================================================================
# GPU worker processes (only when SINGLE_GPU_IDS is set)
# =========================================================================
def _gpu_worker_main(conn, idx, gpu_id):
    """Child process: receives (task_id, uid, item), sends back (task_id, result).
    Images never cross the process boundary, only file names and results."""
    ctypes.CDLL(None).prctl(1, signal.SIGKILL)       # die with the service (PR_SET_PDEATHSIG)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    # own log file: two processes must not rotate the same one
    child_log = initializeLogger(f"SINGLE_LIVE_LOGIC_W{idx}", LOGS_PATH=L.LOGS_PATH)
    for lg in (logger, L.logger):
        lg.handlers[:] = child_log.handlers

    engine = BatchedMaskRCNN(device=f"cuda:{gpu_id}" if torch.cuda.is_available() else "cpu")
    pipe = Pipeline(engine)
    send_lock = Lock()

    def send(msg):
        with send_lock:
            conn.send(msg)

    def make_task(msg):
        task_id, uid, item = msg
        return uid, item, lambda res, _img: send((task_id, res))

    send(("ready", None))
    while True:
        first = [conn.recv()]                         # EOFError ends the process

        def next_task():
            if first:
                return make_task(first.pop())
            return make_task(conn.recv()) if conn.poll() else None

        pipe.run(next_task)


class GpuWorker:
    """Parent-side handle: starts the process, restarts it if it dies and gives
    its unfinished frames back to be processed again."""

    def __init__(self, idx, gpu_id, on_result, on_lost):
        self.idx, self.gpu_id = idx, gpu_id
        self.on_result, self.on_lost = on_result, on_lost
        self.lock = Lock()
        self.tasks = {}               # task_id -> (uid, item) not answered yet
        self.conn = None
        self.ready = False
        # this thread must outlive the process it starts (PR_SET_PDEATHSIG)
        threading.Thread(target=self._loop, name=f"gpu-worker-{idx}", daemon=True).start()

    def _loop(self):
        ctx = multiprocessing.get_context("spawn")
        while True:
            proc = None
            try:
                conn, child_conn = ctx.Pipe()
                proc = ctx.Process(target=_gpu_worker_main, args=(child_conn, self.idx, self.gpu_id),
                                   name=f"logic-gpu{self.gpu_id}-{self.idx}", daemon=True)
                proc.start()
                child_conn.close()
                while True:
                    task_id, res = conn.recv()
                    if task_id == "ready":
                        with self.lock:
                            self.conn, self.ready = conn, True
                        logger.info(f"GPU worker {self.idx} ready (cuda:{self.gpu_id})")
                        print(f"GPU worker {self.idx} ready (cuda:{self.gpu_id})", flush=True)
                        continue
                    with self.lock:
                        self.tasks.pop(task_id, None)
                    self.on_result(task_id, res)
            except (EOFError, OSError):
                pass
            except Exception:
                logger.error(f"GPU worker {self.idx}: {traceback.format_exc()}")
            with self.lock:
                self.conn, self.ready = None, False
                lost, self.tasks = list(self.tasks), {}
            if proc is not None:
                if proc.is_alive():
                    proc.kill()
                proc.join(timeout=10)
            logger.error(f"GPU worker {self.idx} (cuda:{self.gpu_id}) stopped, "
                         f"{len(lost)} frame(s) handed back, restarting in 5 s")
            print(f"GPU worker {self.idx} (cuda:{self.gpu_id}) stopped - restarting in 5 s", flush=True)
            self.on_lost(lost)
            time.sleep(5)

    def load(self):
        with self.lock:
            return len(self.tasks) if self.ready else None

    def submit(self, task_id, uid, item):
        with self.lock:
            if not self.ready:
                return False
            self.tasks[task_id] = (uid, item)
            try:
                self.conn.send((task_id, uid, item))
            except OSError:
                self.tasks.pop(task_id, None)
                return False
        return True


# =========================================================================
# Processor: feeds frames to the pipeline(s), keeps the per-coil results
# =========================================================================
class Processor:

    MAX_TRIES = 3          # a frame that was in a dying worker this often is skipped

    def __init__(self, engine, mq_obj):
        """engine=None: use the GPU worker processes (SINGLE_GPU_IDS)."""
        self.mq = mq_obj
        # perf counters (status line)
        self.stat_lock = Lock()
        self.win_frames = 0
        self.win_gpu = 0.0
        self.win_start = time.time()

        self.pipe = None
        self.workers = []
        self.cond = threading.Condition()
        self.open = {}                # task_id -> [job, item, tries]
        self.retry = deque()          # task_ids handed back by a dead worker
        self.ids = itertools.count(1)
        self.img_pool = ThreadPoolExecutor(1, thread_name_prefix="live-img")
        if engine is not None:
            self.pipe = Pipeline(engine)
        else:
            self.workers = [GpuWorker(i, g, self._on_result, self._on_lost)
                            for i, g in enumerate(GPU_IDS)]

    def trash_backlog(self):
        return self.pipe.trash_q.qsize() if self.pipe else 0

    # ---- book one finished frame into its coil ----
    def _commit(self, job, item, res, img=None):
        if res is None:
            return
        cam, cam_path, rank, name = item
        try:
            diameter, eg_setpoint, distance = frame_meta(name)
            boxes, counts, shape = res["boxes"], res["counts"], res["shape"]
            total = sum(counts.values())
            severity = L.calculate_severity(total)

            scaled = L.scale_defect_boxes(boxes, shape, L.SAVE_SCALE)
            if L.SAVE_SCALE and L.SAVE_SCALE != 1.0:
                comp_h = int(round(shape[0] * L.SAVE_SCALE))
                comp_w = int(round(shape[1] * L.SAVE_SCALE))
            else:
                comp_h, comp_w = shape[0], shape[1]

            defect_json = {
                "r": rank, "d": diameter, "e": eg_setpoint, "l": distance,
                "s": severity, **scaled, "t": counts,
                "img": res["img"], "raw_img": res["img"],
                "compressed_width": comp_w, "compressed_height": comp_h,
                "scale": L.SAVE_SCALE,
            }

            now_t = time.time()
            publish = None
            write_debug = False
            with job.lock:
                s = job.summary
                s["processed_at"] = datetime.now().isoformat()
                s["last_severity"] = severity
                s["distance"] = distance
                if total > 0:
                    for k in ("O", "W", "S", "D", "C"):
                        s[k] += counts.get(k, 0)
                    s["total_defects"] += sum(counts.get(k, 0) for k in ("O", "W", "S", "D", "C"))
                    s["defect_frames"] = s.get("defect_frames", 0) + 1
                    s["total_defective_frames"] = s.get("total_defective_frames", 0) + 1
                    job.defect_dirty = True
                s["total_frames"] = s.get("total_frames", 0) + 1
                job.results.append(defect_json)
                job.done += 1
                if job.live and (total > 0 or now_t - job.last_ui > L.MQTT_UI_INTERVAL):
                    job.last_ui = now_t
                    publish = dict(s)
                if job.live:
                    if total > 0:
                        write_debug = now_t - job.last_img >= LIVE_IMG_DEFECT_GAP
                    else:
                        write_debug = (now_t - job.last_img >= LIVE_IMG_INTERVAL and
                                       now_t - job.last_defect_img >= LIVE_IMG_HOLD_DEFECT)
                    if write_debug:
                        job.last_img = now_t
                        if total > 0:
                            job.last_defect_img = now_t

            if publish is not None:
                self.mq.publish("ui/logic", publish)

            if write_debug:
                if img is not None:
                    self._write_live_image(cam, img, boxes, counts, severity, distance)
                else:                              # frame was decoded in a worker process
                    self.img_pool.submit(self._live_image_from_file, os.path.join(cam_path, name),
                                         cam, boxes, counts, severity, distance)

            with self.stat_lock:
                self.win_frames += 1
                self.win_gpu += res["gpu"]
        except Exception:
            logger.error(f"booking the result failed {job.uid}/{name}: {traceback.format_exc()}")

    def _live_image_from_file(self, path, cam, *args):
        img = cv2.imread(path)
        if img is not None:
            self._write_live_image(cam, img, *args)

    # ---- live dashboard image ----
    def _write_live_image(self, cam, img, boxes, counts, severity, distance):
        """Annotated frame for the dashboard Camera Feed. Downscaled first,
        then boxes drawn on the small image (labels stay readable)."""
        try:
            if LIVE_IMG_SCALE and LIVE_IMG_SCALE != 1.0:
                small = cv2.resize(img, None, fx=LIVE_IMG_SCALE, fy=LIVE_IMG_SCALE,
                                   interpolation=cv2.INTER_AREA)
            else:
                small = img.copy()
            sboxes = L.scale_defect_boxes(boxes, img.shape, LIVE_IMG_SCALE)
            small = L.draw_boxes(small, sboxes)
            small = L.add_summary(small, counts, severity, distance)
            ok, buf = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), LIVE_IMG_QUALITY])
            if not ok:
                return
            out_dir = os.path.join(L.TEMP_PATH, L.LOCATION)
            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, f"{cam}_debug.jpg")
            tmp = f"{path}.{threading.get_ident()}.tmp"
            with open(tmp, "wb") as f:
                f.write(buf.tobytes())
            os.replace(tmp, path)
        except Exception:
            logger.error(f"live image write failed: {traceback.format_exc()}")

    # ---- worker callbacks (worker threads) ----
    def _on_result(self, task_id, res):
        with self.cond:
            task = self.open.get(task_id)
        if task is None:
            return
        self._commit(task[0], task[1], res)
        with self.cond:                            # only now may the coil be finalized
            self.open.pop(task_id, None)
            self.cond.notify_all()

    def _on_lost(self, task_ids):
        with self.cond:
            for t in task_ids:
                task = self.open.get(t)
                if task is None:
                    continue
                task[2] += 1
                if task[2] >= self.MAX_TRIES:
                    self.open.pop(t)
                    logger.error(f"frame skipped, its GPU worker died {task[2]} times: "
                                 f"{task[0].uid}/{task[1][3]}")
                else:
                    self.retry.append(t)
            self.cond.notify_all()

    # ---- run ----
    def run(self, job, next_item):
        """Process frames of `job` until next_item() returns None and every
        frame handed out has been booked."""
        if self.pipe is not None:
            def next_task():
                item = next_item()
                if item is None:
                    return None
                return job.uid, item, lambda res, img: self._commit(job, item, res, img)
            self.pipe.run(next_task)
            return

        held = None                                # frame no worker has room for yet
        while True:
            with self.cond:
                if held is None and self.retry:
                    held = self.retry.popleft()
            if held is None:
                item = next_item()
                if item is not None:
                    held = next(self.ids)
                    with self.cond:
                        self.open[held] = [job, item, 0]
            if held is not None and self._dispatch(held):
                held = None
                continue
            with self.cond:
                if held is None and not self.open:
                    return
                if not self.retry:
                    self.cond.wait(0.005)

    def _dispatch(self, task_id):
        """Give the frame to the least busy worker; False if all are full."""
        loads = [(n, w) for n, w in ((w.load(), w) for w in self.workers)
                 if n is not None and n < BATCH_SIZE * 4]
        if not loads:
            return False
        job, item, _ = self.open[task_id]
        return min(loads, key=lambda x: x[0])[1].submit(task_id, job.uid, item)

    def perf_window(self):
        with self.stat_lock:
            secs = max(1e-6, time.time() - self.win_start)
            fps = self.win_frames / secs
            gpu_ms = 1000.0 * self.win_gpu / max(1, self.win_frames)
            self.win_frames = 0
            self.win_gpu = 0.0
            self.win_start = time.time()
        return fps, gpu_ms


def refresh_coil_id(job):
    """TRIGGER updates MILL_RUNS.COIL_ID minutes after coil start (late sync).
    Re-read it on a fresh connection (safe from any thread) and keep the job in step."""
    conn = L.getDBconn()
    if conn is None:
        return
    try:
        cid = L.get_coil_id_from_millruns(conn, job.uid)
    finally:
        try:
            conn.close()
        except Exception:
            pass
    if cid and cid != job.coil_id:
        logger.info(f"Coil ID updated for {job.uid}: {job.coil_id} -> {cid}")
        with job.lock:
            job.coil_id = cid
            job.summary["coil_id"] = cid


# =========================================================================
# Finalize (same outputs as LOGIC.process_cycle / process_cycle_stream)
# =========================================================================
def finalize(job, proc, show_live):
    try:
        refresh_coil_id(job)
    except Exception:
        logger.error(f"refresh_coil_id failed for {job.uid}: {traceback.format_exc()}")

    with job.lock:
        results = sorted(job.results, key=lambda x: x.get("r", 0))
        summary = dict(job.summary)

    secs = time.time() - job.t_start
    msg = (f"Cycle Done: {job.uid} ({'live' if job.started_as_live else 'backlog'}) "
           f"frames={summary.get('total_frames', 0)} defects={summary.get('total_defects', 0)} "
           f"took={secs:.0f}s")
    print(msg, flush=True)
    logger.info(msg)

    json_dir = os.path.join(L.RESULT_PATH, job.date_str, job.uid)
    os.makedirs(json_dir, exist_ok=True)
    json_path = os.path.join(json_dir, f"{job.uid}_defect_data.json")

    if not job.started_as_live and os.path.exists(json_path):
        # same as LOGIC.process_cycle: append to an existing cycle JSON
        try:
            with open(json_path, "r") as f:
                existing = json.load(f)
            if isinstance(existing.get("result"), list):
                existing["result"].extend(results)
            else:
                existing["result"] = results
            with open(json_path, "w") as f:
                json.dump(existing, f)
            logger.info(f"Existing JSON updated: {json_path}")
        except Exception:
            logger.error(f"Failed to update JSON: {traceback.format_exc()}")
    else:
        with open(json_path, "w") as f:
            json.dump({"cycle_uid": job.uid, "coil_id": job.coil_id, "result": results}, f)
        logger.info(f"New JSON created: {json_path}")

    try:
        if job.conn is not None:
            job.conn.ping(reconnect=True)
        else:
            job.conn = L.getDBconn()
    except Exception:
        job.conn = L.getDBconn()
    L.save_defect_history(job.conn, job.uid, job.coil_id, json.dumps(summary), json_path)

    if show_live:
        try:
            L.update_live_json(job.uid, job.coil_id, summary, results=results, status="completed")
        except Exception:
            pass

    try:
        if os.path.exists(job.base_path):
            shutil.rmtree(job.base_path)
    except Exception:
        logger.error(f"could not delete raw folder {job.base_path}: {traceback.format_exc()}")

    try:
        if job.conn is not None:
            job.conn.close()
    except Exception:
        pass


# =========================================================================
# Service
# =========================================================================
class Service:

    def __init__(self, engine):
        self.mq = MQTT("logic_single")
        self.mq.subscribe("taloja/capture")
        self.mq.subscribe(NOTICE_TOPIC)
        self.last_control = 0.0
        self.proc = Processor(engine, self.mq)
        self.base = os.path.join(L.RAW_PATH, L.LOCATION)
        self.state_lock = Lock()
        self.live = None              # Job
        self.backlog = {}             # uid -> Job
        self.last_orphan_scan = 0.0
        self.last_fallback = 0.0
        self.last_status = time.time()
        self.live_json_last = 0.0

        threading.Thread(target=self._health_loop, name="health", daemon=True).start()
        threading.Thread(target=self._live_json_loop, name="live_json", daemon=True).start()

    # ---- background: health + live.json ----
    def _health_loop(self):
        while True:
            try:
                self.mq.publish("taloja/health", {"service": "LOGIC"})
                with self.state_lock:
                    live = self.live
                if live is None:
                    self.mq.publish("main/logic", {"roll_num": "--"})
            except Exception:
                pass
            time.sleep(1.0)

    def _live_json_loop(self):
        while True:
            try:
                with self.state_lock:
                    job = self.live
                if job is not None:
                    # show the late coil ID on the dashboard once TRIGGER resolves it
                    if (job.coil_id in ("", "NOT_FOUND")
                            and time.time() - getattr(job, "coil_id_checked", 0) > 10):
                        job.coil_id_checked = time.time()
                        refresh_coil_id(job)
                    gap = time.time() - self.live_json_last
                    if gap > L.LIVE_JSON_INTERVAL or (job.defect_dirty and gap > L.LIVE_JSON_MIN_GAP):
                        with job.lock:
                            summary = dict(job.summary)
                            results = list(job.results)
                            job.defect_dirty = False
                        with self.state_lock:
                            still_live = self.live is job
                        if still_live:   # never overwrite a finished coil's 'completed'
                            L.update_live_json(job.uid, job.coil_id, summary,
                                               results=results, status="inprogress")
                            self.live_json_last = time.time()
            except Exception:
                logger.error(f"live.json writer error: {traceback.format_exc()}")
            time.sleep(0.25)

    # ---- live coil control ----
    def _start_live(self, uid, mqtt_triggered):
        with self.state_lock:
            job = self.backlog.pop(uid, None)
            if job is not None:                 # was being recovered: keep progress
                job.live = True
                job.mqtt_triggered = mqtt_triggered
            else:
                job = Job(uid, live=True, mqtt_triggered=mqtt_triggered)
            self.live = job
        L.reset_live_cache()
        try:
            L.update_live_json(job.uid, job.coil_id, dict(job.summary), results=[], status="inprogress")
        except Exception:
            pass
        self.live_json_last = time.time()
        mode = "mqtt" if mqtt_triggered else "FALLBACK"
        print(f"Streaming cycle: {uid} (mode={mode})", flush=True)
        logger.info(f"Streaming cycle: {uid} (mode={mode})")

    def _demote_live(self, reason):
        """Current live coil -> backlog, progress kept."""
        with self.state_lock:
            job = self.live
            if job is None:
                return
            job.live = False
            job.stopped = True
            self.backlog[job.uid] = job
            self.live = None
        logger.info(f"{job.uid} moved to backlog ({reason}), "
                    f"{job.done} done, {len(job.pending)} queued")
        print(f"{job.uid} moved to backlog ({reason})", flush=True)

    def _handle_mqtt(self):
        while True:
            msg = self.mq.pop("taloja/capture")
            if msg is None:
                return
            action = msg.get("action", "")
            roll = msg.get("roll_num", "")
            if action == "start" and roll:
                if self.live is not None and self.live.uid == roll:
                    continue                                  # duplicate start
                if self.live is not None:
                    self._demote_live(f"new START {roll}")
                print(f"START received for {roll}", flush=True)
                logger.info(f"START received for {roll}")
                self._start_live(roll, mqtt_triggered=True)
            elif action == "stop" and roll and self.live is not None and roll == self.live.uid:
                if not self.live.stopped:
                    self.live.stopped = True
                    self.live.stop_time = time.time()
                    print(f"STOP received for {roll}", flush=True)
                    logger.info(f"STOP received for {roll}")

    def _handle_notices(self):
        while True:
            msg = self.mq.pop(NOTICE_TOPIC)
            if msg is None:
                return
            uid = msg.get("roll_num", "")
            job = self.live if self.live is not None and self.live.uid == uid else self.backlog.get(uid)
            if job is not None:              # unknown coil: the folder scan will find it
                job.announce(msg.get("cam", ""), msg.get("names", []))

    def _live_next(self, job):
        """Next frame of the live coil, or None if there is none right now.
        Also keeps START/STOP and the status line going while frames flow."""
        now = time.time()
        if now - self.last_control > 0.05:
            self.last_control = now
            self._handle_mqtt()
            self._handle_notices()
            self._status()
        if self.live is not job:             # a new coil has started
            return None
        if not job.pending:
            self._handle_notices()
        if job.scan_due():
            job.discover()
        return job.pending.popleft() if job.pending else None

    def _maybe_fallback_live(self):
        if not L.LIVE_FALLBACK or self.live is not None:
            return
        if time.time() - self.last_fallback < 1.0:
            return
        self.last_fallback = time.time()
        with self.state_lock:
            exclude = set(self.backlog)
        uid = L.find_active_cycle(self.base, exclude=exclude)
        if uid:
            logger.warning(f"No MQTT start seen but {uid} is being written - adopting as LIVE (fallback)")
            print(f"Adopting actively-written cycle as LIVE (fallback): {uid}", flush=True)
            self._start_live(uid, mqtt_triggered=False)

    def _live_step(self):
        """Process the live coil. True if work was done (loop again at once)."""
        job = self.live
        if job is None:
            return False
        done = job.done
        self.proc.run(job, lambda: self._live_next(job))
        if self.live is not job or job.done > done:
            return True

        idle = time.time() - job.last_new
        if not job.stopped:
            if not job.mqtt_triggered and idle > L.LIVE_FALLBACK_STOP_IDLE:
                print(f"Fallback live {job.uid}: idle {idle:.0f}s - treating as STOP", flush=True)
                logger.info(f"Fallback live {job.uid}: idle {idle:.0f}s - treating as STOP")
                job.stopped, job.stop_time = True, time.time()
            elif job.mqtt_triggered and idle > L.LIVE_STALL_TIMEOUT:
                logger.warning(f"LIVE {job.uid}: no STOP and no new images for {idle:.0f}s "
                               f"- auto-finalizing (lost STOP?)")
                print(f"LIVE {job.uid}: auto-finalizing after {idle:.0f}s idle (lost STOP?)", flush=True)
                job.stopped, job.stop_time = True, time.time()

        if (job.stopped and job.unsettled == 0
                and time.time() - job.stop_time > STOP_GRACE_SECS
                and idle > STOP_GRACE_SECS):
            job.discover()                  # last look before the raw folder is deleted
            if job.pending or job.unsettled:
                return True
            with self.state_lock:
                self.live = None            # live.json writer stops before 'completed'
            finalize(job, self.proc, show_live=True)
            return True
        return False

    def _scan_orphans(self):
        if time.time() - self.last_orphan_scan < ORPHAN_SCAN_SECS:
            return
        self.last_orphan_scan = time.time()
        with self.state_lock:
            exclude = set(self.backlog)
            if self.live is not None:
                exclude.add(self.live.uid)
        for uid in L.find_orphan_cycles(self.base, idle_secs=ORPHAN_IDLE_SECS, exclude=exclude):
            with self.state_lock:
                if uid in self.backlog or (self.live is not None and self.live.uid == uid):
                    continue
                self.backlog[uid] = Job(uid, live=False)
            logger.info(f"Backlog cycle queued: {uid}")
            print(f"Backlog cycle queued: {uid}", flush=True)

    def _backlog_step(self):
        """One small slice of the oldest backlog cycle. True if work done."""
        with self.state_lock:
            if not self.backlog:
                return False
            # coils that started live first, then oldest uid first
            job = sorted(self.backlog.values(),
                         key=lambda j: (0 if j.started_as_live else 1, j.uid))[0]
        job.discover(settle=FILE_SETTLE_SECS)
        if job.pending:
            items = iter(job.take(BACKLOG_SLICE))
            self.proc.run(job, lambda: next(items, None))
            return True
        if job.unsettled == 0 and time.time() - job.last_new > STOP_GRACE_SECS:
            finalize(job, self.proc, show_live=False)
            with self.state_lock:
                self.backlog.pop(job.uid, None)
            return True
        return False

    def _status(self):
        if time.time() - self.last_status < STATUS_EVERY:
            return
        self.last_status = time.time()
        fps, gpu_ms = self.proc.perf_window()
        with self.state_lock:
            live = self.live
            backlog = list(self.backlog.values())
        live_txt = (f"{live.uid} done={live.done} queued={len(live.pending)} "
                    f"waiting={live.unsettled}{' STOPPED' if live.stopped else ''}"
                    if live else "none")
        bl_txt = ", ".join(f"{j.uid}:{j.done}" for j in sorted(backlog, key=lambda j: j.uid)[:4])
        msg = (f"[STATUS] {fps:.1f} fps (gpu {gpu_ms:.0f} ms/frame, batch {BATCH_SIZE}) | "
               f"live: {live_txt} | backlog: {len(backlog)} cycle(s) {bl_txt} | "
               f"trash_q={self.proc.trash_backlog()}")
        print(msg, flush=True)
        logger.info(msg)

    def loop(self):
        print("SINGLE_LIVE_LOGIC started, waiting for triggers...", flush=True)
        logger.info("SINGLE_LIVE_LOGIC started")
        while True:
            self._handle_mqtt()
            self._handle_notices()
            self._maybe_fallback_live()
            self._status()
            if self._live_step():
                continue
            self._scan_orphans()
            if self._backlog_step():
                continue
            time.sleep(LIVE_SLEEP if self.live is not None else LOOP_SLEEP)


# =========================================================================
# Bench / compare (writes nothing: no DB, no RESULT, no MQTT, no deletes)
# =========================================================================
def _iou(a, b):
    if tuple(a) == tuple(b):
        return 1.0
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def bench(folder, n, compare, batches):
    files = sorted((f for f in os.listdir(folder) if f.lower().endswith((".jpg", ".jpeg", ".png"))),
                   key=frame_key)[:n]
    if not files:
        print(f"No images in {folder}")
        return 1
    print(f"Bench on {len(files)} frames from {folder}")
    print(f"settings: FP16={INFER_FP16} decode_workers={DECODE_WORKERS} "
          f"torch_cpu_threads={torch.get_num_threads()}")

    t0 = time.time()
    engine = BatchedMaskRCNN()
    print(f"model  : {MODEL_TAG} loaded in {time.time() - t0:.1f}s on {engine.device} "
          f"(input {engine.min_size}/{engine.max_size})")

    def _load(f):
        im = cv2.imread(os.path.join(folder, f))
        return (im, engine.preprocess(im)) if im is not None else None

    t0 = time.time()
    with ThreadPoolExecutor(DECODE_WORKERS) as ex:
        loaded = [x for x in ex.map(_load, files) if x is not None]
    dec = time.time() - t0
    imgs = [x[0] for x in loaded]
    rss = [x[1] for x in loaded]
    print(f"decode+resize : {len(imgs) / dec:6.1f} fps with {DECODE_WORKERS} threads "
          f"({imgs[0].shape[1]}x{imgs[0].shape[0]} -> {rss[0].shape[1]}x{rss[0].shape[0]})")

    sync = (lambda: torch.cuda.synchronize()) if engine.device.type == "cuda" else (lambda: None)
    results = {}
    for b in batches:
        engine.infer(imgs[:b], rss[:b]); engine.infer(imgs[:b], rss[:b]); sync()   # warm-up
        t0 = time.time()
        k = 0
        for i in range(0, len(imgs), b):
            engine.infer(imgs[i:i + b], rss[i:i + b])
            k += len(imgs[i:i + b])
        sync()
        fps = k / (time.time() - t0)
        results[b] = fps
        mem = (f" | GPU mem peak {torch.cuda.max_memory_allocated() / 2**30:.1f} GB"
               if engine.device.type == "cuda" else "")
        print(f"GPU    : batch {b:2d} -> {fps:6.1f} fps{mem}")

    raws = engine.infer(imgs[:min(len(imgs), BATCH_SIZE)])
    t0 = time.time()
    for _ in range(5):
        for im, raw in zip(imgs, raws):
            L.process_labels(build_labels(raw), im.shape)
    post_ms = 1000 * (time.time() - t0) / (5 * len(raws))
    print(f"post   : {post_ms:.1f} ms/frame on 1 thread ({POST_WORKERS} threads in service)")

    best_b = max(results, key=results.get)
    print(f"\n==> best GPU speed: {results[best_b]:.1f} fps at batch {best_b}. "
          f"Camera at 30 fps needs > 30 fps; the rest goes to backlog coils.")

    if compare > 0:
        _compare(engine, imgs[:compare])
    return 0


def _compare(engine, imgs):
    print(f"\nCompare with OLD path (MASKRCNN/DefaultPredictor, FP16={INFER_FP16}) on {len(imgs)} frames...")
    old = L._build_model(MODEL_TAG)
    old.use_amp = INFER_FP16 and engine.device.type == "cuda"

    t0 = time.time()
    old_labels = [old.run_inference(im)[1] for im in imgs]
    old_ms = 1000 * (time.time() - t0) / len(imgs)

    new_labels = []
    for i in range(0, len(imgs), BATCH_SIZE):
        for raw in engine.infer(imgs[i:i + BATCH_SIZE]):
            new_labels.append(build_labels(raw))

    n_old = n_new = matched = 0
    dscore = []
    same_counts = 0
    for im, lo, ln in zip(imgs, old_labels, new_labels):
        n_old += len(lo)
        n_new += len(ln)
        used = set()
        for o in lo:
            ob = (o[3], o[1], o[4], o[2])                  # xs, ys, xe, ye
            best, bj = 0.0, None
            for j, nl in enumerate(ln):
                if j in used or str(nl[5]) != str(o[5]):
                    continue
                v = _iou(ob, (nl[3], nl[1], nl[4], nl[2]))
                if v > best:
                    best, bj = v, j
            if bj is not None and best >= 0.8:
                used.add(bj)
                matched += 1
                dscore.append(abs(float(o[0]) - float(ln[bj][0])))
        _, co = L.process_labels(lo, im.shape)
        _, cn = L.process_labels(ln, im.shape)
        same_counts += int(dict(co) == dict(cn))

    print(f"old path: {old_ms:.0f} ms/frame (single frame, as running today)")
    print(f"detections: old={n_old} new={n_new} matched(IoU>=0.8, same class)={matched}"
          + (f" ({100 * matched / n_old:.1f}% of old)" if n_old else ""))
    if dscore:
        print(f"score difference on matched: mean {np.mean(dscore):.4f}, max {np.max(dscore):.4f}")
    print(f"frames with identical final defect counts (after LOGIC rules): "
          f"{same_counts}/{len(imgs)}")
    del old
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


# =========================================================================
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", metavar="FOLDER", help="speed test on a folder of frames (writes nothing)")
    ap.add_argument("--n", type=int, default=200, help="frames to use for --bench")
    ap.add_argument("--compare", type=int, default=0, help="also compare N frames with the old path")
    ap.add_argument("--batches", default="1,2,4,8,12", help="batch sizes to test in --bench")
    args = ap.parse_args()

    if args.bench:
        sys.exit(bench(args.bench, args.n, args.compare,
                       [int(b) for b in args.batches.split(",") if b.strip()]))

    # with SINGLE_GPU_IDS every worker process loads its own model
    engine = None if GPU_IDS else BatchedMaskRCNN()
    where = f"worker processes on GPU {GPU_IDS}" if GPU_IDS else str(engine.device)
    msg = (f"SINGLE_LIVE_LOGIC model ready: {MODEL_TAG} on {where} | FP16={INFER_FP16} "
           f"batch={BATCH_SIZE} decode={DECODE_WORKERS} post={POST_WORKERS} trash={TRASH_WORKERS}")
    print(msg, flush=True)
    logger.info(msg)

    service = Service(engine)
    while True:
        try:
            service.loop()
        except Exception:
            logger.critical(f"service crashed:\n{traceback.format_exc()}")
            print("Error in SINGLE_LIVE_LOGIC ! Restarting in 5 secs", flush=True)
            time.sleep(5)