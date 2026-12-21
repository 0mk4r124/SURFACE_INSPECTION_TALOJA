# # # import os
# # # import traceback
# # # import pymssql

# # # # from DEPENDANT.LOGIX import PLCCOMMINCATION
# # # from DEPENDANT.LOGGING import initializeLogger
# # # from DEPENDANT.MQTT import MQTT


# # # BASE_FILE_PATH = os.environ.get('BASE_FILE_PATH', '/home/hindalco_surface_inspection/insightzz/SURFACE_INSPECTION_TALOJA/')
# # # LOGS_PATH = BASE_FILE_PATH + "DEBUGS/LOGS/"

# # # # Initialize logger
# # # logger = initializeLogger("TEST", LOGS_PATH=LOGS_PATH)

# # # FRAME_CAPTURE_SIGNAL = "DataToDeltaPLC"

# # # sql_server_params = {
# # #     "server": "192.168.1.33",
# # #     "port": 1433,
# # #     "user": "saread",
# # #     "password": "saread",
# # #     "database": "L2_Davy"
# # # }

# # # # =========================
# # # # CONNECT TO SQL SERVER
# # # # =========================

# # # def dbconn():
# # #     conn = None
# # #     try:
# # #         conn = pymssql.connect(
# # #             server=sql_server_params["server"],
# # #             user=sql_server_params["user"],
# # #             password=sql_server_params["password"],
# # #             database=sql_server_params["database"],
# # #             port=sql_server_params["port"],
# # #             timeout=5
# # #         )

# # #         print("Connected successfully")

# # #     except Exception as e:
# # #         print("Connection failed :", e)
    
# # #     return conn

# # # def main():
# # #     # Create cursor
# # #     conn = dbconn()
# # #     cursor = conn.cursor()

# # #     # # =========================
# # #     # # FETCH DATA
# # #     # # =========================

# # #     query = "SELECT TOP 10 * FROM VW_LIVE_COIL_DATA"
# # #     cursor.execute(query)

# # #     # # Get column names
# # #     columns = [desc[0] for desc in cursor.description]

# # #     print("\nColumns:\n", columns)
# # #     print("\nData:\n")

# # #     # # Print header
# # #     print("\t".join(columns))

# # #     # # Print rows
# # #     # for row in cursor.fetchall():
# # #     #     print(
# # #     #         "\t".join(
# # #     #             [str(item) if item is not None else "" for item in row]
# # #     #         )
# # #     #     )

# # #     # # Close connection
# # #     cursor.close()
# # #     conn.close()

# # #     mq_obj = MQTT("TEST")
# # #     # diameter, mill_speed, eg_setpoint, width, length = 0, 0, 0, 150, 0

# # #     # while True:
# # #     #     mq_obj.publish("taloja/capture", {"action": "start", "roll_num": "DEMO"})
# # #     #     while True:
# # #     #         mq_obj.publish("taloja/capture", {"diameter": diameter, "mill_speed": mill_speed, "eg_setpoint": eg_setpoint, "width": width, "length": length}) 

# # #     #         diameter += 1
# # #     #         mill_speed += 10
# # #     #         eg_setpoint += 0.05
# # #     #         length += 100

# # #     #         if length>10000000: break
            

# # #     #     mq_obj.publish("taloja/capture", {"action": "stop", "roll_num": "DEMO"})



# # #     # plcobj = PLCCOMMINCATION("192.168.1.13")
# # #     # plcobj.init()

# # #     # while True:
# # #     #     try: 
# # #     #         result = plcobj.read(f"{FRAME_CAPTURE_SIGNAL}[0]")
# # #     #         print("[0] :", result)
# # #     #     except: pass

# # #     #     try: 
# # #     #         result = plcobj.read(f"{FRAME_CAPTURE_SIGNAL}[1]")
# # #     #         print("[1] :", result)
# # #     #     except: pass

# # #     #     try: 
# # #     #         result = plcobj.read(f"{FRAME_CAPTURE_SIGNAL}[2]")
# # #     #         print("[2] :", result)
# # #     #     except: pass

# # #     #     try: 
# # #     #         result = plcobj.read(f"{FRAME_CAPTURE_SIGNAL}[3]")
# # #     #         print("[3] :", result)
# # #     #     except: pass

# # #     #     try: 
# # #     #         result = plcobj.read(f"{FRAME_CAPTURE_SIGNAL}[4]")
# # #     #         print("[4] :", result)
# # #     #     except: pass

# # #     #     try: 
# # #     #         result = plcobj.read(f"{FRAME_CAPTURE_SIGNAL}[5]")
# # #     #         print("[5] :", result)
# # #     #     except: pass

# # #     #     try: 
# # #     #         result = plcobj.read(f"{FRAME_CAPTURE_SIGNAL}[6]")
# # #     #         print("[6] :", result)
# # #     #     except: pass

# # # if __name__ == "__main__":

# # #      while True:
# # #           try: main()
# # #           except Exception as e:
# # #                logger.critical(f"Main Outer Loop Exception is {e}")
# # #                logger.critical(traceback.format_exc())



# # # from pathlib import Path
# # # import argparse
# # # import cv2

# # # def compress_images(input_folder: str, output_folder: str, percentages=(80, 75, 60, 50, 30, 20, 10)):
# # #     input_root = Path(input_folder)
# # #     output_root = Path(output_folder)

# # #     if not input_root.exists():
# # #         raise FileNotFoundError(f"Input folder not found: {input_root}")

# # #     output_root.mkdir(parents=True, exist_ok=True)

# # #     image_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}

# # #     uid_dirs = [d for d in input_root.iterdir() if d.is_dir()]
# # #     if not uid_dirs:
# # #         raise FileNotFoundError(f"No UID directories found in: {input_root}")

# # #     for uid_dir in sorted(uid_dirs):
# # #         uid = uid_dir.name
# # #         cam_dirs = [d for d in uid_dir.iterdir() if d.is_dir()]
# # #         if not cam_dirs:
# # #             continue

# # #         print(f"Processing UID: {uid}")
# # #         print(f"From : {len(uid_dirs)} dirs")

# # #         for cam_dir in sorted(cam_dirs):
# # #             cam_name = cam_dir.name
# # #             image_files = [p for p in cam_dir.rglob("*") if p.is_file() and p.suffix.lower() in image_extensions]
# # #             if not image_files:
# # #                 continue

# # #             for percent in percentages:
# # #                 target_base = output_root / "compressed" / f"{uid}_{percent}" / cam_name
# # #                 count = 0
# # #                 for image_path in image_files:
# # #                     img = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
# # #                     if img is None:
# # #                         continue

# # #                     suffix = image_path.suffix.lower()
# # #                     if suffix in {".jpg", ".jpeg"}:
# # #                         encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), percent]
# # #                         output_ext = ".jpg"
# # #                     else:
# # #                         png_level = min(9, max(0, int(round((100 - percent) / 10))))
# # #                         encode_param = [int(cv2.IMWRITE_PNG_COMPRESSION), png_level]
# # #                         output_ext = ".png"

# # #                     rel_path = image_path.relative_to(cam_dir).with_suffix(output_ext)
# # #                     output_file = target_base / rel_path
# # #                     output_file.parent.mkdir(parents=True, exist_ok=True)

# # #                     success, encoded = cv2.imencode(output_ext, img, encode_param)
# # #                     if success:
# # #                         with open(output_file, "wb") as f:
# # #                             f.write(encoded.tobytes())

# # #                     count += 1
# # #                     print(f"Done : {(count/len(image_files))*100:.2f}%", end="\r")

# # #     print(f"Compression complete. Compressed folders saved under: {output_root / 'compressed'}")


# # # if __name__ == "__main__":
# # #     parser = argparse.ArgumentParser(
# # #         description="Compress images from GIVEN_DIR/UID/CAMNAME into compressed/UID_PERCENT/CAMNAME using OpenCV"
# # #     )
# # #     parser.add_argument("input_folder", help="Root input folder containing UID subdirectories")
# # #     parser.add_argument("-o", "--output_folder", default=".", help="Root output folder where compressed/ subfolders are created")
# # #     parser.add_argument(
# # #         "-q",
# # #         "--qualities",
# # #         nargs="*",
# # #         type=int,
# # #         default=[60],
# # #         help="Compression quality percentages for JPEG output",
# # #     )
# # #     args = parser.parse_args()

# # #     compress_images(args.input_folder, args.output_folder, tuple(args.qualities))













# # # import argparse
# # # import json
# # # import os
# # # from pathlib import Path


# # # def parse_args():
# # #     parser = argparse.ArgumentParser(
# # #         description="Rescale defect box coordinates in RESULT JSON files to match compressed image dimensions."
# # #     )
# # #     parser.add_argument(
# # #         "root",
# # #         nargs="?",
# # #         default="DEBUGS/RESULT",
# # #         help="Root folder containing cycle RESULT JSON files (default: DEBUGS/RESULT).",
# # #     )
# # #     parser.add_argument(
# # #         "--dry-run",
# # #         action="store_true",
# # #         help="Only print what would change, do not write files.",
# # #     )
# # #     parser.add_argument(
# # #         "--backup",
# # #         action="store_true",
# # #         help="Create a .bak copy before modifying each file.",
# # #     )
# # #     parser.add_argument(
# # #         "--force",
# # #         action="store_true",
# # #         help="Force rescaling even if boxes already fit within compressed dimensions.",
# # #     )
# # #     return parser.parse_args()


# # # def is_box_object(value):
# # #     if not isinstance(value, dict):
# # #         return False
# # #     if "b" not in value or not isinstance(value["b"], list):
# # #         return False
# # #     if len(value["b"]) != 4:
# # #         return False
# # #     return all(isinstance(v, (int, float)) for v in value["b"])


# # # def rescale_coords(coords, scale, max_width=None, max_height=None):
# # #     x1, x2, y1, y2 = coords
# # #     scaled = [
# # #         int(round(x1 * scale)),
# # #         int(round(x2 * scale)),
# # #         int(round(y1 * scale)),
# # #         int(round(y2 * scale)),
# # #     ]
# # #     if max_width is not None:
# # #         scaled[0] = max(0, min(max_width, scaled[0]))
# # #         scaled[1] = max(0, min(max_width, scaled[1]))
# # #     if max_height is not None:
# # #         scaled[2] = max(0, min(max_height, scaled[2]))
# # #         scaled[3] = max(0, min(max_height, scaled[3]))
# # #     return scaled


# # # def bounding_box_exceeds_dimensions(coords, width, height):
# # #     if not isinstance(coords, list) or len(coords) != 4:
# # #         return False
# # #     x1, x2, y1, y2 = coords
# # #     return x1 > width or x2 > width or y1 > height or y2 > height


# # # def process_item(item, force=False):
# # #     scale = item.get("scale")
# # #     width = item.get("compressed_width")
# # #     height = item.get("compressed_height")

# # #     if scale is None or width is None or height is None:
# # #         return False, 0

# # #     if not isinstance(scale, (int, float)):
# # #         try:
# # #             scale = float(scale)
# # #         except (TypeError, ValueError):
# # #             return False, 0

# # #     if scale == 1.0 and not force:
# # #         return False, 0

# # #     needs_scaling = force
# # #     if not needs_scaling:
# # #         for value in item.values():
# # #             if isinstance(value, list):
# # #                 for element in value:
# # #                     if is_box_object(element) and bounding_box_exceeds_dimensions(
# # #                         element["b"], width, height
# # #                     ):
# # #                         needs_scaling = True
# # #                         break
# # #                 if needs_scaling:
# # #                     break

# # #     if not needs_scaling:
# # #         return False, 0

# # #     changed = 0
# # #     for value in item.values():
# # #         if isinstance(value, list):
# # #             for element in value:
# # #                 if is_box_object(element):
# # #                     original = element["b"]
# # #                     scaled = rescale_coords(original, scale, max_width=width, max_height=height)
# # #                     if scaled != original:
# # #                         element["b"] = scaled
# # #                         changed += 1

# # #     return changed > 0, changed


# # # def process_file(path: Path, dry_run=False, backup=False, force=False):
# # #     with open(path, "r", encoding="utf-8") as f:
# # #         data = json.load(f)

# # #     if not isinstance(data, dict) or "result" not in data or not isinstance(data["result"], list):
# # #         return False, 0, 0

# # #     total_changed = 0
# # #     total_boxes = 0
# # #     changed_items = 0

# # #     for item in data["result"]:
# # #         if not isinstance(item, dict):
# # #             continue
# # #         item_changed, changed_count = process_item(item, force=force)
# # #         if item_changed:
# # #             changed_items += 1
# # #             total_boxes += changed_count

# # #     if changed_items == 0:
# # #         return False, 0, 0

# # #     if not dry_run:
# # #         if backup:
# # #             backup_path = path.with_suffix(path.suffix + ".bak")
# # #             with open(backup_path, "w", encoding="utf-8") as f:
# # #                 json.dump(data, f, indent=2)
# # #         with open(path, "w", encoding="utf-8") as f:
# # #             json.dump(data, f, indent=2)

# # #     return True, changed_items, total_boxes


# # # def main():
# # #     args = parse_args()
# # #     root_path = Path(args.root)

# # #     if not root_path.exists():
# # #         raise SystemExit(f"Root path does not exist: {root_path}")

# # #     files = sorted(root_path.rglob("*_defect_data.json"))
# # #     if not files:
# # #         raise SystemExit(f"No JSON files found under {root_path}")

# # #     print(f"Scanning {len(files)} JSON files under {root_path}")

# # #     total_files = 0
# # #     total_items = 0
# # #     total_boxes = 0
# # #     total_changed_files = 0

# # #     for path in files:
# # #         changed, items_changed, boxes_changed = process_file(
# # #             path, dry_run=args.dry_run, backup=args.backup, force=args.force
# # #         )
# # #         total_files += 1
# # #         total_items += items_changed
# # #         total_boxes += boxes_changed
# # #         if changed:
# # #             total_changed_files += 1
# # #             print(f"Updated {path}: items={items_changed}, boxes={boxes_changed}")

# # #     print("\nSummary:")
# # #     print(f"  scanned files: {total_files}")
# # #     print(f"  updated files: {total_changed_files}")
# # #     print(f"  updated items: {total_items}")
# # #     print(f"  updated boxes: {total_boxes}")
# # #     if args.dry_run:
# # #         print("  dry run: no files were written")

# # from DEPENDANT.MQTT import MQTT

# # if __name__ == "__main__":
# #     mq_obj = MQTT("TEST")
# #     while True:
# #         mq_obj.publish("taloja/writer", {"light": 1, "roll_num": "DEMO"})
# #         mq_obj.publish("taloja/writer", {"light": 0, "roll_num": "DEMO"})


# #!/usr/bin/env python3
# """
# CPU_SIZING_BENCH - SURFACE_INSPECTION_TALOJA

# How much CPU (and disk) the image pipeline needs at the NEW target rate
# (TARGET_FPS_PER_CAMERA x NUM_CAMERAS), measured on real frames of one
# finished coil in DEBUGS/TRASH/<CYCLE_UID>/<cam>/.

# Standalone tool - NOT a service:
#   - no imports from SCRIPTS/DEPENDANT, LOGIC, CAPTURE or SINGLE_LIVE_LOGIC
#   - no DB, no MQTT; nothing in DEBUGS is modified except its own scratch
#     folder (deleted at the end) and one report in DEBUGS/LOGS
#   - run with the line STOPPED: it loads the CPU, the disk and (optionally) the GPU

# Every system value is READ FROM THE CODE the services run (parsed, not
# imported), with the same env-var overrides the services would see:
#   CAPTURE.py           CAMERA_CONFIGS (PIXEL_FORMAT, FRAME_RATE), JPEG_QUALITY, SAVE_WORKERS
#   DEPENDANT/FLIR.py    convert_array(): demosaic used for each pixel format
#   LOGIC.py             TRASH_PATH, MODEL_DIR, SAVE_SCALE, SAVE_QUALITY (trash copy)
#   SINGLE_LIVE_LOGIC.py DECODE_WORKERS, TRASH_WORKERS, POST_WORKERS, BATCH_SIZE, MODEL_CONFIG
#   model config yaml    INPUT.MIN_SIZE_TEST / MAX_SIZE_TEST / FORMAT, via detectron2 get_cfg()
#                        exactly as SINGLE_LIVE_LOGIC.BatchedMaskRCNN builds it
#   WS_FILTER_TEST.py    EXPECTED_FRAME_W (native width check of the TRASH frames)
#   TRASH file names     coil duration and the camera rate actually achieved on that coil
# If a value can't be read (code changed), the bench stops instead of guessing.

# Per frame it reproduces the production CPU work:
#   CAPTURE side : demosaic (FLIR.convert_array) -> JPEG encode q<JPEG_QUALITY> -> write
#   LOGIC side   : cv2.imread -> DefaultPredictor resize (detectron2 ResizeShortestEdge)
#                  -> trash copy (LOGIC.save_small_compressed: scale + JPEG q<SAVE_QUALITY>) -> write
#   GPU + post-processing (process_labels): measured by SINGLE_LIVE_LOGIC.py --bench
#                  on the same TRASH frames (RUN_GPU_BENCH)

# Note on TRASH frames: LOGIC saves them as a 3-channel copy of the decoded mono
# frame. The bench takes channel 0 back as the camera's mono frame (it checks the
# channels are identical) and re-encodes it the way CAPTURE does.

# Run from SCRIPTS/ with the same python MANAGE.py uses (the detectron2 env):
#     python3 CPU_SIZING_BENCH.py
# """

# # =========================================================================
# # SET THESE
# # =========================================================================
# CYCLE_UID = "ROLL_20261123145344"    # finished coil; frames must still be in DEBUGS/TRASH/<CYCLE_UID>/<cam>/

# # Requirement for the new setup (not in the code yet, so it is entered here)
# TARGET_FPS_PER_CAMERA = 80
# NUM_CAMERAS           = 3

# # Folder on the NEW SSD. "" = scratch files go to DEBUGS/TEMP_IMG and the SSD test is skipped
# SSD_TEST_DIR = ""
# SSD_TEST_GB  = 300                    # sustained-write test size; must exceed the SSD's write cache

# RUN_GPU_BENCH = True                  # also run SINGLE_LIVE_LOGIC.py --bench on the same frames

# # Test controls (how much / how long to test - not system values)
# SAMPLE_FRAMES = 200                   # frames spread over the whole coil, held in RAM
# STEP_SECONDS  = 10                    # duration of each throughput step
# MAX_THREADS   = 0                     # 0 = logical CPU count
# # =========================================================================

# import os

# # same CPU thread caps SINGLE_LIVE_LOGIC sets before importing numpy / cv2
# for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
#     os.environ.setdefault(_v, "2")

# import re
# import sys
# import ast
# import json
# import math
# import time
# import shutil
# import itertools
# import statistics
# import threading
# import subprocess
# import multiprocessing as mp
# from pathlib import Path
# from datetime import datetime
# from queue import Queue, Empty

# import cv2
# import numpy as np

# cv2.setNumThreads(1)                  # same as CAPTURE.py / SINGLE_LIVE_LOGIC.py

# SCRIPTS_DIR = Path(__file__).resolve().parent
# # MANAGE.py sets BASE_FILE_PATH = project root (SERVICE_MANAGER/..); the services join "DEBUGS" onto it
# PROJECT_ROOT = Path(os.environ.get("BASE_FILE_PATH") or SCRIPTS_DIR.parent)
# NCPU = os.cpu_count() or 1


# def fail(msg):
#     print(f"\n!! STOP: {msg}", flush=True)
#     sys.exit(1)


# def warn(msg):
#     print(f"!! WARNING: {msg}", flush=True)


# # =========================================================================
# # 1. Read values from the code (ast - nothing is imported or executed)
# # =========================================================================
# class CodeFile:
#     def __init__(self, rel):
#         self.path = SCRIPTS_DIR / rel
#         if not self.path.is_file():
#             fail(f"{self.path} not found - put CPU_SIZING_BENCH.py in SCRIPTS/")
#         self.src = self.path.read_text()
#         self.tree = ast.parse(self.src, filename=str(self.path))
#         self.assigns = {}
#         for node in self.tree.body:                       # module level only
#             if (isinstance(node, ast.Assign) and len(node.targets) == 1
#                     and isinstance(node.targets[0], ast.Name)):
#                 self.assigns[node.targets[0].id] = node

#     def _node(self, name):
#         node = self.assigns.get(name)
#         if node is None:
#             fail(f"{self.path.name}: module constant {name} not found - code changed, update this bench")
#         return node.value, f"{self.path.name}:{node.lineno}"

#     @staticmethod
#     def _env_get(n):
#         """os.environ.get("ENV", "default") -> (ENV, default)"""
#         if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get"
#                 and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "environ"
#                 and len(n.args) == 2):
#             return ast.literal_eval(n.args[0]), ast.literal_eval(n.args[1])
#         return None

#     def value(self, name):
#         """Effective value as the service sees it: literal, cast(os.environ.get(..)),
#         or os.environ.get(..) == "x". Returns (value, where)."""
#         n, where = self._node(name)
#         try:
#             return ast.literal_eval(n), where
#         except (ValueError, TypeError, SyntaxError):
#             pass
#         casts = {"int": int, "float": float, "str": str}
#         if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in casts
#                 and len(n.args) == 1 and self._env_get(n.args[0])):
#             env, default = self._env_get(n.args[0])
#             raw = os.environ.get(env, default)
#             src = f"{where} env {env}={raw}" if env in os.environ else f"{where} ({env} default)"
#             return casts[n.func.id](raw), src
#         if self._env_get(n):
#             env, default = self._env_get(n)
#             return os.environ.get(env, default), f"{where} ({env})"
#         if (isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], ast.Eq)
#                 and self._env_get(n.left)):
#             env, default = self._env_get(n.left)
#             return os.environ.get(env, default) == ast.literal_eval(n.comparators[0]), f"{where} ({env})"
#         fail(f"{where}: cannot read {name} statically ({ast.unparse(n)[:80]}) - update this bench")

#     def join(self, name, names):
#         """Resolve NAME = os.path.join(A, "b", ...) with known names for A."""
#         n, where = self._node(name)

#         def res(x):
#             if isinstance(x, ast.Constant) and isinstance(x.value, str):
#                 return x.value
#             key = ast.unparse(x)
#             if key in names:
#                 return str(names[key])
#             if isinstance(x, ast.Call) and ast.unparse(x.func) == "os.path.join":
#                 return os.path.join(*[res(a) for a in x.args])
#             fail(f"{where}: cannot resolve '{key}' in {name} - update this bench")

#         return res(n), where

#     def function(self, name, cls=None):
#         for node in ast.walk(self.tree):
#             if isinstance(node, ast.ClassDef) and cls and node.name == cls:
#                 for f in node.body:
#                     if isinstance(f, ast.FunctionDef) and f.name == name:
#                         return f
#             if not cls and isinstance(node, ast.FunctionDef) and node.name == name:
#                 return node
#         fail(f"{self.path.name}: function {cls + '.' if cls else ''}{name} not found - update this bench")


# def flir_demosaic_map(flir):
#     """FLIR.convert_array(): {'BayerRG8': 'COLOR_BayerRG2GRAY', 'Mono8': None, ...}"""
#     fn = flir.function("convert_array")
#     out = {}
#     for node in fn.body:
#         if not (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)):
#             continue
#         comp = node.test.comparators[0]
#         if not (isinstance(comp, ast.Attribute) and comp.attr.startswith("PixelFormat_")):
#             continue
#         fmt = comp.attr[len("PixelFormat_"):]
#         ret = node.body[0]
#         if isinstance(ret, ast.Return) and isinstance(ret.value, ast.Name):
#             out[fmt] = None                                   # returned as-is
#         elif (isinstance(ret, ast.Return) and isinstance(ret.value, ast.Call)
#               and ast.unparse(ret.value.func) == "cv2.cvtColor"):
#             out[fmt] = ret.value.args[1].attr
#         else:
#             fail(f"FLIR.convert_array: cannot read the branch for {fmt} - update this bench")
#     if not out:
#         fail("FLIR.convert_array: no pixel-format branches found - update this bench")
#     return out


# def read_code_values():
#     cap, flir = CodeFile("CAPTURE.py"), CodeFile("DEPENDANT/FLIR.py")
#     lg, sl, wsf = CodeFile("LOGIC.py"), CodeFile("SINGLE_LIVE_LOGIC.py"), CodeFile("WS_FILTER_TEST.py")
#     v, src = {}, {}

#     def put(key, pair):
#         v[key], src[key] = pair

#     put("CAMERA_CONFIGS", cap.value("CAMERA_CONFIGS"))
#     put("CAPTURE_JPEG_QUALITY", cap.value("JPEG_QUALITY"))
#     put("CAPTURE_SAVE_WORKERS", cap.value("SAVE_WORKERS"))
#     put("SAVE_SCALE", lg.value("SAVE_SCALE"))
#     put("SAVE_QUALITY", lg.value("SAVE_QUALITY"))
#     put("DECODE_WORKERS", sl.value("DECODE_WORKERS"))
#     put("TRASH_WORKERS", sl.value("TRASH_WORKERS"))
#     put("POST_WORKERS", sl.value("POST_WORKERS"))
#     put("BATCH_SIZE", sl.value("BATCH_SIZE"))
#     put("EXPECTED_FRAME_W", wsf.value("EXPECTED_FRAME_W"))

#     names = {"BASE_FILE_PATH": PROJECT_ROOT}
#     put("TRASH_PATH", lg.join("TRASH_PATH", names))
#     put("MODEL_DIR", lg.join("MODEL_DIR", names))
#     put("TEMP_PATH", lg.join("TEMP_PATH", names))
#     put("LOGS_PATH", lg.join("LOGS_PATH", names))
#     put("MODEL_CONFIG", sl.join("MODEL_CONFIG", {"L.MODEL_DIR": v["MODEL_DIR"]}))

#     dm = flir_demosaic_map(flir)
#     v["DEMOSAIC"], src["DEMOSAIC"] = dm, f"FLIR.py:{flir.function('convert_array').lineno} convert_array()"

#     # the decode worker must still be imread + preprocess (what this bench reproduces)
#     load_src = ast.unparse(sl.function("_load", cls="Processor"))
#     if "cv2.imread(path)" not in load_src or "self.engine.preprocess(img)" not in load_src:
#         fail("SINGLE_LIVE_LOGIC.Processor._load no longer does cv2.imread + engine.preprocess - update this bench")
#     save_src = ast.unparse(lg.function("save_small_compressed"))
#     if "INTER_AREA" not in save_src or "IMWRITE_JPEG_QUALITY" not in save_src:
#         fail("LOGIC.save_small_compressed changed - update this bench")
#     return v, src


# def model_input(model_config):
#     """INPUT sizes exactly as SINGLE_LIVE_LOGIC.BatchedMaskRCNN builds them."""
#     try:
#         from detectron2.config import get_cfg
#         import detectron2.data.transforms as T
#     except Exception as e:
#         fail(f"detectron2 not importable ({e}). Run with the same python as MANAGE.py / the services.")
#     if not os.path.isfile(model_config):
#         fail(f"model config not found: {model_config}")
#     cfg = get_cfg()
#     cfg.merge_from_file(model_config)
#     mn, mx, fmt = cfg.INPUT.MIN_SIZE_TEST, cfg.INPUT.MAX_SIZE_TEST, cfg.INPUT.FORMAT
#     return mn, mx, fmt, T.ResizeShortestEdge([mn, mn], mx)


# # =========================================================================
# # 2. Frames from TRASH
# # =========================================================================
# def frame_key(name):          # same as SINGLE_LIVE_LOGIC.frame_key
#     try:
#         return (int(name.split("__")[2]), name)
#     except Exception:
#         return (10 ** 12, name)


# def frame_time(name):         # CAPTURE name: ...__<counter>__<YYYYmmdd_HHMMSS_ffffff>.jpg
#     try:
#         return datetime.strptime(name.split("__")[3].rsplit(".", 1)[0], "%Y%m%d_%H%M%S_%f")
#     except Exception:
#         return None


# def load_trash(trash_path, expected_w):
#     tdir = os.path.join(trash_path, CYCLE_UID)
#     if not os.path.isdir(tdir):
#         fail(f"No TRASH folder for {CYCLE_UID}: {tdir}\n"
#              f"   (DISK_CLEANER removes TRASH images older than 1 day when the disk is over 95%)")
#     cams = {}
#     for cam in sorted(os.listdir(tdir)):
#         cp = os.path.join(tdir, cam)
#         if os.path.isdir(cp):
#             names = sorted((n for n in os.listdir(cp) if n.lower().endswith((".jpg", ".jpeg", ".png"))),
#                            key=frame_key)
#             if names:
#                 cams[cam] = (cp, names)
#     if not cams:
#         fail(f"No images in {tdir}")

#     # coil facts from the file names
#     coil = {}
#     for cam, (cp, names) in cams.items():
#         ts = [t for t in (frame_time(n) for n in (names[0], names[-1])) if t]
#         dur = (ts[1] - ts[0]).total_seconds() if len(ts) == 2 else None
#         coil[cam] = {"frames": len(names), "duration_s": round(dur, 1) if dur else None,
#                      "achieved_fps": round(len(names) / dur, 2) if dur else None}

#     # sample evenly over the whole coil, all cameras
#     allf = [(cp, n) for cp, names in cams.values() for n in names]
#     step = max(1, len(allf) // SAMPLE_FRAMES)
#     pick = allf[::step][:SAMPLE_FRAMES]
#     mono, trash_bytes = [], []
#     checked = False
#     for cp, n in pick:
#         p = os.path.join(cp, n)
#         img = cv2.imread(p)                          # as SINGLE_LIVE_LOGIC / WS_FILTER_TEST read them
#         if img is None:
#             warn(f"unreadable, skipped: {p}")
#             continue
#         if img.shape[1] != expected_w:
#             fail(f"TRASH frame is {img.shape[1]} px wide, code expects {expected_w} "
#                  f"(WS_FILTER_TEST.EXPECTED_FRAME_W). This coil was saved with SAVE_SCALE != 1 - "
#                  f"pick a coil saved at full size.")
#         if not checked:
#             if not (np.array_equal(img[:, :, 0], img[:, :, 1]) and np.array_equal(img[:, :, 1], img[:, :, 2])):
#                 warn("TRASH channels differ - camera frame rebuilt with BGR2GRAY instead of channel 0")
#             checked = True
#         same = np.array_equal(img[:, :, 0], img[:, :, 2])
#         mono.append(np.ascontiguousarray(img[:, :, 0]) if same else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
#         trash_bytes.append(os.path.getsize(p))
#     if not mono:
#         fail("no readable frames")
#     return tdir, cams, coil, mono, statistics.mean(trash_bytes)


# # =========================================================================
# # 3. Production work, one frame at a time
# # =========================================================================
# class Pipeline:
#     def __init__(self, v, aug, fmt, work_dir, frames):
#         cam = next(iter(v["CAMERA_CONFIGS"].values()))
#         self.pixel_format = cam["PIXEL_FORMAT"]
#         dm = v["DEMOSAIC"]
#         if self.pixel_format not in dm:
#             self.cvt = None                               # convert_array returns arr unchanged
#             warn(f"{self.pixel_format} has no branch in convert_array - no demosaic cost counted")
#         else:
#             self.cvt = getattr(cv2, dm[self.pixel_format]) if dm[self.pixel_format] else None
#         self.jpeg_q = v["CAPTURE_JPEG_QUALITY"]
#         self.save_scale = v["SAVE_SCALE"]
#         self.save_q = v["SAVE_QUALITY"]
#         self.aug, self.flip_rgb = aug, fmt == "RGB"
#         self.frames = frames                              # mono frames = camera output after convert_array
#         self.dir = work_dir
#         for sub in ("cap", "raw", "trash"):
#             os.makedirs(os.path.join(work_dir, sub), exist_ok=True)
#         self.ring = max(64, len(frames))
#         # raw JPEGs as CAPTURE writes them, for the LOGIC side to read
#         params = [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_q]
#         self.raw_bytes = []
#         for i, f in enumerate(frames):
#             ok, buf = cv2.imencode(".jpg", f, params)
#             with open(self.raw_path(i), "wb") as fh:
#                 fh.write(buf.tobytes())
#             self.raw_bytes.append(len(buf))

#     def raw_path(self, i):
#         return os.path.join(self.dir, "raw", f"{i % len(self.frames)}.jpg")

#     # ---- CAPTURE saver_worker: convert_array -> imencode -> write ----
#     def capture(self, i, t=None):
#         f = self.frames[i % len(self.frames)]           # stands in for the raw mosaic (same size / type)
#         t0 = time.perf_counter()
#         img = cv2.cvtColor(f, self.cvt) if self.cvt is not None else f
#         t1 = time.perf_counter()
#         ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_q])
#         t2 = time.perf_counter()
#         with open(os.path.join(self.dir, "cap", f"{i % self.ring}.jpg"), "wb") as fh:
#             fh.write(buf.tobytes())
#         t3 = time.perf_counter()
#         if t is not None:
#             t["cap_demosaic"].append(t1 - t0); t["cap_encode"].append(t2 - t1); t["cap_write"].append(t3 - t2)

#     # ---- SINGLE_LIVE_LOGIC decode worker: cv2.imread + engine.preprocess ----
#     def load(self, i, t=None):
#         t0 = time.perf_counter()
#         img = cv2.imread(self.raw_path(i))
#         t1 = time.perf_counter()
#         x = img[:, :, ::-1] if self.flip_rgb else img
#         self.aug.get_transform(x).apply_image(x)
#         t2 = time.perf_counter()
#         if t is not None:
#             t["logic_imread"].append(t1 - t0); t["logic_resize"].append(t2 - t1)
#         return img

#     # ---- LOGIC.save_small_compressed (trash copy) ----
#     def trash(self, img, i, t=None):
#         t0 = time.perf_counter()
#         if self.save_scale and self.save_scale != 1.0:
#             img = cv2.resize(img, None, fx=self.save_scale, fy=self.save_scale, interpolation=cv2.INTER_AREA)
#         ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), self.save_q])
#         t1 = time.perf_counter()
#         with open(os.path.join(self.dir, "trash", f"{i % self.ring}.jpg"), "wb") as fh:
#             fh.write(buf.tobytes())
#         t2 = time.perf_counter()
#         if t is not None:
#             t["trash_encode"].append(t1 - t0); t["trash_write"].append(t2 - t1)
#         return len(buf)


# def cpu_snap():
#     with open("/proc/stat") as f:
#         v = list(map(int, f.readline().split()[1:]))
#     return sum(v), v[3] + v[4]


# def busy_cpus(a, b):
#     tot, idle = b[0] - a[0], b[1] - a[1]
#     return (1 - idle / tot) * NCPU if tot else 0.0


# def physical_cores():
#     pairs, phys, core = set(), None, None
#     try:
#         with open("/proc/cpuinfo") as f:
#             for line in f:
#                 if line.startswith("physical id"):
#                     phys = line.split(":")[1].strip()
#                 elif line.startswith("core id"):
#                     core = line.split(":")[1].strip()
#                 elif not line.strip():
#                     if phys is not None and core is not None:
#                         pairs.add((phys, core))
#                     phys = core = None
#     except OSError:
#         pass
#     return len(pairs) or NCPU


# def stage_costs(pipe):
#     try:
#         os.sched_setaffinity(0, {sorted(os.sched_getaffinity(0))[0]})
#     except (AttributeError, OSError):
#         pass
#     keys = ("cap_demosaic", "cap_encode", "cap_write", "logic_imread", "logic_resize", "trash_encode", "trash_write")
#     t = {k: [] for k in keys}
#     trash_bytes = []
#     reps = max(100, len(pipe.frames))
#     for i in range(reps):
#         pipe.capture(i, t)
#         img = pipe.load(i, t)
#         trash_bytes.append(pipe.trash(img, i, t))
#     try:
#         os.sched_setaffinity(0, set(range(NCPU)))
#     except (AttributeError, OSError):
#         pass
#     out = {}
#     for k, vals in t.items():
#         ms = sorted(x * 1000 for x in vals)
#         out[k] = {"median_ms": round(statistics.median(ms), 3), "p95_ms": round(ms[int(0.95 * (len(ms) - 1))], 3)}
#     return out, statistics.mean(trash_bytes)


# # ---- threaded runs, mirroring the services' thread pools ----
# def run_capture_side(pipe, threads, seconds, rate=None, result=None):
#     """CAPTURE: one producer (camera) -> bounded queue -> `threads` saver workers."""
#     q = Queue(maxsize=100000)
#     stop, done, maxq = threading.Event(), [0], [0]
#     lock = threading.Lock()

#     def worker():
#         while True:
#             try:
#                 i = q.get(timeout=0.2)
#             except Empty:
#                 if stop.is_set():
#                     return
#                 continue
#             pipe.capture(i)
#             with lock:
#                 done[0] += 1

#     ws = [threading.Thread(target=worker, daemon=True) for _ in range(threads)]
#     for w in ws:
#         w.start()
#     c0, t0 = cpu_snap(), time.perf_counter()
#     n = 0
#     while time.perf_counter() - t0 < seconds:
#         if rate:                                          # camera clock
#             due = t0 + n / rate
#             d = due - time.perf_counter()
#             if d > 0:
#                 time.sleep(d)
#             q.put(n)
#         elif q.qsize() < threads * 4:
#             q.put(n)
#         else:
#             time.sleep(0.0005)
#             continue
#         n += 1
#         maxq[0] = max(maxq[0], q.qsize())
#     el = time.perf_counter() - t0
#     with lock:
#         got = done[0]
#     backlog = q.qsize()
#     c1 = cpu_snap()
#     stop.set()
#     for w in ws:
#         w.join()
#     r = {"threads": threads, "fps": round(got / el, 1), "backlog_frames": backlog,
#          "max_queue": maxq[0], "busy_cpus": round(busy_cpus(c0, c1), 1)}
#     if result is not None:
#         result.put(("capture", r))
#     return r


# def run_logic_side(pipe, decode_threads, trash_threads, seconds, rate=None, result=None):
#     """SINGLE_LIVE_LOGIC: decode pool (imread + resize) -> trash queue -> trash workers.
#     (GPU + post-processing not included - see the GPU bench.)"""
#     inq, tq = Queue(maxsize=100000), Queue(maxsize=max(1, trash_threads) * 4)
#     stop, done = threading.Event(), [0]
#     lock = threading.Lock()

#     def decode():
#         while True:
#             try:
#                 i = inq.get(timeout=0.2)
#             except Empty:
#                 if stop.is_set():
#                     return
#                 continue
#             tq.put((pipe.load(i), i))

#     def trash():
#         while True:
#             try:
#                 img, i = tq.get(timeout=0.2)
#             except Empty:
#                 if stop.is_set():
#                     return
#                 continue
#             pipe.trash(img, i)
#             with lock:
#                 done[0] += 1

#     ws = ([threading.Thread(target=decode, daemon=True) for _ in range(decode_threads)] +
#           [threading.Thread(target=trash, daemon=True) for _ in range(trash_threads)])
#     for w in ws:
#         w.start()
#     c0, t0 = cpu_snap(), time.perf_counter()
#     n = 0
#     while time.perf_counter() - t0 < seconds:
#         if rate:
#             d = t0 + n / rate - time.perf_counter()
#             if d > 0:
#                 time.sleep(d)
#             inq.put(n)
#         elif inq.qsize() < decode_threads * 4:
#             inq.put(n)
#         else:
#             time.sleep(0.0005)
#             continue
#         n += 1
#     el = time.perf_counter() - t0
#     with lock:
#         got = done[0]
#     backlog = inq.qsize() + tq.qsize()
#     c1 = cpu_snap()
#     stop.set()
#     for w in ws:
#         w.join()
#     r = {"decode_threads": decode_threads, "trash_threads": trash_threads, "fps": round(got / el, 1),
#          "backlog_frames": backlog, "busy_cpus": round(busy_cpus(c0, c1), 1)}
#     if result is not None:
#         result.put(("logic", r))
#     return r


# def sweep(name, fn, target, max_threads):
#     steps = sorted({t for t in (1, 2, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128) if t <= max_threads} | {max_threads})
#     rows = []
#     for t in steps:
#         r = fn(t)
#         rows.append(r)
#         flag = "  <-- meets target" if r["fps"] >= target else ""
#         print(f"   {name:7s} threads={t:3d}  {r['fps']:7.1f} img/s  busy CPUs {r['busy_cpus']:5.1f}{flag}", flush=True)
#         if r["fps"] >= target * 1.5:
#             break
#     return rows


# def disk_test(path, gb):
#     p = os.path.join(path, "ssd_write_test.bin")
#     chunk = os.urandom(64 * 1024 * 1024)                  # incompressible
#     per_gb = []
#     print(f"   writing {gb} GB, fsync per GB (Ctrl+C to abort)...", flush=True)
#     try:
#         with open(p, "wb", buffering=0) as f:
#             for g in range(gb):
#                 t0 = time.perf_counter()
#                 for _ in range(16):
#                     f.write(chunk)
#                 os.fsync(f.fileno())
#                 mbps = 1024 / (time.perf_counter() - t0)
#                 per_gb.append(round(mbps, 1))
#                 if g % 10 == 0 or g == gb - 1:
#                     print(f"   GB {g + 1:5d}: {mbps:8.1f} MB/s", flush=True)
#     finally:
#         try:
#             os.remove(p)
#         except OSError:
#             pass
#     return per_gb


# def gpu_bench(cam_dir, n):
#     """SINGLE_LIVE_LOGIC.py --bench (writes nothing). Parses its own printout."""
#     cmd = [sys.executable, str(SCRIPTS_DIR / "SINGLE_LIVE_LOGIC.py"), "--bench", cam_dir, "--n", str(n)]
#     print(f"   {' '.join(cmd)}", flush=True)
#     try:
#         p = subprocess.run(cmd, cwd=str(SCRIPTS_DIR), capture_output=True, text=True, timeout=3600)
#     except Exception as e:
#         warn(f"GPU bench did not run: {e}")
#         return None
#     out = p.stdout
#     for line in out.splitlines():
#         if line.startswith(("model", "decode", "GPU", "post", "==>")):
#             print(f"   | {line}")
#     gpu = {int(b): float(f) for b, f in re.findall(r"batch\s+(\d+)\s+->\s+([\d.]+)\s+fps", out)}
#     post = re.search(r"post\s+:\s+([\d.]+)\s+ms/frame", out)
#     if p.returncode != 0 or not gpu:
#         warn(f"GPU bench failed (exit {p.returncode}). Last lines:\n" +
#              "\n".join((p.stderr or out).strip().splitlines()[-8:]))
#         return None
#     return {"gpu_fps_by_batch": gpu, "post_ms_per_frame": float(post.group(1)) if post else None}


# # =========================================================================
# def main():
#     target = TARGET_FPS_PER_CAMERA * NUM_CAMERAS
#     max_threads = MAX_THREADS or NCPU
#     phys = physical_cores()

#     print("=" * 78)
#     print(f"CPU_SIZING_BENCH | cycle {CYCLE_UID} | target {TARGET_FPS_PER_CAMERA} fps x {NUM_CAMERAS} cams = {target} img/s")
#     print(f"project root: {PROJECT_ROOT}")
#     print(f"CPU: {NCPU} logical / {phys} physical cores")
#     v, src = read_code_values()
#     mn, mx, fmt, aug = model_input(v["MODEL_CONFIG"])
#     v["MIN_SIZE_TEST"], v["MAX_SIZE_TEST"], v["INPUT_FORMAT"] = mn, mx, fmt
#     src["MIN_SIZE_TEST"] = src["MAX_SIZE_TEST"] = src["INPUT_FORMAT"] = f"{os.path.basename(v['MODEL_CONFIG'])} via get_cfg()"

#     print("-" * 78)
#     print("values read from the code:")
#     for cs, cc in v["CAMERA_CONFIGS"].items():
#         print(f"   camera {cs}: PIXEL_FORMAT={cc.get('PIXEL_FORMAT')} FRAME_RATE={cc.get('FRAME_RATE')} "
#               f"BIN={cc.get('BIN_H')}x{cc.get('BIN_V')}   [{src['CAMERA_CONFIGS']}]")
#     for k in ("CAPTURE_JPEG_QUALITY", "CAPTURE_SAVE_WORKERS", "SAVE_SCALE", "SAVE_QUALITY", "DECODE_WORKERS",
#               "TRASH_WORKERS", "POST_WORKERS", "BATCH_SIZE", "MIN_SIZE_TEST", "MAX_SIZE_TEST", "INPUT_FORMAT",
#               "EXPECTED_FRAME_W", "TRASH_PATH", "MODEL_CONFIG"):
#         print(f"   {k:22s} = {str(v[k]):40s} [{src[k]}]")
#     print(f"   {'demosaic':22s} = {str(v['DEMOSAIC']):40s} [{src['DEMOSAIC']}]")
#     if len(v["CAMERA_CONFIGS"]) != NUM_CAMERAS:
#         print(f"   note: CAPTURE.py has {len(v['CAMERA_CONFIGS'])} camera(s); target assumes {NUM_CAMERAS} "
#               f"with the same settings")

#     tdir, cams, coil, mono, trash_file_bytes = load_trash(v["TRASH_PATH"], v["EXPECTED_FRAME_W"])
#     print("-" * 78)
#     print(f"coil {CYCLE_UID} ({tdir}):")
#     for cam, c in coil.items():
#         print(f"   cam {cam}: {c['frames']} frames, {c['duration_s']} s, achieved {c['achieved_fps']} fps")
#     h, w = mono[0].shape[:2]
#     print(f"   sampled {len(mono)} frames, camera frame {w}x{h} mono ({w * h / 1e6:.2f} MP)")
#     print("=" * 78, flush=True)

#     base = SSD_TEST_DIR or v["TEMP_PATH"]
#     if SSD_TEST_DIR and not os.path.isdir(SSD_TEST_DIR):
#         fail(f"SSD_TEST_DIR does not exist: {SSD_TEST_DIR}")
#     work = os.path.join(base, f"_CPU_SIZING_BENCH_{os.getpid()}")
#     os.makedirs(work, exist_ok=True)
#     report = {"cycle_uid": CYCLE_UID, "target_img_s": target, "code_values": {k: str(x) for k, x in v.items()},
#               "code_sources": src, "coil": coil, "cpu_logical": NCPU, "cpu_physical": phys, "work_dir": work}
#     try:
#         pipe = Pipeline(v, aug, fmt, work, mono)
#         raw_b = statistics.mean(pipe.raw_bytes)

#         print("\n[1] per-frame CPU cost, 1 core (production code path)")
#         stages, trash_b = stage_costs(pipe)
#         for k, s in stages.items():
#             print(f"   {k:14s} median {s['median_ms']:8.2f} ms   p95 {s['p95_ms']:8.2f} ms")
#         cap_ms = sum(stages[k]["median_ms"] for k in ("cap_demosaic", "cap_encode", "cap_write"))
#         logic_ms = sum(stages[k]["median_ms"] for k in ("logic_imread", "logic_resize", "trash_encode", "trash_write"))
#         print(f"   raw JPEG (q{v['CAPTURE_JPEG_QUALITY']}) {raw_b / 1e6:.2f} MB   "
#               f"trash JPEG (q{v['SAVE_QUALITY']}, scale {v['SAVE_SCALE']}) {trash_b / 1e6:.2f} MB "
#               f"(file in TRASH: {trash_file_bytes / 1e6:.2f} MB)")

#         print(f"\n[2] each side alone, thread sweep (unthrottled)", flush=True)
#         cap_rows = sweep("capture", lambda t: run_capture_side(pipe, t, STEP_SECONDS), target, max_threads)
#         logic_rows = sweep("logic", lambda t: run_logic_side(pipe, t, t, STEP_SECONDS), target, max_threads)

#         def need(rows):
#             return next((r["threads"] if "threads" in r else r["decode_threads"] for r in rows if r["fps"] >= target), None)

#         print(f"\n[3] both services together AT {target} img/s, thread pools as in the code "
#               f"(CAPTURE {v['CAPTURE_SAVE_WORKERS']} | decode {v['DECODE_WORKERS']} + trash {v['TRASH_WORKERS']})", flush=True)
#         ctx = mp.get_context("fork")
#         resq = ctx.Queue()
#         c0 = cpu_snap()
#         procs = [ctx.Process(target=run_capture_side, args=(pipe, v["CAPTURE_SAVE_WORKERS"], STEP_SECONDS * 3, target, resq)),
#                  ctx.Process(target=run_logic_side, args=(pipe, v["DECODE_WORKERS"], v["TRASH_WORKERS"],
#                                                           STEP_SECONDS * 3, target, resq))]
#         for p in procs:
#             p.start()
#         both = dict(resq.get(timeout=STEP_SECONDS * 3 + 600) for _ in procs)
#         for p in procs:
#             p.join()
#         both_busy = busy_cpus(c0, cpu_snap())
#         for k in ("capture", "logic"):
#             r = both[k]
#             ok = r["fps"] >= target * 0.98 and r["backlog_frames"] <= target
#             print(f"   {k:7s} {r['fps']:7.1f} img/s   backlog {r['backlog_frames']:6d} frames   "
#                   f"{'KEEPS UP' if ok else 'FALLS BEHIND'}")
#         print(f"   whole machine busy: {both_busy:.1f} of {NCPU} logical CPUs ({100 * both_busy / NCPU:.0f}%)")

#         disk = None
#         if SSD_TEST_DIR:
#             print(f"\n[4] sustained SSD write ({SSD_TEST_GB} GB) on {SSD_TEST_DIR}", flush=True)
#             free = shutil.disk_usage(SSD_TEST_DIR).free
#             if SSD_TEST_GB * 1.1e9 > free:
#                 warn(f"only {free / 1e9:.0f} GB free - SSD test skipped")
#             else:
#                 disk = disk_test(SSD_TEST_DIR, SSD_TEST_GB)

#         gpu = None
#         if RUN_GPU_BENCH:
#             print("\n[5] GPU + post-processing (SINGLE_LIVE_LOGIC.py --bench, same TRASH frames)", flush=True)
#             cam0_dir = next(iter(cams.values()))[0]
#             gpu = gpu_bench(cam0_dir, min(SAMPLE_FRAMES, len(next(iter(cams.values()))[1])))

#         # ------------------------------------------------------------------ summary
#         write_mbs = target * (raw_b + trash_b) / 1e6
#         read_mbs = target * raw_b / 1e6
#         print("\n" + "=" * 78)
#         print(f"SIZING SUMMARY at {target} img/s")
#         print(f"  CAPTURE side   {cap_ms:6.2f} ms/frame -> {target * cap_ms / 1000:5.1f} cores busy "
#               f"| threads needed: {need(cap_rows)} (code has {v['CAPTURE_SAVE_WORKERS']})")
#         print(f"  LOGIC CPU side {logic_ms:6.2f} ms/frame -> {target * logic_ms / 1000:5.1f} cores busy "
#               f"| threads needed: {need(logic_rows)} each pool (code: decode {v['DECODE_WORKERS']}, trash {v['TRASH_WORKERS']})")
#         post_cores = None
#         if gpu and gpu.get("post_ms_per_frame") is not None:
#             post_cores = target * gpu["post_ms_per_frame"] / 1000
#             print(f"  post-process   {gpu['post_ms_per_frame']:6.2f} ms/frame -> {post_cores:5.1f} cores busy "
#                   f"(code has {v['POST_WORKERS']} post threads)")
#         total = (target * (cap_ms + logic_ms) / 1000) + (post_cores or 0)
#         print(f"  TOTAL image pipeline: {total:5.1f} cores busy = {100 * total / phys:.0f}% of {phys} physical cores"
#               f"{'' if post_cores is not None else '  (post-processing NOT included - GPU bench did not run)'}")
#         print(f"  measured with both services at target: {both_busy:.1f} logical CPUs busy (no GPU/post)")
#         print(f"  disk: write {write_mbs:.0f} MB/s (raw {target * raw_b / 1e6:.0f} + trash {target * trash_b / 1e6:.0f}), "
#               f"read {read_mbs:.0f} MB/s")
#         durs = [c["duration_s"] for c in coil.values() if c["duration_s"]]
#         if durs:
#             d = statistics.mean(durs)
#             n = d * target
#             print(f"  per coil ({d / 60:.1f} min, from this coil's file times): {n:,.0f} frames, "
#                   f"raw {n * raw_b / 1e9:.0f} GB (deleted after finalize) + trash {n * trash_b / 1e9:.0f} GB (kept)")
#         if gpu:
#             best_b = max(gpu["gpu_fps_by_batch"], key=gpu["gpu_fps_by_batch"].get)
#             best = gpu["gpu_fps_by_batch"][best_b]
#             print(f"  GPU: best {best:.1f} fps (batch {best_b}) -> {math.ceil(target / best)} GPU(s) of this kind "
#                   f"for {target} img/s")
#         if disk:
#             steady = statistics.median(disk[len(disk) // 2:])
#             print(f"  SSD steady write {steady:.0f} MB/s vs needed {write_mbs:.0f} MB/s "
#                   f"({steady / write_mbs:.1f}x) -> {'OK' if steady >= 1.5 * write_mbs else 'NOT ENOUGH MARGIN'}")
#         print("=" * 78)

#         report.update({"stages": stages, "raw_jpeg_mb": round(raw_b / 1e6, 3), "trash_jpeg_mb": round(trash_b / 1e6, 3),
#                        "capture_ms": cap_ms, "logic_cpu_ms": logic_ms, "capture_sweep": cap_rows,
#                        "logic_sweep": logic_rows, "both_at_target": both, "both_busy_cpus": round(both_busy, 1),
#                        "ssd_mb_s_per_gb": disk, "gpu": gpu, "total_busy_cores": round(total, 1),
#                        "write_mb_s": round(write_mbs), "read_mb_s": round(read_mbs)})
#     finally:
#         shutil.rmtree(work, ignore_errors=True)

#     os.makedirs(v["LOGS_PATH"], exist_ok=True)
#     rp = os.path.join(v["LOGS_PATH"], f"CPU_SIZING_BENCH_{CYCLE_UID}_{datetime.now():%Y%m%d_%H%M%S}.json")
#     with open(rp, "w") as f:
#         json.dump(report, f, indent=2, default=str)
#     print(f"report: {rp}")

from DEPENDANT.MQTT import MQTT
from datetime import datetime

def main():
    mqtt = MQTT("TEST")
    roll_num = f"TEST_{datetime.now():%Y%m%d_%H%M%S}"
    payload = {
        "action" : "start",
        "roll_num": roll_num,
    }
    mqtt.publish("taloja/capture", payload=payload)
    
    payload = {
        "action" : "stop",
        "roll_num": roll_num,
    }
    mqtt.publish("taloja/capture", payload=payload)
    

if __name__ == "__main__":
    main()