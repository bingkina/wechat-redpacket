# 微信异形红包封面 · wechat-redpacket

用透明插画制作微信静态红包封面、封面挂件、聊天气泡挂件和独立详情图。你可以在支持 [SKILL.md](SKILL.md) 的助手中描述想法，也可以用 Python 脚本排版已有插画、查看模拟效果并打包。

## 在助手中使用

将仓库放在 Codex 的技能目录 `~/.codex/skills/wechat-redpacket`，确保助手使用的 Python 能导入 Pillow 和 NumPy。新开会话后可以这样说：

> 用 wechat-redpacket 做一款橘猫红包。两只耳朵探出封面，气泡上露出半张脸，拆开后橘猫抱着金桔。先给我看预览。

从文字创作插画需要助手具备生图能力。命令行只处理已有图片。

## 从两张插画开始

在仓库根目录运行以下命令。示例适用于 macOS 和 Linux，已验证的环境为 Python 3.9.6、Pillow 11.3.0 和 NumPy 2.0.2。

```bash
python3 -m venv ~/.venvs/wechat-redpacket
source ~/.venvs/wechat-redpacket/bin/activate
python -m pip install Pillow numpy
mkdir -p ../work/cat
```

把两张有透明背景、轮廓完整的 PNG 放进 `../work/cat/`。用 `hero.png` 做封面和气泡，用 `detail.png` 表现拆开后的新动作。在同一目录新建 `design.json`，图片路径相对于该文件解析。

```json
{
  "hero": "hero.png",
  "detail": "detail.png"
}
```

### 预览

```bash
python scripts/export.py preview ../work/cat/design.json
```

打开终端打印的 `02-效果预览` 目录，检查头像、祝福语、腰封和金币是否挡住主体。如果发生自动适配，比较原稿和适配版。修改图片或配置后重新预览，使用最新的 20 位版本号。

想让整个封面沿插画轮廓展开，可在上述配置中增加 `"full": "full.png"` 和 `"full_box": [0, 0, 1053, 1260]`，并提供对应的透明主视觉。更多构图建议见[素材准备](references/creative.md)。

### 确认后导出

确认当前预览后，将下方占位文字替换为实际版本号。输出路径须使用尚不存在的 ZIP 文件名。

```bash
python scripts/export.py export ../work/cat/design.json \
  --confirmed '替换为当前预览版本号' \
  --out ../work/cat/cat-v1.zip
```

仅将 ZIP 内 `01-上传素材` 的四张图用于平台上传。气泡背景还需在平台按预览调整取景。脚本只做本地检查，最终效果和审核结果以微信平台为准。

| 素材 | 像素尺寸 | 大小上限 |
| --- | --- | --- |
| 封面图、红包详情图 | 各 957 × 1278 | 每张 500 KB |
| 封面挂件 | 1053 × 1746 | 300 KB |
| 气泡挂件 | 480 × 384 | 300 KB |

本项目使用 20261130 版模板。查阅[模板约束与来源](references/rules.md)了解透明区域、遮挡和素材要求。参与维护前请阅读 [AGENTS.md](AGENTS.md)。
