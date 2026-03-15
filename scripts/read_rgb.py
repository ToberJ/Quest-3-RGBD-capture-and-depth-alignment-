"""
Read and convert Quest 3 passthrough camera YUV frames to RGB images.

Usage:
    python read_rgb.py --session quest_data/<session_folder>
    python read_rgb.py --session quest_data/<session_folder> --output rgb_output/
"""

import argparse
import os
import glob
import numpy as np
import cv2


QUEST3_DEFAULT_WIDTH = 1280
QUEST3_DEFAULT_HEIGHT = 960


def yuv420_to_rgb(yuv_path: str, width: int, height: int) -> np.ndarray:
    """Convert a raw YUV420 file from Quest 3 to an RGB numpy array.

    Supports two layouts:
    - Standard NV21: width * height * 1.5 bytes
    - Android 3-plane YUV_420_888: Y + U(pixelStride=2) + V(pixelStride=2),
      total = width*height + 2*(width*(height/2) - 1) bytes
    """
    raw = np.fromfile(yuv_path, dtype=np.uint8)

    resolutions = [(1280, 960), (1280, 1280), (640, 480)]
    detected = False

    for w, h in resolutions:
        nv21_size = int(w * h * 1.5)
        uv_plane_size = w * (h // 2) - 1
        three_plane_size = w * h + 2 * uv_plane_size

        if raw.size == nv21_size:
            width, height = w, h
            detected = True
            yuv = raw.reshape((h * 3 // 2, w))
            rgb = cv2.cvtColor(yuv, cv2.COLOR_YUV2RGB_NV21)
            return rgb

        if raw.size == three_plane_size:
            width, height = w, h
            detected = True
            y_size = w * h
            y_plane = raw[:y_size]
            uv_interleaved = raw[y_size : y_size + uv_plane_size]
            uv_padded = np.append(uv_interleaved, np.uint8(0))
            nv12_data = np.concatenate([y_plane, uv_padded])
            yuv = nv12_data.reshape((h * 3 // 2, w))
            rgb = cv2.cvtColor(yuv, cv2.COLOR_YUV2RGB_NV12)
            return rgb

    raise ValueError(
        f"YUV file size {raw.size} doesn't match any known Quest 3 resolution or layout."
    )


def process_session(session_dir: str, output_dir: str | None, width: int, height: int):
    """Find all YUV frames in a session directory and convert them to RGB.

    Separates left/right camera into sub-folders automatically when
    left_camera_raw / right_camera_raw directories exist.
    """
    camera_dirs = {}
    for side in ("left", "right"):
        cam_dir = os.path.join(session_dir, f"{side}_camera_raw")
        if os.path.isdir(cam_dir):
            camera_dirs[side] = sorted(glob.glob(os.path.join(cam_dir, "*.yuv")))

    if not camera_dirs:
        yuv_files = sorted(set(
            glob.glob(os.path.join(session_dir, "*.yuv"))
            + glob.glob(os.path.join(session_dir, "**", "*.yuv"), recursive=True)
        ))
        if yuv_files:
            camera_dirs["all"] = yuv_files

    if not camera_dirs:
        print(f"No .yuv files found in {session_dir}")
        return

    for side, yuv_files in camera_dirs.items():
        print(f"\n=== {side} camera: {len(yuv_files)} frames ===")
        side_output = None
        if output_dir:
            side_output = os.path.join(output_dir, side)
            os.makedirs(side_output, exist_ok=True)

        for i, yuv_path in enumerate(yuv_files):
            fname = os.path.basename(yuv_path)
            print(f"  [{i+1}/{len(yuv_files)}] Converting {fname}...")
            rgb = yuv420_to_rgb(yuv_path, width, height)

            if side_output:
                out_name = os.path.splitext(fname)[0] + ".png"
                out_path = os.path.join(side_output, out_name)
                cv2.imwrite(out_path, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
                print(f"    Saved to {out_path}")
            else:
                print(f"    Shape: {rgb.shape}, range: [{rgb.min()}, {rgb.max()}]")


def main():
    parser = argparse.ArgumentParser(description="Convert Quest 3 YUV camera frames to RGB")
    parser.add_argument("--session", required=True, help="Path to captured session folder")
    parser.add_argument("--output", default=None, help="Output directory for RGB PNGs (optional)")
    parser.add_argument("--width", type=int, default=QUEST3_DEFAULT_WIDTH)
    parser.add_argument("--height", type=int, default=QUEST3_DEFAULT_HEIGHT)
    args = parser.parse_args()

    if not os.path.isdir(args.session):
        print(f"Error: session directory '{args.session}' not found")
        return

    process_session(args.session, args.output, args.width, args.height)


if __name__ == "__main__":
    main()
