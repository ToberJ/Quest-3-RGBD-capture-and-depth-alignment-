using System;
using System.IO;
using UnityEngine;
using UnityEngine.UI;
using Meta.XR;

/// <summary>
/// Captures a snapshot (RGB + intrinsic + extrinsic) from the Quest 3
/// left passthrough camera when a controller button is pressed.
///
/// Features:
///   - Screen flash on capture
///   - Floating HUD panel showing capture stats
///   - Saves PNG + JSON to Application.persistentDataPath
///
/// Retrieve via: adb pull /sdcard/Android/data/&lt;package&gt;/files/ ./captures/
/// </summary>
public class SnapshotCapture : MonoBehaviour
{
    [Header("Camera")]
    [SerializeField] private PassthroughCameraAccess cameraAccess;

    [Header("Capture Settings")]
    public OVRInput.Button captureButton = OVRInput.Button.PrimaryIndexTrigger;
    public OVRInput.Controller controller = OVRInput.Controller.RTouch;
    public float captureCooldown = 0.5f;

    [Header("Feedback")]
    public AudioClip shutterSound;

    int _captureCount;
    float _lastCaptureTime;
    string _saveDir;
    AudioSource _audioSource;

    // HUD
    Canvas _hudCanvas;
    Text _hudText;
    Image _flashImage;
    float _flashAlpha;
    string _lastStatus = "Ready - Press right trigger to capture";

    void Start()
    {
        _saveDir = Application.persistentDataPath;
        Debug.Log($"[SnapshotCapture] Save directory: {_saveDir}");

        if (cameraAccess == null)
        {
            cameraAccess = FindAnyObjectByType<PassthroughCameraAccess>();
            if (cameraAccess == null)
                Debug.LogError("[SnapshotCapture] PassthroughCameraAccess not found!");
        }

        if (shutterSound != null)
        {
            _audioSource = gameObject.AddComponent<AudioSource>();
            _audioSource.playOnAwake = false;
        }

        int existing = Directory.GetFiles(_saveDir, "capture_*.png").Length;
        _captureCount = existing;

        CreateHUD();
        UpdateHUD();
    }

    void Update()
    {
        // Fade out flash
        if (_flashAlpha > 0)
        {
            _flashAlpha -= Time.deltaTime * 4f;
            if (_flashAlpha < 0) _flashAlpha = 0;
            _flashImage.color = new Color(1, 1, 1, _flashAlpha);
        }

        if (OVRInput.GetDown(captureButton, controller))
        {
            if (Time.time - _lastCaptureTime < captureCooldown)
                return;
            _lastCaptureTime = Time.time;
            Capture();
        }
    }

    void Capture()
    {
        if (cameraAccess == null)
        {
            _lastStatus = "ERROR: No camera access";
            UpdateHUD();
            return;
        }

        Texture tex = cameraAccess.GetTexture();
        if (tex == null)
        {
            _lastStatus = "WAITING: Camera not ready...";
            UpdateHUD();
            return;
        }

        long timestampMs = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        string baseName = $"capture_{_captureCount:D3}";

        // Convert Texture to Texture2D
        RenderTexture rt = RenderTexture.GetTemporary(tex.width, tex.height, 0);
        Graphics.Blit(tex, rt);
        Texture2D tex2d = new Texture2D(tex.width, tex.height, TextureFormat.RGBA32, false);
        RenderTexture prev = RenderTexture.active;
        RenderTexture.active = rt;
        tex2d.ReadPixels(new Rect(0, 0, tex.width, tex.height), 0, 0);
        tex2d.Apply();
        RenderTexture.active = prev;
        RenderTexture.ReleaseTemporary(rt);

        byte[] png = tex2d.EncodeToPNG();
        Destroy(tex2d);

        string pngPath = Path.Combine(_saveDir, $"{baseName}.png");
        File.WriteAllBytes(pngPath, png);

        // Gather camera data
        var intrinsics = cameraAccess.Intrinsics;
        Pose cameraPose = cameraAccess.GetCameraPose();

        Vector3 hmdPos = Vector3.zero;
        Quaternion hmdRot = Quaternion.identity;
        var cameraRig = FindAnyObjectByType<OVRCameraRig>();
        if (cameraRig != null)
        {
            hmdPos = cameraRig.centerEyeAnchor.position;
            hmdRot = cameraRig.centerEyeAnchor.rotation;
        }

        Matrix4x4 camToWorld = Matrix4x4.TRS(cameraPose.position, cameraPose.rotation, Vector3.one);

        string json = BuildJson(
            _captureCount, timestampMs, baseName,
            tex.width, tex.height,
            intrinsics, cameraPose, camToWorld,
            hmdPos, hmdRot
        );

        string jsonPath = Path.Combine(_saveDir, $"{baseName}.json");
        File.WriteAllText(jsonPath, json);

        _captureCount++;

        // Flash
        _flashAlpha = 0.6f;

        // Update HUD
        _lastStatus = $"CAPTURED #{_captureCount - 1}\n" +
                      $"  File: {baseName}.png\n" +
                      $"  Size: {tex.width}x{tex.height}\n" +
                      $"  Cam pos: ({cameraPose.position.x:F2}, {cameraPose.position.y:F2}, {cameraPose.position.z:F2})\n" +
                      $"  HMD pos: ({hmdPos.x:F2}, {hmdPos.y:F2}, {hmdPos.z:F2})\n" +
                      $"  fx={intrinsics.FocalLength.x:F1}  fy={intrinsics.FocalLength.y:F1}\n" +
                      $"  cx={intrinsics.PrincipalPoint.x:F1}  cy={intrinsics.PrincipalPoint.y:F1}";
        UpdateHUD();

        Debug.Log($"[SnapshotCapture] Captured #{_captureCount - 1}: {pngPath}");

        if (_audioSource != null && shutterSound != null)
            _audioSource.PlayOneShot(shutterSound);
    }

    void CreateHUD()
    {
        // World-space canvas that follows the head
        var canvasGo = new GameObject("SnapshotHUD");
        canvasGo.transform.SetParent(transform);
        _hudCanvas = canvasGo.AddComponent<Canvas>();
        _hudCanvas.renderMode = RenderMode.WorldSpace;

        var scaler = canvasGo.AddComponent<CanvasScaler>();
        scaler.dynamicPixelsPerUnit = 10;

        canvasGo.AddComponent<GraphicRaycaster>();

        RectTransform canvasRect = _hudCanvas.GetComponent<RectTransform>();
        canvasRect.sizeDelta = new Vector2(500, 250);
        canvasRect.localScale = Vector3.one * 0.001f;

        // Semi-transparent background panel
        var panelGo = new GameObject("Panel");
        panelGo.transform.SetParent(canvasGo.transform, false);
        var panelImg = panelGo.AddComponent<Image>();
        panelImg.color = new Color(0, 0, 0, 0.7f);
        var panelRect = panelGo.GetComponent<RectTransform>();
        panelRect.anchorMin = Vector2.zero;
        panelRect.anchorMax = Vector2.one;
        panelRect.offsetMin = Vector2.zero;
        panelRect.offsetMax = Vector2.zero;

        // Text
        var textGo = new GameObject("Text");
        textGo.transform.SetParent(panelGo.transform, false);
        _hudText = textGo.AddComponent<Text>();
        _hudText.font = Font.CreateDynamicFontFromOSFont("Arial", 14);
        _hudText.fontSize = 22;
        _hudText.color = Color.white;
        _hudText.alignment = TextAnchor.UpperLeft;
        _hudText.horizontalOverflow = HorizontalWrapMode.Wrap;
        _hudText.verticalOverflow = VerticalWrapMode.Truncate;

        var textRect = textGo.GetComponent<RectTransform>();
        textRect.anchorMin = Vector2.zero;
        textRect.anchorMax = Vector2.one;
        textRect.offsetMin = new Vector2(10, 10);
        textRect.offsetMax = new Vector2(-10, -10);

        // Full-screen flash overlay (separate canvas)
        var flashCanvasGo = new GameObject("FlashCanvas");
        flashCanvasGo.transform.SetParent(transform);
        var flashCanvas = flashCanvasGo.AddComponent<Canvas>();
        flashCanvas.renderMode = RenderMode.WorldSpace;
        var flashRect = flashCanvas.GetComponent<RectTransform>();
        flashRect.sizeDelta = new Vector2(2000, 2000);
        flashRect.localScale = Vector3.one * 0.001f;

        var flashGo = new GameObject("Flash");
        flashGo.transform.SetParent(flashCanvasGo.transform, false);
        _flashImage = flashGo.AddComponent<Image>();
        _flashImage.color = new Color(1, 1, 1, 0);
        var fRect = flashGo.GetComponent<RectTransform>();
        fRect.anchorMin = Vector2.zero;
        fRect.anchorMax = Vector2.one;
        fRect.offsetMin = Vector2.zero;
        fRect.offsetMax = Vector2.zero;
    }

    void UpdateHUD()
    {
        if (_hudText == null) return;
        _hudText.text = $"[Snapshot Capture]\n" +
                        $"Total: {_captureCount} captures\n" +
                        $"Trigger: Right Index\n" +
                        $"---\n" +
                        $"{_lastStatus}";
    }

    void LateUpdate()
    {
        if (_hudCanvas == null) return;

        // Position HUD in front of the user, slightly below eye level
        var cameraRig = FindAnyObjectByType<OVRCameraRig>();
        if (cameraRig != null)
        {
            Transform head = cameraRig.centerEyeAnchor;
            Vector3 forward = head.forward;
            forward.y = 0;
            forward.Normalize();

            // HUD: 1.5m in front, 0.3m below eye level
            _hudCanvas.transform.position = head.position + forward * 1.5f + Vector3.down * 0.3f;
            _hudCanvas.transform.rotation = Quaternion.LookRotation(forward, Vector3.up);

            // Flash: right in front of face
            if (_flashImage != null)
            {
                _flashImage.transform.root.position = head.position + head.forward * 0.5f;
                _flashImage.transform.root.rotation = head.rotation;
            }
        }
    }

    string BuildJson(
        int captureId, long timestampMs, string baseName,
        int width, int height,
        PassthroughCameraAccess.CameraIntrinsics intrinsics,
        Pose cameraPose, Matrix4x4 camToWorld,
        Vector3 hmdPos, Quaternion hmdRot)
    {
        float fx = intrinsics.FocalLength.x;
        float fy = intrinsics.FocalLength.y;
        float cx = intrinsics.PrincipalPoint.x;
        float cy = intrinsics.PrincipalPoint.y;

        string m = FormatMatrix4x4(camToWorld);

        return $@"{{
  ""capture_id"": {captureId},
  ""timestamp_utc"": ""{DateTime.UtcNow:O}"",
  ""timestamp_ms"": {timestampMs},
  ""image_file"": ""{baseName}.png"",
  ""image_size"": [{width}, {height}],
  ""camera_side"": ""left"",
  ""intrinsic"": {{
    ""fx"": {fx:G},
    ""fy"": {fy:G},
    ""cx"": {cx:G},
    ""cy"": {cy:G},
    ""K"": [
      [{fx:G}, 0, {cx:G}],
      [0, {fy:G}, {cy:G}],
      [0, 0, 1]
    ]
  }},
  ""camera_to_world"": {{
    ""position"": [{cameraPose.position.x:G}, {cameraPose.position.y:G}, {cameraPose.position.z:G}],
    ""rotation_quat_xyzw"": [{cameraPose.rotation.x:G}, {cameraPose.rotation.y:G}, {cameraPose.rotation.z:G}, {cameraPose.rotation.w:G}],
    ""matrix_4x4"": {m}
  }},
  ""hmd_to_world"": {{
    ""position"": [{hmdPos.x:G}, {hmdPos.y:G}, {hmdPos.z:G}],
    ""rotation_quat_xyzw"": [{hmdRot.x:G}, {hmdRot.y:G}, {hmdRot.z:G}, {hmdRot.w:G}]
  }},
  ""coordinate_system"": {{
    ""origin"": ""guardian_floor_center"",
    ""up"": ""+Y"",
    ""right"": ""+X"",
    ""forward"": ""+Z"",
    ""handedness"": ""right"",
    ""units"": ""meters""
  }}
}}";
    }

    string FormatMatrix4x4(Matrix4x4 m)
    {
        return $@"[
      [{m.m00:G}, {m.m01:G}, {m.m02:G}, {m.m03:G}],
      [{m.m10:G}, {m.m11:G}, {m.m12:G}, {m.m13:G}],
      [{m.m20:G}, {m.m21:G}, {m.m22:G}, {m.m23:G}],
      [{m.m30:G}, {m.m31:G}, {m.m32:G}, {m.m33:G}]
    ]";
    }
}
