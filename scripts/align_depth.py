"""
Align Quest 3 depth map to RGB camera view.

The depth comes from the left eye virtual viewpoint while the RGB comes from the
left physical passthrough camera. This script reprojects depth from eye-space to
camera-space so they are pixel-aligned.

Usage:
    python align_depth.py --capture /path/to/captures/files --id 0
    python align_depth.py --capture /path/to/captures/files --id 0 --vis
    python align_depth.py --capture /path/to/captures/files --id 0 --vis --y-offset -80
"""

import argparse
import json
import os

import cv2
import numpy as np


def load_capture(capture_dir: str, capture_id: int):
    base = os.path.join(capture_dir, f"capture_{capture_id:03d}")
    with open(f"{base}.json") as f:
        meta = json.load(f)
    rgb = cv2.imread(f"{base}.png")
    depth = cv2.imread(f"{base}_depth.png", cv2.IMREAD_UNCHANGED)
    return rgb, depth, meta


def unity_matrix_to_numpy(m):
    """Convert a Unity-style row-major 4x4 list to numpy array."""
    return np.array(m, dtype=np.float64)


def unproject_depth(depth_mm: np.ndarray, view: np.ndarray, proj: np.ndarray):
    """
    Unproject a depth image to 3D world points.

    depth_mm: (H, W) uint16 depth in millimeters
    view: 4x4 view matrix (world-to-eye, Unity convention)
    proj: 4x4 projection matrix (eye-to-clip, Unity convention)

    Returns: (H, W, 3) world-space XYZ points, and (H, W) valid mask
    """
    h, w = depth_mm.shape
    depth_m = depth_mm.astype(np.float64) / 1000.0

    inv_vp = np.linalg.inv(proj @ view)

    u = np.arange(w, dtype=np.float64)
    v = np.arange(h, dtype=np.float64)
    uu, vv = np.meshgrid(u, v)

    # Depth PNG has Y flipped relative to NDC due to Unity's Texture2D/PNG pipeline:
    # Compute shader y=0 (top of view) → Unity Texture2D row 0 (bottom) → PNG row h-1 (bottom).
    # So PNG row 0 = bottom of depth view = NDC y=-1.
    ndc_x = (uu + 0.5) / w * 2.0 - 1.0
    ndc_y = (vv + 0.5) / h * 2.0 - 1.0

    # For the z component in NDC, reverse the linearization.
    # The compute shader did: ndcDepth = rawDepth * 2 - 1,
    #   linearDepth = zParams.x / (ndcDepth + zParams.y)
    # We don't need NDC z for unprojection since we have linear depth.
    # Instead, use the inverse VP to get a ray direction, then scale by depth.

    # Unproject two points along each ray to get direction
    near_ndc = np.stack([ndc_x, ndc_y, -np.ones_like(ndc_x), np.ones_like(ndc_x)], axis=-1)
    far_ndc = np.stack([ndc_x, ndc_y, np.ones_like(ndc_x), np.ones_like(ndc_x)], axis=-1)

    near_world_h = (inv_vp @ near_ndc[..., np.newaxis]).squeeze(-1)
    far_world_h = (inv_vp @ far_ndc[..., np.newaxis]).squeeze(-1)

    near_world = near_world_h[..., :3] / near_world_h[..., 3:4]
    far_world = far_world_h[..., :3] / far_world_h[..., 3:4]

    ray_dir = far_world - near_world
    ray_len = np.linalg.norm(ray_dir, axis=-1, keepdims=True)
    ray_dir_norm = ray_dir / np.clip(ray_len, 1e-8, None)

    # The eye position (camera origin) is near_world when ndc_z = -1
    # For perspective, all rays originate from the same point (the eye).
    eye_pos = near_world[0, 0]  # same for all pixels

    # Scale ray by depth. The depth is along the eye's forward (view) direction,
    # not along the ray. Convert view-depth to ray-depth.
    # View direction is the -Z axis of the view matrix (3rd row, negated).
    view_forward = -view[2, :3]
    view_forward = view_forward / np.linalg.norm(view_forward)

    # cos(angle) between ray and view forward
    cos_angle = np.sum(ray_dir_norm * view_forward, axis=-1)
    cos_angle = np.clip(cos_angle, 0.01, 1.0)

    # ray_distance = depth_along_view / cos(angle)
    ray_distance = depth_m / cos_angle

    points_world = eye_pos + ray_dir_norm * ray_distance[..., np.newaxis]

    valid = depth_mm > 0
    return points_world, valid


def project_to_camera(points_world: np.ndarray, K: np.ndarray, cam_to_world: np.ndarray):
    """
    Project 3D world points into an RGB camera.

    points_world: (H, W, 3)
    K: 3x3 intrinsic matrix
    cam_to_world: 4x4 camera-to-world matrix

    Returns: pixel coordinates (H, W, 2) and depths (H, W)
    """
    world_to_cam = np.linalg.inv(cam_to_world)
    R = world_to_cam[:3, :3]
    t = world_to_cam[:3, 3]

    h, w = points_world.shape[:2]
    pts_flat = points_world.reshape(-1, 3)

    cam_pts = (R @ pts_flat.T).T + t  # (N, 3)
    cam_z = cam_pts[:, 2]

    px = K[0, 0] * cam_pts[:, 0] / cam_z + K[0, 2]
    py = K[1, 1] * cam_pts[:, 1] / cam_z + K[1, 2]

    pixels = np.stack([px, py], axis=-1).reshape(h, w, 2)
    depths = cam_z.reshape(h, w)

    return pixels, depths


def align_depth_to_rgb(
    depth_mm: np.ndarray,
    meta: dict,
    rgb_shape: tuple,
    x_offset: float = -30.0,
    y_offset: float = -100.0,
):
    """
    Reproject depth from left-eye view to RGB camera view.

    x_offset, y_offset: pixel corrections applied after projection to compensate
    for the physical offset between the depth sensor (left eye virtual camera)
    and the RGB passthrough camera.

    Returns: aligned depth (rgb_h, rgb_w) in millimeters, uint16
    """
    K = np.array(meta["intrinsic"]["K"], dtype=np.float64)
    cam_to_world = np.array(meta["camera_to_world"]["matrix_4x4"], dtype=np.float64)

    left_eye = meta["left_eye"]
    view_mat = unity_matrix_to_numpy(left_eye["view_matrix"])
    proj_mat = unity_matrix_to_numpy(left_eye["projection_matrix"])

    points_world, valid = unproject_depth(depth_mm, view_mat, proj_mat)
    pixels, cam_depths = project_to_camera(points_world, K, cam_to_world)

    rgb_h, rgb_w = rgb_shape[:2]
    aligned = np.zeros((rgb_h, rgb_w), dtype=np.float64)
    z_buffer = np.full((rgb_h, rgb_w), np.inf)

    dh, dw = depth_mm.shape
    for row in range(dh):
        for col in range(dw):
            if not valid[row, col]:
                continue
            px, py = pixels[row, col]
            px += x_offset
            py += y_offset
            z = cam_depths[row, col]
            if z <= 0:
                continue
            ix, iy = int(round(px)), int(round(py))
            if 0 <= ix < rgb_w and 0 <= iy < rgb_h:
                if z < z_buffer[iy, ix]:
                    z_buffer[iy, ix] = z
                    aligned[iy, ix] = depth_mm[row, col]

    # Fill holes: first dilation for small gaps, then inpaint for larger areas
    aligned_u16 = aligned.astype(np.uint16)
    kernel = np.ones((5, 5), np.uint8)
    mask = (aligned_u16 == 0).astype(np.uint8)
    dilated = cv2.dilate(aligned_u16, kernel, iterations=3)
    aligned_u16 = np.where(mask & (dilated > 0), dilated, aligned_u16)

    # Use OpenCV inpainting for remaining holes (FOV boundary areas)
    remaining_holes = (aligned_u16 == 0).astype(np.uint8) * 255
    if np.count_nonzero(remaining_holes) > 0:
        temp = aligned_u16.astype(np.float32)
        inpainted = cv2.inpaint(temp, remaining_holes, inpaintRadius=10, flags=cv2.INPAINT_TELEA)
        aligned_u16 = np.where(aligned_u16 == 0, inpainted.astype(np.uint16), aligned_u16)

    return aligned_u16


def depth_to_colormap(depth_mm: np.ndarray, max_depth_m: float = 5.0):
    depth_m = depth_mm.astype(np.float32) / 1000.0
    valid = depth_m > 0
    clipped = np.clip(depth_m, 0, max_depth_m)
    normed = (clipped / max_depth_m * 255).astype(np.uint8)
    normed[~valid] = 0
    cmap = cv2.applyColorMap(normed, cv2.COLORMAP_TURBO)
    cmap[~valid] = 0
    return cmap


def main():
    parser = argparse.ArgumentParser(description="Align Quest 3 depth to RGB camera")
    parser.add_argument("--capture", required=True, help="Capture directory")
    parser.add_argument("--id", type=int, default=0, help="Capture ID")
    parser.add_argument("--vis", action="store_true", help="Save visualization")
    parser.add_argument("--x-offset", type=float, default=-30.0,
                        help="Horizontal pixel offset for depth-to-RGB alignment (default: -30)")
    parser.add_argument("--y-offset", type=float, default=-100.0,
                        help="Vertical pixel offset for depth-to-RGB alignment (default: -100)")
    args = parser.parse_args()

    rgb, depth, meta = load_capture(args.capture, args.id)
    print(f"RGB: {rgb.shape}, Depth: {depth.shape} ({depth.dtype})")

    if "left_eye" not in meta:
        print("ERROR: This capture doesn't have left_eye data.")
        print("Rebuild the Unity app with updated SnapshotCapture.cs and recapture.")
        return

    print(f"Aligning depth to RGB camera view (x_offset={args.x_offset}, y_offset={args.y_offset})...")
    aligned = align_depth_to_rgb(depth, meta, rgb.shape,
                                  x_offset=args.x_offset, y_offset=args.y_offset)

    valid_count = np.count_nonzero(aligned)
    total = aligned.size
    print(f"Aligned depth: {aligned.shape}, valid pixels: {valid_count}/{total} ({valid_count/total*100:.1f}%)")

    if valid_count > 0:
        valid_vals = aligned[aligned > 0].astype(np.float32) / 1000.0
        print(f"Range: {valid_vals.min():.3f}m - {valid_vals.max():.3f}m, median: {np.median(valid_vals):.3f}m")

    out_path = os.path.join(args.capture, f"capture_{args.id:03d}_depth_aligned.png")
    cv2.imwrite(out_path, aligned)
    print(f"Saved aligned depth to {out_path}")

    if args.vis:
        cmap_orig = depth_to_colormap(cv2.resize(depth, (rgb.shape[1], rgb.shape[0]),
                                                   interpolation=cv2.INTER_NEAREST))
        cmap_aligned = depth_to_colormap(aligned)
        overlay = cv2.addWeighted(rgb, 0.5, cmap_aligned, 0.5, 0)

        vis = np.hstack([rgb, cmap_orig, cmap_aligned, overlay])
        vis_path = os.path.join(args.capture, f"capture_{args.id:03d}_alignment_vis.png")
        cv2.imwrite(vis_path, vis)
        print(f"Saved visualization to {vis_path}")


if __name__ == "__main__":
    main()
