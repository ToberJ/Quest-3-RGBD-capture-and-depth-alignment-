using UnityEngine;
using UnityEngine.Rendering;
using Unity.Collections;

/// <summary>
/// Reads Quest 3 depth buffer to CPU-accessible float array.
///
/// The Quest 3 Depth API provides depth as a GPU texture via EnvironmentDepthManager.
/// This script reads that texture back to the CPU using AsyncGPUReadback so you can
/// access per-pixel depth values in meters.
///
/// Setup:
/// 1. Add EnvironmentDepthManager to your scene (from Meta XR Core SDK)
/// 2. Ensure Vulkan graphics API and Multiview stereo rendering
/// 3. Enable Passthrough and request USE_SCENE permission
/// 4. Attach this script to any GameObject
/// </summary>
public class ReadDepth : MonoBehaviour
{
    [Tooltip("How often to read depth back from GPU (seconds). Lower = more frequent but heavier.")]
    [SerializeField] private float readbackInterval = 0.1f;

    [Tooltip("Log depth stats every N readbacks (0 = disabled)")]
    [SerializeField] private int logInterval = 10;

    private float lastReadbackTime;
    private int readbackCount;

    private float[] latestDepthData;
    private int depthWidth;
    private int depthHeight;
    private bool hasNewData;

    /// <summary>True when new depth data is available since the last call to GetDepthData().</summary>
    public bool HasNewData => hasNewData;
    public int Width => depthWidth;
    public int Height => depthHeight;

    void Update()
    {
        if (Time.time - lastReadbackTime < readbackInterval)
            return;

        lastReadbackTime = Time.time;
        RequestDepthReadback();
    }

    private void RequestDepthReadback()
    {
        // EnvironmentDepthManager sets global shader textures.
        // The depth texture is bound as _EnvironmentDepthTexture.
        // We access it via Shader.GetGlobalTexture.
        Texture depthTex = Shader.GetGlobalTexture("_EnvironmentDepthTexture");

        if (depthTex == null)
        {
            // Depth API may not be initialized yet or not supported
            return;
        }

        if (depthTex is RenderTexture rt)
        {
            AsyncGPUReadback.Request(rt, 0, TextureFormat.RFloat, OnReadbackComplete);
        }
        else if (depthTex is Texture2DArray texArray)
        {
            // Depth API uses Texture2DArray for stereo (left=0, right=1)
            // Read left eye depth (slice 0)
            AsyncGPUReadback.Request(texArray, 0, 0, texArray.width, 0, texArray.height, 0, 1,
                TextureFormat.RFloat, OnReadbackComplete);
        }
        else
        {
            Debug.LogWarning($"[ReadDepth] Unexpected depth texture type: {depthTex.GetType().Name}");
        }
    }

    private void OnReadbackComplete(AsyncGPUReadbackRequest request)
    {
        if (request.hasError)
        {
            Debug.LogError("[ReadDepth] GPU readback failed");
            return;
        }

        NativeArray<float> data = request.GetData<float>();

        depthWidth = request.width;
        depthHeight = request.height;

        if (latestDepthData == null || latestDepthData.Length != data.Length)
            latestDepthData = new float[data.Length];

        data.CopyTo(latestDepthData);
        hasNewData = true;
        readbackCount++;

        if (logInterval > 0 && readbackCount % logInterval == 0)
        {
            float minD = float.MaxValue, maxD = float.MinValue, sumD = 0;
            int validCount = 0;
            for (int i = 0; i < latestDepthData.Length; i++)
            {
                float d = latestDepthData[i];
                if (d > 0 && d < 100f)
                {
                    if (d < minD) minD = d;
                    if (d > maxD) maxD = d;
                    sumD += d;
                    validCount++;
                }
            }
            float meanD = validCount > 0 ? sumD / validCount : 0;
            Debug.Log($"[ReadDepth] #{readbackCount}: {depthWidth}x{depthHeight}, " +
                      $"range=[{minD:F2}m, {maxD:F2}m], mean={meanD:F2}m, " +
                      $"valid={validCount}/{latestDepthData.Length}");
        }
    }

    /// <summary>
    /// Get the latest depth data as a flat float array.
    /// Values are in meters. Invalid pixels may be 0 or negative.
    /// Resets HasNewData flag.
    /// </summary>
    public float[] GetDepthData()
    {
        hasNewData = false;
        return latestDepthData;
    }

    /// <summary>
    /// Get depth value at a specific pixel coordinate (in meters).
    /// Returns -1 if no data or out of bounds.
    /// </summary>
    public float GetDepthAt(int x, int y)
    {
        if (latestDepthData == null || x < 0 || y < 0 || x >= depthWidth || y >= depthHeight)
            return -1f;
        return latestDepthData[y * depthWidth + x];
    }

    /// <summary>
    /// Save the current depth frame as a raw binary file (float32, row-major).
    /// </summary>
    public void SaveDepthToDisk(string filename = null)
    {
        if (latestDepthData == null)
        {
            Debug.LogWarning("[ReadDepth] No depth data to save");
            return;
        }

        if (filename == null)
            filename = $"depth_{depthWidth}x{depthHeight}_{System.DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}.raw";

        string path = System.IO.Path.Combine(Application.persistentDataPath, filename);
        byte[] bytes = new byte[latestDepthData.Length * sizeof(float)];
        System.Buffer.BlockCopy(latestDepthData, 0, bytes, 0, bytes.Length);
        System.IO.File.WriteAllBytes(path, bytes);
        Debug.Log($"[ReadDepth] Saved {depthWidth}x{depthHeight} depth to {path}");
    }
}
