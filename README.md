# Quest 3 RGB+Depth Capture & Export

Capture RGB images, depth maps, and camera parameters from Meta Quest 3.

## Directory Structure

```
quest3-rgbd-capture/
├── scripts/              # Python processing scripts
│   ├── read_rgb.py       # Convert YUV → RGB
│   ├── read_depth.py     # Decode raw depth maps
│   ├── read_intrinsics.py# Parse camera intrinsics & poses
│   ├── visualize_rgbd.py # Visualize RGB+Depth
│   └── export_frames.py  # Export RGB + intrinsic + extrinsic per frame
├── unity/                # Unity C# scripts for Quest 3
│   ├── ReadCamera.cs
│   ├── ReadDepth.cs
│   ├── BBoxVisualizer.cs
│   └── *.md              # Setup instructions
├── data/                 # Raw captured sessions
│   └── <session_folder>/
├── output/               # Processed output
│   ├── rgb/
│   ├── depth/
│   └── exports/          # Per-frame JSON + PNG
├── tools/                # APK and utilities
│   └── OpenQuestCapture.apk
└── requirements.txt
```

## Quick Start

### 1. Capture data on Quest 3

Install OpenQuestCapture (`tools/OpenQuestCapture.apk`) via adb, record a session,
then pull data:

```bash
adb install tools/OpenQuestCapture.apk
# Record on Quest 3, then:
adb pull /sdcard/Download/<session>.zip .
unzip <session>.zip -d data/
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Export frames with camera parameters

```bash
python scripts/export_frames.py --session data/<session_folder> --output output/exports
```

This outputs per-frame:
- `frame_NNN_<timestamp>.png` — RGB image (1280x960)
- `frame_NNN_<timestamp>.json` — metadata with:
  - **intrinsic**: fx, fy, cx, cy, 3x3 K matrix
  - **extrinsic**: camera-to-world 4x4 matrix, position, quaternion
  - **coordinate_system**: origin = guardian floor center, Y-up, right-handed, meters

### 4. Other processing scripts

```bash
# Convert YUV to PNG (left/right separated)
python scripts/read_rgb.py --session data/<session> --output output/rgb

# Decode depth maps (optionally resize to match RGB)
python scripts/read_depth.py --session data/<session> --output output/depth --match-rgb

# Visualize RGB+Depth side by side
python scripts/visualize_rgbd.py --session data/<session>

# Print intrinsics and poses
python scripts/read_intrinsics.py --session data/<session>
```

## Coordinate System

- **Origin (0,0,0)**: Guardian floor center (fixed world point set at headset setup)
- **Y-axis**: up
- **X-axis**: right
- **Z-axis**: forward
- **Units**: meters
- **Handedness**: right-handed (same as Unity)

### Transform chain

```
World origin (guardian floor center)
  └─ HMD pose (hmd_poses.csv: position + quaternion in world frame)
       └─ Camera extrinsic (camera_characteristics.json: offset from HMD gyroscope)
            └─ Camera intrinsic (fx, fy, cx, cy: pixel projection)
```

`camera_world_pose = hmd_world_pose × camera_to_hmd_extrinsic`

## Unity Real-time Access

See `unity/` for C# scripts that read RGB + Depth in real-time on Quest 3.
See `unity/bbox_demo_setup.md` for 3D bounding box visualization demo.
