# Unity Project Setup for Quest 3 RGB+Depth

## Prerequisites

- Meta Quest 3 or Quest 3S with Horizon OS v74+
- Unity 2022.3.58f1 or Unity 6000.0.38f1+
- Meta XR Core SDK v67+
- Mixed Reality Utility Kit (MRUK) v81+

## Step-by-step Setup

### 1. Create Unity Project

- Create a new **3D (URP)** project in Unity Hub
- Set platform to **Android** in Build Settings

### 2. Install Meta XR SDK

Via Unity Package Manager, add these packages:
- `com.meta.xr.sdk.core` (Meta XR Core SDK)
- `com.meta.xr.mrutilitykit` (Mixed Reality Utility Kit)

Or install from Meta's developer site: https://developers.meta.com/horizon/downloads/package/meta-xr-sdk-all-in-one-upm

### 3. Project Settings

Open **Meta > Tools > Project Setup Tool** and fix all issues. Key settings:

- **Graphics API**: Vulkan only (remove OpenGLES)
- **Stereo Rendering Mode**: Multiview
- **Minimum API Level**: Android 10 (API 29)
- **Target Architecture**: ARM64

### 4. Scene Setup

1. Delete the default Main Camera
2. Add **Camera Rig** via Meta > Tools > Building Blocks
3. Add **Passthrough** building block
4. On the OVRManager (on Camera Rig), enable:
   - **Passthrough Support**: Required
   - **Enable Passthrough Camera Access**: checked
5. Add **EnvironmentDepthManager** component to Camera Rig
   - This enables the Depth API automatically

### 5. Add Scripts

1. Create a new empty GameObject called "CameraReader"
2. Add **PassthroughCameraAccess** component (from MRUK)
   - Set **CameraPosition** to Left (or Right)
   - Set **RequestedResolution** to 1280x960
3. Add **ReadCamera.cs** script, drag the PassthroughCameraAccess reference
4. Add **ReadDepth.cs** script

### 6. Permissions (AndroidManifest.xml)

Ensure these permissions are in your manifest:

```xml
<uses-permission android:name="horizonos.permission.HEADSET_CAMERA" />
<uses-permission android:name="com.oculus.permission.USE_SCENE" />
<uses-feature android:name="android.hardware.camera2.any" android:required="true" />
```

Use Meta > Tools > Update AndroidManifest.xml to auto-generate, then verify the permissions are present.

### 7. Build & Deploy

1. Connect Quest 3 via USB
2. Build and Run (Ctrl+B)
3. On first launch, grant camera and scene permissions when prompted

## Accessing Data

### From ReadCamera.cs

```csharp
ReadCamera cam = FindObjectOfType<ReadCamera>();
Color32[] pixels = cam.GetPixels();      // CPU pixel data
Texture2D tex = cam.GetTexture();        // GPU texture
Pose pose = cam.GetCameraPose();         // 6DOF pose
var intrinsics = cam.GetIntrinsics();    // fx, fy, cx, cy
cam.SaveFrameToDisk();                   // Save PNG to Quest storage
```

### From ReadDepth.cs

```csharp
ReadDepth depth = FindObjectOfType<ReadDepth>();
if (depth.HasNewData)
{
    float[] depthData = depth.GetDepthData();    // flat float array in meters
    float d = depth.GetDepthAt(640, 480);        // depth at pixel (640,480)
    depth.SaveDepthToDisk();                     // Save raw to Quest storage
}
```

### Pull saved files from Quest

```bash
adb pull /sdcard/Android/data/<your.app.package>/files/ ./captured_data/
```

## Reference Projects

- Passthrough Camera samples: https://github.com/oculus-samples/Unity-PassthroughCameraApiSamples
- Depth API samples: https://github.com/oculus-samples/Unity-DepthAPI
- QuestCameraKit (community): https://github.com/xrdevrob/QuestCameraKit
