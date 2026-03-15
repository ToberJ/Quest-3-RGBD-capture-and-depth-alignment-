# 3D BBox Visualization Demo — Quest 3 Setup

在 Quest 3 的 Passthrough（透视）画面上叠加 3D wireframe bounding boxes。

## 前提

- Unity 2022.3 LTS 或 Unity 6
- Meta Quest 3 已开启开发者模式
- USB 线连好电脑

## 步骤

### 1. 创建 Unity 项目

- Unity Hub → New Project → **3D (URP)** → 取名如 `BBoxDemo`
- Build Settings → 切换平台到 **Android**

### 2. 安装 Meta XR SDK

打开 **Window > Package Manager**，点 **+** → **Add package by name**，依次添加：

```
com.meta.xr.sdk.core
```

等安装完成（会弹出 Project Setup Tool）。

### 3. 项目设置

打开 **Meta > Tools > Project Setup Tool**，点 **Fix All** 修复所有问题。

关键设置（自动修复后确认）：
- Graphics API: **Vulkan** only
- Minimum API Level: **Android 10 (API 29)**
- Target Architecture: **ARM64**

### 4. 场景搭建

1. **删除** Hierarchy 里默认的 Main Camera
2. 打开 **Meta > Tools > Building Blocks**
3. 添加 **Camera Rig** 积木块
4. 添加 **Passthrough** 积木块
5. 选中 Camera Rig 上的 `OVRManager` 组件，确认：
   - Passthrough Support = **Required**
   - Insight Passthrough → Enabled = **checked**

### 5. 添加 BBox 脚本

1. 把 `BBoxVisualizer.cs` 拖到 Unity 项目的 `Assets/Scripts/` 文件夹
2. 在 Hierarchy 里创建一个 **空 GameObject**，取名 `BBoxVisualizer`
3. 给它添加 `BBoxVisualizer` 组件
4. Inspector 里可以调节：
   - **Bbox Json File**: `sample_bboxes.json`（默认值，读取 StreamingAssets 里的 JSON）
   - **Line Width**: 线宽，默认 0.005m
   - **Show Labels**: 是否显示标签

### 6. 添加 BBox 数据

把 `StreamingAssets/sample_bboxes.json` 复制到 Unity 项目的 `Assets/StreamingAssets/` 文件夹。

JSON 格式：

```json
{
  "boxes": [
    {
      "label": "Chair",
      "center": [0.5, 0.0, 1.5],
      "size": [0.6, 0.9, 0.6],
      "rotation": [0, 0, 0, 1],
      "color": [0.0, 1.0, 0.0]
    }
  ]
}
```

字段说明：
- **center**: 世界坐标 [x, y, z]，单位米，相对于头盔开机位置
- **size**: 包围盒尺寸 [宽, 高, 深]，单位米
- **rotation**: 四元数 [x, y, z, w]，可省略（默认无旋转）
- **color**: RGB 颜色 [r, g, b]，0-1 范围，可省略（默认绿色）

### 7. Build & Run

1. USB 连接 Quest 3
2. **File > Build Settings > Build and Run**
3. 等待编译部署完成
4. 戴上头盔，就能看到真实世界上叠加了彩色的 3D 线框包围盒

## 自定义 BBox

### 方式一：编辑 JSON

修改 `Assets/StreamingAssets/sample_bboxes.json`，重新 Build。

### 方式二：代码中修改 Demo Boxes

编辑 `BBoxVisualizer.cs` 中的 `CreateDemoBoxes()` 方法，直接在代码里定义 bbox。
当 JSON 文件不存在时会自动使用这些 demo boxes。

### 方式三：运行时动态添加（进阶）

从其他脚本调用：

```csharp
var vis = FindObjectOfType<BBoxVisualizer>();
// BBoxVisualizer 已暴露 CreateBoxVisual 方法
// 可扩展为 public 来支持运行时动态添加
```

## 坐标系说明

- Quest 3 使用右手坐标系（Unity 默认）
- Y 轴朝上，X 轴朝右，Z 轴朝前
- 原点 = 头盔开机时的位置（地面中心）
- center 的 Y=0 大约在地面高度，Y=1.5 大约在眼睛高度
