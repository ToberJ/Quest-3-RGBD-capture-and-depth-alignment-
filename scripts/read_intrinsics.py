"""
Parse Quest 3 camera intrinsics and 6DOF poses from JSON files.

Usage:
    python read_intrinsics.py --session quest_data/<session_folder>
"""

import argparse
import os
import json
import glob
import numpy as np


def load_intrinsics(session_dir: str) -> dict | None:
    """Load camera intrinsics from the session directory.

    Returns a dict with keys like:
        fx, fy: focal lengths in pixels
        cx, cy: principal point
        width, height: sensor resolution
        distortion: distortion coefficients (if available)
    """
    candidates = [
        os.path.join(session_dir, "camera_intrinsics.json"),
        os.path.join(session_dir, "intrinsics.json"),
    ]
    # Also search recursively
    candidates += glob.glob(os.path.join(session_dir, "**", "*intrinsic*"), recursive=True)

    for path in candidates:
        if os.path.isfile(path):
            print(f"Found intrinsics file: {path}")
            with open(path, "r") as f:
                data = json.load(f)
            return data

    print("No intrinsics file found. Typical Quest 3 intrinsics:")
    print("  Resolution: 1280x960 (4:3) or 1280x1280 (1:1)")
    print("  You may need to calibrate or use approximate values.")
    return None


def load_poses(session_dir: str) -> list | None:
    """Load 6DOF HMD poses from the session directory.

    Each pose typically contains:
        timestamp: capture timestamp
        position: [x, y, z] in meters
        rotation: [qx, qy, qz, qw] quaternion
    """
    candidates = [
        os.path.join(session_dir, "poses.json"),
        os.path.join(session_dir, "hmd_poses.json"),
    ]
    candidates += glob.glob(os.path.join(session_dir, "**", "*pose*"), recursive=True)

    for path in candidates:
        if os.path.isfile(path):
            print(f"Found poses file: {path}")
            with open(path, "r") as f:
                data = json.load(f)

            if isinstance(data, list):
                return data
            elif isinstance(data, dict) and "frames" in data:
                return data["frames"]
            return data

    print("No poses file found.")
    return None


def intrinsics_to_matrix(intrinsics: dict) -> np.ndarray:
    """Convert intrinsics dict to a 3x3 camera matrix K."""
    fx = intrinsics.get("fx") or intrinsics.get("focalLengthX") or intrinsics.get("FocalLength", [0, 0])[0]
    fy = intrinsics.get("fy") or intrinsics.get("focalLengthY") or intrinsics.get("FocalLength", [0, 0])[1]
    cx = intrinsics.get("cx") or intrinsics.get("principalPointX") or intrinsics.get("PrincipalPoint", [0, 0])[0]
    cy = intrinsics.get("cy") or intrinsics.get("principalPointY") or intrinsics.get("PrincipalPoint", [0, 0])[1]

    K = np.array([
        [fx, 0, cx],
        [0, fy, cy],
        [0,  0,  1],
    ], dtype=np.float64)
    return K


def pose_to_matrix(pose: dict) -> np.ndarray:
    """Convert a pose dict (position + quaternion) to a 4x4 transformation matrix."""
    pos = pose.get("position", pose.get("translation", [0, 0, 0]))
    rot = pose.get("rotation", pose.get("quaternion", [0, 0, 0, 1]))

    if len(rot) == 4:
        qx, qy, qz, qw = rot
    else:
        raise ValueError(f"Expected quaternion with 4 elements, got {len(rot)}")

    # Quaternion to rotation matrix
    R = np.array([
        [1 - 2*(qy**2 + qz**2),   2*(qx*qy - qz*qw),     2*(qx*qz + qy*qw)],
        [2*(qx*qy + qz*qw),       1 - 2*(qx**2 + qz**2),  2*(qy*qz - qx*qw)],
        [2*(qx*qz - qy*qw),       2*(qy*qz + qx*qw),      1 - 2*(qx**2 + qy**2)],
    ])

    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = pos
    return T


def main():
    parser = argparse.ArgumentParser(description="Parse Quest 3 camera intrinsics and poses")
    parser.add_argument("--session", required=True, help="Path to captured session folder")
    args = parser.parse_args()

    if not os.path.isdir(args.session):
        print(f"Error: session directory '{args.session}' not found")
        return

    print("=" * 50)
    print("Camera Intrinsics")
    print("=" * 50)
    intrinsics = load_intrinsics(args.session)
    if intrinsics:
        print(json.dumps(intrinsics, indent=2))
        K = intrinsics_to_matrix(intrinsics)
        print(f"\nCamera matrix K:\n{K}")

    print()
    print("=" * 50)
    print("HMD Poses")
    print("=" * 50)
    poses = load_poses(args.session)
    if poses:
        if isinstance(poses, list):
            print(f"Total frames: {len(poses)}")
            if len(poses) > 0:
                print(f"\nFirst pose:")
                print(json.dumps(poses[0], indent=2))
                T = pose_to_matrix(poses[0])
                print(f"\nAs 4x4 matrix:\n{T}")
            if len(poses) > 1:
                print(f"\nLast pose:")
                print(json.dumps(poses[-1], indent=2))
        else:
            print(json.dumps(poses, indent=2)[:500])


if __name__ == "__main__":
    main()
