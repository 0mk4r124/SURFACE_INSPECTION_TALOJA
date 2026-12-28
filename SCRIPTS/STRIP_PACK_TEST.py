"""
STRIP_PACK_TEST - can one model run cover several frames?

Standalone test (not a service). Writes only to its own output folder: no DB,
no MQTT, no RESULT / TRASH / live.json, nothing deleted.

Idea: only a horizontal band of each frame is lit. Cut that band out of K
frames at FULL resolution and stack the K bands into one frame-sized image.
The model input size and the defect scale stay exactly the same, but one
model run now covers K frames.

The risk is accuracy, so this script runs BOTH ways on the same frames with
the production model and rules and reports:
  1. speed: model input images/s and coil frames/s, normal vs packed
  2. defects inside the band: found by both / only normal / only packed
  3. defects of the normal run OUTSIDE the band (packing can never see them)
Every frame where the two differ is saved with both results drawn.

Run from SCRIPTS/ with the Logic service stopped (it loads a model):
    python3 STRIP_PACK_TEST.py <folder with frames of ONE camera> [--n 600]
    python3 STRIP_PACK_TEST.py <folder> --top 700 --height 640   # band set by hand

Use a coil with known defects (a TRASH/<ROLL>/<cam> folder is fine). A coil
without defects only tests speed.
"""

import argparse
import csv
import os
import sys
import time

import cv2
import numpy as np

import SINGLE_LIVE_LOGIC as S          # model, preprocessing, label builder (library use only)

L = S.L                                # production defect rules
torch = S.torch

GAP_PX = 16                            # black rows between two bands


def find_band(paths, rel):
    """(top, height) of the lit band: rows brighter than `rel` x the brightest
    row, on the median row profile of the sampled frames."""
    rows = []
    for p in paths:
        g = cv2.imread(p, cv2.IMREAD_GRAYSCALE)
        if g is not None:
            rows.append(g.mean(axis=1))
    prof = np.median(np.stack(rows), axis=0)
    prof = np.convolve(np.pad(prof, 25, mode="edge"), np.ones(51) / 51, mode="valid")
    lit = np.where(prof >= rel * prof.max())[0]
    # longest run without a break = the band (other streaks are reported as outside)
    runs = np.split(lit, np.where(np.diff(lit) > 1)[0] + 1)
    best = max(runs, key=len)
    return int(best[0]), int(len(best)), len(runs)


def pack(imgs, top, height, shape):
    canvas = np.zeros(shape, np.uint8)
    for i, im in enumerate(imgs):
        y = i * (height + GAP_PX)
        canvas[y:y + height] = im[top:top + height]
    return canvas


def unpack(raw, n, top, height):
    """One packed raw result -> n raw results in full-frame coordinates.
    A box belongs to the band that holds its centre and is clipped to it."""
    boxes, scores, names, crops = raw
    out = []
    centre = (boxes[:, 1] + boxes[:, 3]) / 2 if len(scores) else np.zeros(0)
    owner = np.minimum(centre // (height + GAP_PX), n).astype(int)
    for i in range(n):
        y0 = i * (height + GAP_PX)
        shift = top - y0
        idx = np.where(owner == i)[0]
        b = boxes[idx].copy()
        cs = []
        for j, k in enumerate(idx):
            c = crops[k]
            if c is not None:
                x1, y1, sub = c
                a = max(0, y0 - y1)
                e = min(sub.shape[0], y0 + height - y1)
                c = (x1, y1 + a + shift, sub[a:e]) if e > a else None
            cs.append(c)
        if len(idx):
            b[:, [1, 3]] = np.clip(b[:, [1, 3]], y0, y0 + height) + shift
        out.append((b, scores[idx], names[idx], cs))
    return out


def defects(raw, img):
    """Production rules -> list of (class, x1, y1, x2, y2, score %)."""
    boxes, _ = L.process_labels(S.build_labels(raw), img.shape, img=img)
    return [(cls, b["b"][0], b["b"][2], b["b"][1], b["b"][3], b["c"])
            for cls, items in boxes.items() for b in items]


def match(a, b, min_iou):
    """Greedy one-to-one match, same class. Returns (pairs, only_a, only_b)."""
    cand = sorted(((S._iou(x[1:5], y[1:5]), i, j) for i, x in enumerate(a)
                   for j, y in enumerate(b) if x[0] == y[0]), reverse=True)
    ua, ub, pairs = set(), set(), []
    for v, i, j in cand:
        if v < min_iou:
            break
        if i not in ua and j not in ub:
            ua.add(i)
            ub.add(j)
            pairs.append((a[i], b[j]))
    return pairs, [x for i, x in enumerate(a) if i not in ua], [y for j, y in enumerate(b) if j not in ub]


def draw(img, normal, packed, top, height, path, tag_b="packed"):
    out = img.copy()
    cv2.rectangle(out, (0, top), (out.shape[1] - 1, top + height), (255, 255, 0), 2)
    for ds, col, off, tag in ((normal, (0, 255, 0), 0, "normal"), (packed, (0, 0, 255), 6, tag_b)):
        for cls, x1, y1, x2, y2, c in ds:
            cv2.rectangle(out, (x1 - off, y1 - off), (x2 + off, y2 + off), col, 3)
            y = y1 - 14 if tag == "normal" else y2 + 40
            cv2.putText(out, f"{tag} {cls} {c}", (x1, max(30, y)), cv2.FONT_HERSHEY_SIMPLEX, 1.1, col, 3)
    cv2.imwrite(path, out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--n", type=int, default=600, help="frames to test (in capture order)")
    ap.add_argument("--top", type=int, help="first row of the band (default: measured)")
    ap.add_argument("--height", type=int, help="rows in the band (default: measured)")
    ap.add_argument("--level", type=float, default=0.5,
                    help="a row is lit above this part of the brightest row (default 0.5)")
    ap.add_argument("--iou", type=float, default=0.5, help="overlap that counts as the same defect")
    ap.add_argument("--out", help="output folder (default DEBUGS/TEMP_IMG/STRIP_PACK)")
    args = ap.parse_args()
    if (args.top is None) != (args.height is None):
        ap.error("give --top and --height together")

    files = sorted((f for f in os.listdir(args.folder) if f.lower().endswith((".jpg", ".jpeg", ".png"))),
                   key=S.frame_key)[:args.n]
    if not files:
        print(f"No images in {args.folder}")
        return 1
    paths = [os.path.join(args.folder, f) for f in files]
    shape = cv2.imread(paths[0]).shape
    H = shape[0]

    if args.top is None:
        top, height, runs = find_band(paths[::max(1, len(paths) // 40)], args.level)
        print(f"lit band (measured): rows {top}-{top + height} of {H} = {100 * height / H:.0f}% of the frame"
              + (f"  ({runs} separate lit bands, using the largest)" if runs > 1 else ""))
    else:
        top, height = args.top, args.height
        if top < 0 or height < 1 or top + height > H:
            ap.error(f"band is outside the frame (0-{H})")
        print(f"lit band (given): rows {top}-{top + height} of {H} = {100 * height / H:.0f}% of the frame")
    k = (H + GAP_PX) // (height + GAP_PX)
    if k < 2:
        print(f"The band is too tall: only {k} fits in one model input. Packing cannot help here.")
        return 1
    print(f"packing {k} frames into one model input\n")

    engine = S.BatchedMaskRCNN()
    predictor = engine.model.roi_heads.box_predictor
    per_image = predictor.test_topk_per_image
    B = S.BATCH_SIZE

    def timed_infer(imgs, keep):
        """keep = max detections per model input (a packed input holds k frames)."""
        rs = [engine.preprocess(im) for im in imgs]
        predictor.test_topk_per_image = keep
        if engine.device.type == "cuda":
            torch.cuda.synchronize()
        t0 = time.time()
        raws = engine.infer(imgs, rs)
        return raws, time.time() - t0

    warm = [cv2.imread(p) for p in paths[:B]]
    timed_infer(warm, per_image)

    out_dir = args.out or os.path.join(L.BASE_FILE_PATH, "DEBUGS", "TEMP_IMG", "STRIP_PACK")
    os.makedirs(out_dir, exist_ok=True)
    t_norm = t_pack = 0.0
    n_done = n_runs = differ = 0
    tot = {}                       # class -> [both, only normal, only packed, outside]
    dscore = []
    rows = []

    for s in range(0, len(paths), B * k):
        chunk = [(f, im) for f, im in ((f, cv2.imread(p)) for f, p in
                                       zip(files[s:s + B * k], paths[s:s + B * k]))
                 if im is not None and im.shape == shape]
        imgs = [im for _, im in chunk]
        normal = []
        for i in range(0, len(imgs), B):
            raws, dt = timed_infer(imgs[i:i + B], per_image)
            normal += raws
            t_norm += dt
        groups = [imgs[i:i + k] for i in range(0, len(imgs), k)]
        if not groups:
            continue
        raws, dt = timed_infer([pack(g, top, height, shape) for g in groups], per_image * k)
        t_pack += dt
        n_runs += len(groups)
        packed = [r for g, raw in zip(groups, raws) for r in unpack(raw, len(g), top, height)]

        for (name, img), rn, rp in zip(chunk, normal, packed):
            n_done += 1
            dn, dp = defects(rn, img), defects(rp, img)
            inside = [d for d in dn if top <= (d[2] + d[4]) / 2 < top + height]
            outside = [d for d in dn if d not in inside]
            pairs, only_n, only_p = match(inside, dp, args.iou)
            dscore += [abs(a[5] - b[5]) for a, b in pairs]
            for ds, col in (([a for a, _ in pairs], 0), (only_n, 1), (only_p, 2), (outside, 3)):
                for d in ds:
                    tot.setdefault(d[0], [0, 0, 0, 0])[col] += 1
                    rows.append([name, ("both", "only_normal", "only_packed", "outside_band")[col], *d])
            if only_n or only_p:
                differ += 1
                draw(img, dn, dp, top, height, os.path.join(out_dir, f"diff_{name}"))
        print(f"  {n_done}/{len(paths)} frames", end="\r", flush=True)

    csv_path = os.path.join(out_dir, "strip_pack.csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["frame", "result", "class", "x1", "y1", "x2", "y2", "score_pct"])
        w.writerows(rows)

    print(f"\n\nSPEED (GPU call only, {n_done} frames, batch {B})")
    print(f"  normal : {n_done / t_norm:7.1f} frames/s")
    print(f"  packed : {n_done / t_pack:7.1f} frames/s   ({n_runs / t_pack:.1f} model inputs/s x {k})")
    print("\nDEFECTS (same class, production rules)")
    print(f"  {'class':<12}{'both':>8}{'only normal':>14}{'only packed':>14}{'outside band':>15}")
    for cls in sorted(tot):
        a = tot[cls]
        print(f"  {L.DEFECT_CONFIG[cls]['name']:<12}{a[0]:>8}{a[1]:>14}{a[2]:>14}{a[3]:>15}")
    both, only_n, only_p, _ = np.sum(list(tot.values()), axis=0) if tot else (0, 0, 0, 0)
    if both + only_n:
        print(f"\n  packed found {both} of {both + only_n} in-band defects "
              f"({100 * both / (both + only_n):.1f}%), plus {only_p} the normal run did not report")
        if dscore:
            print(f"  score change on matches: mean {np.mean(dscore):.1f}, max {max(dscore)} points")
    else:
        print("\n  The normal run found no defects in the band: this test says nothing about accuracy.")
    print(f"\n  {differ} differing frames drawn in {out_dir}\n  all defects: {csv_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
