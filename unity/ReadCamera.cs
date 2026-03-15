using UnityEngine;
using UnityEngine.UI;
using Meta.XR.MRUtilityKit;

/// <summary>
/// Reads RGB frames from Quest 3's front-facing passthrough cameras.
///
/// Setup:
/// 1. Add PassthroughCameraAccess component to a GameObject in your scene
/// 2. Attach this script to the same or another GameObject
/// 3. Drag the PassthroughCameraAccess reference into the inspector
/// 4. Optionally assign a RawImage to display the camera feed
/// </summary>
public class ReadCamera : MonoBehaviour
{
    [SerializeField] private PassthroughCameraAccess cameraAccess;

    [Tooltip("Optional UI element to display the camera feed")]
    [SerializeField] private RawImage displayImage;

    [Tooltip("Log frame info every N frames (0 = disabled)")]
    [SerializeField] private int logInterval = 60;

    private int frameCount;
    private Texture2D lastTexture;

    void Update()
    {
        if (cameraAccess == null)
            return;

        Texture2D tex = cameraAccess.GetTexture();
        if (tex == null)
            return;

        lastTexture = tex;

        if (displayImage != null)
            displayImage.texture = tex;

        frameCount++;
        if (logInterval > 0 && frameCount % logInterval == 0)
        {
            var intrinsics = cameraAccess.Intrinsics;
            Debug.Log($"[ReadCamera] Frame {frameCount}: " +
                      $"Resolution={tex.width}x{tex.height}, " +
                      $"FocalLength=({intrinsics.FocalLength.x:F1}, {intrinsics.FocalLength.y:F1}), " +
                      $"PrincipalPoint=({intrinsics.PrincipalPoint.x:F1}, {intrinsics.PrincipalPoint.y:F1})");
        }
    }

    /// <summary>
    /// Get the current camera frame as a Color32 array (CPU-readable pixels).
    /// Call this from other scripts when you need the raw pixel data.
    /// </summary>
    public Color32[] GetPixels()
    {
        if (lastTexture == null)
            return null;
        return lastTexture.GetPixels32();
    }

    /// <summary>
    /// Get the current camera texture (GPU texture).
    /// </summary>
    public Texture2D GetTexture()
    {
        return lastTexture;
    }

    /// <summary>
    /// Get camera intrinsics (focal length, principal point, etc.)
    /// </summary>
    public PassthroughCameraAccess.CameraIntrinsicsData GetIntrinsics()
    {
        if (cameraAccess == null)
            return default;
        return cameraAccess.Intrinsics;
    }

    /// <summary>
    /// Get the world-space pose of the camera at the current timestamp.
    /// </summary>
    public Pose GetCameraPose()
    {
        if (cameraAccess == null)
            return Pose.identity;
        return cameraAccess.GetCameraPose();
    }

    /// <summary>
    /// Save the current frame to Quest storage as a PNG file.
    /// </summary>
    public void SaveFrameToDisk(string filename = null)
    {
        if (lastTexture == null)
        {
            Debug.LogWarning("[ReadCamera] No texture available to save");
            return;
        }

        if (filename == null)
            filename = $"frame_{System.DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}.png";

        byte[] png = lastTexture.EncodeToPNG();
        string path = System.IO.Path.Combine(Application.persistentDataPath, filename);
        System.IO.File.WriteAllBytes(path, png);
        Debug.Log($"[ReadCamera] Saved frame to {path}");
    }
}
