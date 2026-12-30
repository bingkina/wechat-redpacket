# 微信异形红包封面 · wechat-redpacket

用透明插画制作微信静态红包封面、封面挂件、聊天气泡挂件和独立详情图。你可以在支持 [SKILL.md](SKILL.md) 的助手中描述想法，也可以用 Python 脚本排版已有插画、查看模拟效果并打包。

## 在助手中使用

将仓库放在 Codex 的技能目录 `~/.codex/skills/wechat-redpacket`，确保助手使用的 Python 能导入 Pillow 和 NumPy。新开会话后可以这样说：

> 用 wechat-redpacket 做一款橘猫红包。两只耳朵探出封面，气泡上露出半张脸，拆开后橘猫抱着金桔。先给我看预览。

从文字创作插画需要助手具备生图能力。命令行只处理已有图片。

## 在命令行制作

### 1. 准备环境和插画

在仓库根目录运行以下命令。示例适用于 macOS 和 Linux。

```bash
python3 -m venv ~/.venvs/wechat-redpacket
source ~/.venvs/wechat-redpacket/bin/activate
python -m pip install Pillow numpy
python scripts/export.py --help
mkdir -p ../work/cat
```

把两张有透明背景、轮廓完整的 PNG 放进 `../work/cat/`。用 `hero.png` 做封面和气泡，用 `detail.png` 表现拆开后的新动作。在同一目录新建 `design.json`，图片路径相对于该文件解析。

```json
{
  "hero": "hero.png",
  "detail": "detail.png"
}
```

### 2. 查看初稿

```bash
python scripts/export.py preview ../work/cat/design.json
```

打开终端打印的 `02-效果预览` 目录，查看同级的 `检查报告.txt`。两张图足以试排主体，默认探头可能露出封面上角，气泡下方也没有装饰。若报告标记“仅供对比”，先补齐素材再预览。

### 3. 补齐封面和气泡挂件

在配置旁放入以下两张透明 PNG，再将 `design.json` 更新为下方示例。

- **rim.png** 使用 1053 × 1746 透明画布。顶部包住封面左右上角，沿左右各 48 px 的外侧带连续向下延伸，在腰封下方（y ≥ 1650）向内弯曲并连成底饰。两侧用错落的凸起、收腰和叠压表现厚度，中间留空，避免遮住主体。底饰应按比例缩放，横向不足时延续纹样。检查报告会提醒长段近直线和过薄的封面底饰，供调整构图参考，不影响导出资格。
- **tail.png** 用于气泡底部。避免平直横条，让卷尾、飘带等装饰跨过 y = 324 的气泡底边。气泡挂件的第 96 至 311 行（从 0 计数）必须完全透明。

```json
{
  "hero": "hero.png",
  "detail": "detail.png",
  "decoration": "rim.png",
  "bottom": "tail.png",
  "bubble_bottom_box": [100, 312, 380, 382]
}
```

坐标框按 `[左, 上, 右, 下]` 填写，单位为像素。单独设计顶部时可增加 `"crest": "crest.png", "crest_box": [0, 0, 1053, 255]`。想让整个封面沿插画轮廓展开，可在上述配置中增加 `"full": "full.png"` 和 `"full_box": [0, 0, 1053, 1260]`，并提供对应的透明主视觉。更多构图建议见[素材准备](references/creative.md)。

重新运行第 2 步的预览命令。放大检查四角和两侧接缝，核对头像、祝福语、腰封和金币是否挡住主体，再检查收发两种气泡和详情页裁切。发生自动适配时，对照原稿和适配版。

### 4. 确认后导出

确认当前预览后，将下方占位文字替换为终端打印的 20 位版本号。输出路径须使用尚不存在的 ZIP 文件名。

```bash
python scripts/export.py export ../work/cat/design.json \
  --confirmed '替换为当前预览版本号' \
  --out ../work/cat/cat-v1.zip
```

预览缓存位于配置旁的 `.wechat-redpacket/`。导出会核对当前版本、输入和候选文件。修改图片或配置后请重新预览并确认，不要直接编辑缓存。若提示同版本缓存发生变化，先将报错指定的版本目录移出缓存，再重新预览。

## 上传素材

仅将 ZIP 内 `01-上传素材` 的四张图用于平台上传。`02-效果预览` 供检查，`03-高清母图` 供留档。气泡背景还需在平台按预览调整取景。脚本只做本地检查，最终效果和审核结果以微信平台为准。

| 素材 | 像素尺寸 | 大小上限 |
| --- | --- | --- |
| 封面图、红包详情图 | 各 957 × 1278 | 每张 500 KB |
| 封面挂件 | 1053 × 1746 | 300 KB |
| 气泡挂件 | 480 × 384 | 300 KB |

本项目使用 20261130 版模板。查阅[模板约束与来源](references/rules.md)了解透明区域、遮挡和素材要求。参与维护前请阅读 [AGENTS.md](AGENTS.md)。
