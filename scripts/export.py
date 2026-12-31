"""Two explicit steps. A preview ID binds acceptance to exact input and output bytes."""

import argparse
import hashlib
import json
import os
import tempfile
import zipfile
from pathlib import Path

from layout import WAIST_CUT, render
from PIL import Image
from preview import preview
from validate import frame_guide, frame_gaps, waist_notes
from validate import ASSETS, SIZES, S, check, check_assets, digest, encode, ornament_issues, side_shape_notes, cover_bottom_notes, bubble_shape_notes, EDGE_REGIONS

FILES = [
    "sheet",
    "hero",
    "detail",
    "hero_override",
    "detail_override",
    "full",
    "crest",
    "background",
    "decoration",
    "bubble_cover",
    "bubble",
    "bottom",
    "cover_bottom",
    "corner_left",
    "corner_right",
    "detail_page",
    "font",
]
OPTIONS = [
    "cover_bottom_box",
    "corner_left_box",
    "corner_right_box",
    "bubble_bottom_box",
    "edge_fit",
    "height",
    "bands",
    "split",
    "peek",
    "bubble_peek",
    "dark",
    "light",
    "crop",
    "hero_box",
    "full_box",
    "crest_box",
    "detail_box",
    "label",
    "text_xy",
    "font_size",
    "ink",
]


def signature(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:20]


def source(config):
    cfg = json.loads(config.read_text())
    unknown = set(cfg) - set(FILES + OPTIONS)
    if unknown:
        raise ValueError("未知字段 " + str(unknown))
    cfg.setdefault("crop", [0, 215, 957, 566])
    sources = {"profile": digest(ASSETS / "sRGB.icc")}
    for name in FILES:
        if cfg.get(name):
            path = (config.parent / cfg[name]).resolve()
            cfg[name] = str(path)
            sources[name] = digest(path)
    return cfg, {
        "config": cfg,
        "inputs": sources,
        "layout": digest(ASSETS / "layout.json"),
    }


def manifest(folder):
    return {
        p.relative_to(folder).as_posix(): digest(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def frame_review(overlay):
    gaps, warnings = frame_gaps(overlay)
    return gaps, waist_notes(overlay) + warnings


def prepare(config):
    base = config.parent / ".wechat-redpacket"
    base.mkdir(exist_ok=True)
    current = base / (config.name + ".current")
    current.unlink(missing_ok=True)
    cfg, state = source(config)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        out = Path(tmp) / "package"
        upload = out / "01-上传素材"
        upload.mkdir(parents=True)
        masters = out / "03-高清母图"
        masters.mkdir()
        raw, notes, original = render(cfg)
        cut = WAIST_CUT in original
        info = {}
        images = {}
        for key, im in raw.items():
            im.save(
                masters / (key + ".png"), icc_profile=(ASSETS / "sRGB.icc").read_bytes()
            )
            meta = encode(upload, key, im)
            info[key] = meta
            with Image.open(upload / meta["file"]) as packed:
                images[key] = packed.convert("RGBA")
        for key in EDGE_REGIONS:
            if key == "封面挂件" and cut:
                info[key]["state"] = "仅供对比"
            issues = ornament_issues(key, images[key])
            if issues:
                info[key]["state"] = "仅供对比"
                notes.append("仅供对比，禁止导出：" + "，".join(issues) + "，请补齐后重新预览")
            elif key == "封面挂件":
                notes.extend(side_shape_notes(images[key]))
                notes.extend(cover_bottom_notes(images[key]))
                notes.append("封面挂件四边连通、两上角和底边覆盖通过，请放大检查四角及底饰下方有无露红")
            else:
                notes.extend(bubble_shape_notes(images[key]))
                notes.append("气泡挂件上下装饰通过，请检查发送和接收视角")
        notes.append("请对照原始素材和下角检查.png，分别核对左右下角比例、裁切和接缝。")
        gaps, warnings = frame_review(images["封面挂件"])
        notes.extend(warnings)
        notes.append("必看孔隙检查.png：左为合成效果，右侧青色标出疑似孔隙。逐段复核四边，"
                     "未标色处也要检查。非指定镂空出现明显露底、夹缝或断点，修复前不得确认或导出。")
        if warnings and all(m["state"] != "仅供对比" for m in info.values()):
            info["封面挂件"]["state"] = "待复核"
            notes.append("待复核：对照未裁母稿、孔隙检查.png 和边缘检查.png 逐项核实上述孔隙和腰封内缘。"
                         "记录复核结论，确认无异常并获用户确认后，导出须另加 --reviewed 当前版本号。")
        preview(out / "02-效果预览", images, cfg, original, gaps)
        report = [
            "微信红包封面 · 本地文件检查",
            "模板 " + S["version"],
            "平台预览及审核均未验证。仅上传 01 目录中的五个文件。",
        ]
        for m in info.values():
            report.append(
                f"{m['file']}  {m['size'][0]}×{m['size'][1]}  {m['bytes']} B  {m['state']}  {m['encoding'] or '无损'}"
            )
        report += [
            "气泡封面使用独立底图，居中等比裁切到 720×264。"
            if cfg.get("bubble_cover")
            else f"气泡封面从封面图取景 {cfg['crop']}，缩放到 720×264。",
            "检查头像、文字、边缘与详情裁切。人物肖像、商标或他人作品请准备证明。",
        ] + notes
        (out / "检查报告.txt").write_text("\n".join(report) + "\n")
        if source(config)[1] != state:
            raise ValueError("输入已改变，请重新预览")
        state.update(
            files=manifest(out), meta=info, notes=notes, comparison=bool(original), waist_cut=cut, frame_review=warnings
        )
        version = signature(state)
        target = base / version
        if target.exists():
            if manifest(target / "package") != state["files"] or json.loads(
                (target / "state.json").read_text()
            ) != json.loads(json.dumps(state)):
                raise ValueError(
                    "同版本缓存发生变化，请移动该目录再重试 " + str(target)
                )
        else:
            (Path(tmp) / "state.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2)
            )
            Path(tmp).rename(target)
        current.write_text(version)
        print(
            "\n".join(report),
            "\n版本",
            version,
            "\n预览",
            target / "package" / "02-效果预览",
        )
        return version


def deliver(config, version, dest, reviewed=None):
    base = config.parent / ".wechat-redpacket"
    if (
        not version.isalnum()
        or len(version) != 20
        or version != (base / (config.name + ".current")).read_text()
    ):
        raise ValueError("仅允许确认当前预览版本")
    check_assets()
    folder = base / version
    data = json.loads((folder / "state.json").read_text())
    out = folder / "package"
    if (
        set(data["meta"]) != set(SIZES)
        or signature(data) != version
        or any(data[k] != v for k, v in source(config)[1].items())
        or manifest(out) != data["files"]
    ):
        raise ValueError("设计、原图或候选文件已变更，请重新预览确认")
    # Legacy comparisons do not record which automatic adaptation was applied.
    if data.get("waist_cut", data.get("comparison", True)):
        raise ValueError("腰封硬裁或旧版适配记录未核实，请保留自然内弧并重新预览确认")
    for key in SIZES:
        check(key, (out / "01-上传素材" / data["meta"][key]["file"]).read_bytes())
    # Older cached previews may predate the corner and edge requirements.
    issues = []
    for key in EDGE_REGIONS:
        with Image.open(out / "01-上传素材" / data["meta"][key]["file"]) as overlay:
            rgba = overlay.convert("RGBA")
            issues.extend(ornament_issues(key, rgba))
            if key == "封面挂件":
                cover = rgba
    if issues:
        raise ValueError("，".join(issues) + "，请补齐后重新预览确认")
    _, warnings = frame_review(cover)
    if warnings != data.get("frame_review", []):
        raise ValueError("边框复核项已变化或旧版缺少记录，请重新预览确认")
    if reviewed is not None and reviewed != version:
        raise ValueError("复核版本与当前预览版本不一致")
    if warnings and not reviewed:
        raise ValueError("待复核：" + "，".join(warnings) +
                         "。请对照母稿、孔隙检查和边缘检查，确认无异常后另加 --reviewed " + version)
    if dest.suffix.lower() != ".zip":
        raise ValueError("请指定新的 ZIP 文件名")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent) as f:
        with zipfile.ZipFile(f.name, "w", zipfile.ZIP_DEFLATED) as z:
            for name in data["files"]:
                z.write(out / name, name)
        with zipfile.ZipFile(f.name) as z:
            for name, sha in data["files"].items():
                if hashlib.sha256(z.read(name)).hexdigest() != sha:
                    raise ValueError("打包时文件已变化")
        os.link(f.name, dest)
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("guide", help="生成封面挂件定位参考图").add_argument("out", type=Path)
    sub.add_parser("preview").add_argument("config", type=Path)
    p = sub.add_parser("export")
    p.add_argument("config", type=Path)
    p.add_argument("--confirmed", required=True)
    p.add_argument("--reviewed", metavar="VERSION",
                   help="已逐项复核疑似孔隙和腰封内缘，填写当前预览版本号")
    p.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.action == "guide":
            check_assets()
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("xb") as stream:
                frame_guide().save(stream, "PNG")
            print(args.out, "粉色留空，蓝色贯通，绿色完全覆盖。仅供定位，禁止叠入素材。")
        elif args.action == "preview":
            prepare(args.config.resolve())
        else:
            deliver(args.config.resolve(), args.confirmed, args.out.resolve(), args.reviewed)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
