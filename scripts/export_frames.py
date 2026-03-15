"""
Export per-frame RGB + intrinsic + extrinsic data from a Quest 3 capture session.

For each RGB frame, outputs:
  - A PNG image
  - A JSON file with intrinsic matrix, camera-to-world extrinsic, and metadata

Usage:
    python scripts/export_frames.py --session data/20260308_005906 --output output/exports
    python scripts/export_frames.py --session data/20260308_005906 --output output/exports --side left
"""

import argparse
import csv
import json
import os
import glob
import numpy as np
import cv2

import sys
sys.path.insert(0, os.path.dirname(__file__))
from read_rgb import yuv420_to_rgb


def quat_to_rotation_matrix(qx, qy, qz, qw):
    """Convert quaternion (x, y, z, w) to 3x3 rotation matrix."""
    return np.array([
        [1 - 2*(qy**2 + qz**2),  2*(qx*qy - qz*qw),    2*(qx*qz + qy*qw)],
        [2*(qx*qy + qz*qw),      1 - 2*(qx**2 + qz**2), 2*(qy*qz - qx*qw)],
        [2*(qx*qz - qy*qw),      2*(qy*qz + qx*qw),     1 - 2*(qx**2 + qy**2)],
    ])


def make_4x4(rotation, translation):
    """Build a 4x4 homogeneous transform from 3x3 rotation + 3-vector translation."""
    T = np.eye(4)
    T[:3, :3] = rotation
    T[:3, 3] = translation
    return T


def load_hmd_poses(csv_path):
    """Load HMD poses from CSV. Returns dict mapping timestamp_ms -> 4x4 matrix."""
    poses = {}
    with open(csv_path, "r") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ts = int(row["unix_time"])
            pos = np.array([float(row["pos_x"]), float(row["pos_y"]), float(row["pos_z"])])
            quat = [float(row[k]) for k in ("rot_x", "rot_y", "rot_z", "rot_w")]
            R = quat_to_rotation_matrix(*quat)
            poses[ts] = {
                "matrix": make_4x4(R, pos),
                "position": pos.tolist(),
                "rotation_quat": quat,
            }
    return poses


def load_camera_characteristics(json_path):
    """Load camera intrinsics and camera-to-HMD extrinsic from characteristics JSON."""
    with open(json_path, "r") as f:
        data = json.load(f)

    intrinsics = data["intrinsics"]
    sensor = data["sensor"]
    cam_pose = data["pose"]

    cam_translation = np.array(cam_pose["translation"])
    cam_rotation = cam_pose["rotation"]  # [qx, qy, qz, qw] relative to GYROSCOPE
    cam_R = quat_to_rotation_matrix(*cam_rotation)
    cam_to_hmd = make_4x4(cam_R, cam_translation)

    return {
        "fx": intrinsics["fx"],
        "fy": intrinsics["fy"],
        "cx": intrinsics["cx"],
        "cy": intrinsics["cy"],
        "width": sensor["pixelArraySize"]["width"],
        "height": sensor["pixelArraySize"]["height"],
        "K": [
            [intrinsics["fx"], 0, intrinsics["cx"]],
            [0, intrinsics["fy"], intrinsics["cy"]],
            [0, 0, 1],
        ],
        "cam_to_hmd_matrix": cam_to_hmd,
        "cam_to_hmd_translation": cam_translation.tolist(),
        "cam_to_hmd_rotation_quat": cam_rotation,
    }


def find_closest_pose(timestamp_ms, poses_dict, max_diff_ms=50):
    """Find the HMD pose closest in time to a given timestamp."""
    best_ts = None
    best_diff = float("inf")
    for ts in poses_dict:
        diff = abs(ts - timestamp_ms)
        if diff < best_diff:
            best_diff = diff
            best_ts = ts
    if best_ts is not None and best_diff <= max_diff_ms:
        return poses_dict[best_ts], best_diff
    return None, best_diff


def export_session(session_dir, output_dir, side="left"):
    cam_char_path = os.path.join(session_dir, f"{side}_camera_characteristics.json")
    if not os.path.isfile(cam_char_path):
        print(f"Error: {cam_char_path} not found")
        return

    hmd_poses_path = os.path.join(session_dir, "hmd_poses.csv")
    if not os.path.isfile(hmd_poses_path):
        print(f"Error: {hmd_poses_path} not found")
        return

    yuv_dir = os.path.join(session_dir, f"{side}_camera_raw")
    yuv_files = sorted(glob.glob(os.path.join(yuv_dir, "*.yuv")))
    if not yuv_files:
        print(f"Error: no YUV files in {yuv_dir}")
        return

    print(f"Loading camera characteristics from {cam_char_path}")
    cam_info = load_camera_characteristics(cam_char_path)

    print(f"Loading HMD poses from {hmd_poses_path}")
    hmd_poses = load_hmd_poses(hmd_poses_path)
    print(f"  {len(hmd_poses)} HMD pose entries")

    os.makedirs(output_dir, exist_ok=True)
    print(f"\nExporting {len(yuv_files)} frames ({side} camera) -> {output_dir}/")

    for i, yuv_path in enumerate(yuv_files):
        timestamp_ms = int(os.path.splitext(os.path.basename(yuv_path))[0])
        frame_name = f"frame_{i:03d}_{timestamp_ms}"

        rgb = yuv420_to_rgb(yuv_path, cam_info["width"], cam_info["height"])

        hmd_pose, time_diff = find_closest_pose(timestamp_ms, hmd_poses)
        if hmd_pose is None:
            print(f"  [{i}] WARNING: no HMD pose within 50ms for ts={timestamp_ms} (closest diff={time_diff}ms)")
            continue

        hmd_T = hmd_pose["matrix"]
        cam_to_hmd_T = cam_info["cam_to_hmd_matrix"]
        cam_world_T = hmd_T @ cam_to_hmd_T

        cam_world_pos = cam_world_T[:3, 3].tolist()
        cam_world_R = cam_world_T[:3, :3]
        # Extract quaternion from rotation matrix
        tr = np.trace(cam_world_R)
        if tr > 0:
            s = 0.5 / np.sqrt(tr + 1.0)
            qw = 0.25 / s
            qx = (cam_world_R[2, 1] - cam_world_R[1, 2]) * s
            qy = (cam_world_R[0, 2] - cam_world_R[2, 0]) * s
            qz = (cam_world_R[1, 0] - cam_world_R[0, 1]) * s
        else:
            if cam_world_R[0, 0] > cam_world_R[1, 1] and cam_world_R[0, 0] > cam_world_R[2, 2]:
                s = 2.0 * np.sqrt(1.0 + cam_world_R[0, 0] - cam_world_R[1, 1] - cam_world_R[2, 2])
                qw = (cam_world_R[2, 1] - cam_world_R[1, 2]) / s
                qx = 0.25 * s
                qy = (cam_world_R[0, 1] + cam_world_R[1, 0]) / s
                qz = (cam_world_R[0, 2] + cam_world_R[2, 0]) / s
            elif cam_world_R[1, 1] > cam_world_R[2, 2]:
                s = 2.0 * np.sqrt(1.0 + cam_world_R[1, 1] - cam_world_R[0, 0] - cam_world_R[2, 2])
                qw = (cam_world_R[0, 2] - cam_world_R[2, 0]) / s
                qx = (cam_world_R[0, 1] + cam_world_R[1, 0]) / s
                qy = 0.25 * s
                qz = (cam_world_R[1, 2] + cam_world_R[2, 1]) / s
            else:
                s = 2.0 * np.sqrt(1.0 + cam_world_R[2, 2] - cam_world_R[0, 0] - cam_world_R[1, 1])
                qw = (cam_world_R[1, 0] - cam_world_R[0, 1]) / s
                qx = (cam_world_R[0, 2] + cam_world_R[2, 0]) / s
                qy = (cam_world_R[1, 2] + cam_world_R[2, 1]) / s
                qz = 0.25 * s
        cam_world_quat = [float(qx), float(qy), float(qz), float(qw)]

        png_path = os.path.join(output_dir, f"{frame_name}.png")
        cv2.imwrite(png_path, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))

        meta = {
            "frame_id": i,
            "timestamp_ms": timestamp_ms,
            "hmd_pose_time_diff_ms": time_diff,
            "side": side,
            "image_file": f"{frame_name}.png",
            "image_size": [cam_info["width"], cam_info["height"]],
            "intrinsic": {
                "fx": cam_info["fx"],
                "fy": cam_info["fy"],
                "cx": cam_info["cx"],
                "cy": cam_info["cy"],
                "K": cam_info["K"],
            },
            "extrinsic": {
                "camera_to_world": {
                    "position": cam_world_pos,
                    "rotation_quat_xyzw": cam_world_quat,
                    "matrix_4x4": cam_world_T.tolist(),
                },
                "hmd_to_world": {
                    "position": hmd_pose["position"],
                    "rotation_quat_xyzw": hmd_pose["rotation_quat"],
                },
                "camera_to_hmd": {
                    "translation": cam_info["cam_to_hmd_translation"],
                    "rotation_quat_xyzw": cam_info["cam_to_hmd_rotation_quat"],
                    "reference": "GYROSCOPE",
                },
            },
            "coordinate_system": {
                "origin": "guardian_floor_center",
                "up": "+Y",
                "right": "+X",
                "forward": "+Z",
                "handedness": "right",
                "units": "meters",
            },
        }

        json_path = os.path.join(output_dir, f"{frame_name}.json")
        with open(json_path, "w") as f:
            json.dump(meta, f, indent=2)

        print(f"  [{i:03d}] {frame_name} | cam_pos=({cam_world_pos[0]:.3f}, {cam_world_pos[1]:.3f}, {cam_world_pos[2]:.3f}) | dt={time_diff}ms")

    print(f"\nDone! Exported to {output_dir}/")


def main():
    parser = argparse.ArgumentParser(description="Export Quest 3 frames with camera parameters")
    parser.add_argument("--session", required=True, help="Path to session folder")
    parser.add_argument("--output", required=True, help="Output directory")
    parser.add_argument("--side", default="left", choices=["left", "right"],
                        help="Which camera to export (default: left)")
    args = parser.parse_args()

    if not os.path.isdir(args.session):
        print(f"Error: session directory '{args.session}' not found")
        return

    export_session(args.session, args.output, args.side)


if __name__ == "__main__":
    main()
