"""
Visualize Quest 3 RGB + Depth data side by side.

Usage:
    python visualize_rgbd.py --session quest_data/<session_folder>
    python visualize_rgbd.py --session quest_data/<session_folder> --frame 0
"""

import argparse
import os
import glob
import numpy as np
import cv2

from read_rgb import yuv420_to_rgb, QUEST3_DEFAULT_WIDTH, QUEST3_DEFAULT_HEIGHT
from read_depth import read_depth_raw, depth_to_colormap


def find_paired_frames(session_dir: str) -> list[tuple[str, str | None]]:
    """Find RGB-depth frame pairs in a session, matched by timestamp or index."""
    yuv_files = sorted(glob.glob(os.path.join(session_dir, "**", "*.yuv"), recursive=True))
    depth_files = sorted(glob.glob(os.path.join(session_dir, "**", "*.raw"), recursive=True))

    if not yuv_files:
        print("No YUV files found")
        return []

    # Simple pairing: match by index (both sorted by timestamp filename)
    pairs = []
    for i, yuv_path in enumerate(yuv_files):
        depth_path = depth_files[i] if i < len(depth_files) else None
        pairs.append((yuv_path, depth_path))

    print(f"Found {len(yuv_files)} RGB frames, {len(depth_files)} depth frames")
    print(f"Paired {len(pairs)} frames")
    return pairs


def visualize_frame(rgb: np.ndarray, depth: np.ndarray | None, title: str = "Quest 3 RGB+Depth"):
    """Display RGB and depth side by side using matplotlib (non-blocking)."""
    try:
        import matplotlib.pyplot as plt

        if depth is not None:
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
            ax1.imshow(rgb)
            ax1.set_title("RGB (Passthrough Camera)")
            ax1.axis("off")

            valid = np.isfinite(depth) & (depth > 0)
            depth_display = np.where(valid, depth, np.nan)
            im = ax2.imshow(depth_display, cmap="turbo", vmin=0, vmax=5.0)
            ax2.set_title(f"Depth (range: {depth[valid].min():.2f}-{depth[valid].max():.2f}m)")
            ax2.axis("off")
            plt.colorbar(im, ax=ax2, label="Depth (meters)")
        else:
            fig, ax1 = plt.subplots(1, 1, figsize=(8, 6))
            ax1.imshow(rgb)
            ax1.set_title("RGB (Passthrough Camera) — no depth available")
            ax1.axis("off")

        fig.suptitle(title)
        plt.tight_layout()
        plt.show()

    except ImportError:
        # Fallback to OpenCV display
        depth_vis = depth_to_colormap(depth) if depth is not None else np.zeros_like(rgb)
        rgb_bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

        # Resize to same height for side-by-side
        h = min(rgb_bgr.shape[0], depth_vis.shape[0]) if depth is not None else rgb_bgr.shape[0]
        rgb_resized = cv2.resize(rgb_bgr, (int(rgb_bgr.shape[1] * h / rgb_bgr.shape[0]), h))
        if depth is not None:
            depth_resized = cv2.resize(depth_vis, (int(depth_vis.shape[1] * h / depth_vis.shape[0]), h))
            combined = np.hstack([rgb_resized, depth_resized])
        else:
            combined = rgb_resized

        cv2.imshow(title, combined)
        cv2.waitKey(0)
        cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description="Visualize Quest 3 RGB+Depth")
    parser.add_argument("--session", required=True, help="Path to captured session folder")
    parser.add_argument("--frame", type=int, default=0, help="Frame index to visualize")
    parser.add_argument("--width", type=int, default=QUEST3_DEFAULT_WIDTH)
    parser.add_argument("--height", type=int, default=QUEST3_DEFAULT_HEIGHT)
    args = parser.parse_args()

    if not os.path.isdir(args.session):
        print(f"Error: session directory '{args.session}' not found")
        return

    pairs = find_paired_frames(args.session)
    if not pairs:
        print("No frames found to visualize")
        return

    idx = args.frame
    if idx >= len(pairs):
        print(f"Frame index {idx} out of range (0-{len(pairs)-1})")
        return

    yuv_path, depth_path = pairs[idx]
    print(f"Visualizing frame {idx}:")
    print(f"  RGB: {yuv_path}")
    print(f"  Depth: {depth_path or 'N/A'}")

    rgb = yuv420_to_rgb(yuv_path, args.width, args.height)
    depth = read_depth_raw(depth_path) if depth_path else None

    visualize_frame(rgb, depth, title=f"Quest 3 Frame {idx}")


if __name__ == "__main__":
    main()
