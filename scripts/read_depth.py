"""
Read and decode Quest 3 raw depth maps.

Usage:
    python read_depth.py --session quest_data/<session_folder>
    python read_depth.py --session quest_data/<session_folder> --output depth_output/
"""

import argparse
import os
import glob
import numpy as np
import cv2


def read_depth_raw(depth_path: str) -> np.ndarray:
    """Read a raw depth file from Quest 3 and return as a float32 numpy array.

    Quest 3 depth maps can be stored as:
    - float32: direct metric depth in meters
    - uint16: depth in millimeters (needs conversion)
    - float16: half-precision metric depth

    This function auto-detects the format based on file size.
    """
    file_size = os.path.getsize(depth_path)
    raw = np.fromfile(depth_path, dtype=np.uint8)

    # Try common Quest 3 depth resolutions
    known_resolutions = [
        (256, 256), (320, 320), (512, 512), (240, 320), (320, 240),
        (480, 640), (640, 480), (960, 1280), (1280, 960),
        (1280, 1280),
    ]

    depth = None

    for h, w in known_resolutions:
        n_pixels = h * w
        if file_size == n_pixels * 4:
            depth = np.frombuffer(raw, dtype=np.float32).reshape(h, w)
            print(f"    Format: float32, resolution: {w}x{h}")
            break
        elif file_size == n_pixels * 2:
            # Could be float16 or uint16
            depth_u16 = np.frombuffer(raw, dtype=np.uint16).reshape(h, w)
            depth_f16 = np.frombuffer(raw, dtype=np.float16).reshape(h, w)

            # Heuristic: if float16 values are in reasonable range (0-20m), use float16
            f16_valid = np.isfinite(depth_f16) & (depth_f16 > 0) & (depth_f16 < 20)
            if f16_valid.sum() > n_pixels * 0.3:
                depth = depth_f16.astype(np.float32)
                print(f"    Format: float16, resolution: {w}x{h}")
            else:
                depth = depth_u16.astype(np.float32) / 1000.0  # mm -> meters
                print(f"    Format: uint16 (mm), resolution: {w}x{h}")
            break

    if depth is None:
        # Fallback: guess square resolution with float32
        n_pixels_f32 = file_size // 4
        side = int(np.sqrt(n_pixels_f32))
        if side * side == n_pixels_f32:
            depth = np.frombuffer(raw, dtype=np.float32).reshape(side, side)
            print(f"    Format: float32 (guessed), resolution: {side}x{side}")
        else:
            raise ValueError(
                f"Cannot determine depth format for file size {file_size}. "
                f"Try specifying resolution manually."
            )

    return depth


def depth_to_colormap(depth: np.ndarray, max_depth: float = 5.0) -> np.ndarray:
    """Convert depth array to a colorized visualization image."""
    valid_mask = np.isfinite(depth) & (depth > 0)
    depth_clipped = np.clip(depth, 0, max_depth)
    depth_normalized = (depth_clipped / max_depth * 255).astype(np.uint8)
    depth_normalized[~valid_mask] = 0

    colormap = cv2.applyColorMap(depth_normalized, cv2.COLORMAP_TURBO)
    colormap[~valid_mask] = 0
    return colormap


def process_session(session_dir: str, output_dir: str | None, rgb_size: tuple[int, int] | None = None):
    """Find all depth files in a session and decode them.

    Separates left/right depth into sub-folders automatically.
    If rgb_size is given as (width, height), resizes depth to match RGB.
    """
    depth_dirs = {}
    for side in ("left", "right"):
        d = os.path.join(session_dir, f"{side}_depth")
        if os.path.isdir(d):
            files = sorted(glob.glob(os.path.join(d, "*.raw")))
            if files:
                depth_dirs[side] = files

    if not depth_dirs:
        depth_files = sorted(set(
            glob.glob(os.path.join(session_dir, "*.raw"))
            + glob.glob(os.path.join(session_dir, "**", "*.raw"), recursive=True)
        ))
        depth_files = [f for f in depth_files if os.path.isfile(f)]
        if depth_files:
            depth_dirs["all"] = depth_files

    if not depth_dirs:
        print(f"No depth files (.raw) found in {session_dir}")
        return

    for side, depth_files in depth_dirs.items():
        print(f"\n=== {side} depth: {len(depth_files)} frames ===")
        side_output = None
        if output_dir:
            side_output = os.path.join(output_dir, side)
            os.makedirs(side_output, exist_ok=True)

        for i, depth_path in enumerate(depth_files):
            fname = os.path.basename(depth_path)
            print(f"  [{i+1}/{len(depth_files)}] Reading {fname}...")

            try:
                depth = read_depth_raw(depth_path)
            except ValueError as e:
                print(f"    Error: {e}")
                continue

            if rgb_size is not None:
                target_w, target_h = rgb_size
                if depth.shape != (target_h, target_w):
                    depth = cv2.resize(depth, (target_w, target_h), interpolation=cv2.INTER_NEAREST)
                    print(f"    Resized depth to {target_w}x{target_h} to match RGB")

            valid = np.isfinite(depth) & (depth > 0)
            if valid.any():
                print(f"    Depth range: {depth[valid].min():.3f}m - {depth[valid].max():.3f}m")
            else:
                print(f"    Warning: no valid depth values found")

            if side_output:
                colormap = depth_to_colormap(depth)
                out_name = os.path.splitext(fname)[0] + "_depth_vis.png"
                out_path = os.path.join(side_output, out_name)
                cv2.imwrite(out_path, colormap)
                print(f"    Saved visualization to {out_path}")

                npy_name = os.path.splitext(fname)[0] + "_depth.npy"
                npy_path = os.path.join(side_output, npy_name)
                np.save(npy_path, depth)
                print(f"    Saved depth array to {npy_path}")


def main():
    parser = argparse.ArgumentParser(description="Read and decode Quest 3 depth maps")
    parser.add_argument("--session", required=True, help="Path to captured session folder")
    parser.add_argument("--output", default=None, help="Output directory for visualizations")
    parser.add_argument("--match-rgb", action="store_true",
                        help="Resize depth to match Quest 3 RGB resolution (1280x960)")
    args = parser.parse_args()

    if not os.path.isdir(args.session):
        print(f"Error: session directory '{args.session}' not found")
        return

    rgb_size = (1280, 960) if args.match_rgb else None
    process_session(args.session, args.output, rgb_size)


if __name__ == "__main__":
    main()
