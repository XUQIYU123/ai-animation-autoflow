#!/usr/bin/env python3
"""Manage AI animation project configuration, preflight checks, and recovery records.

This script deliberately does not generate, edit, inspect, or publish media.
It uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any

SCHEMA_VERSION = "1.0"
CONTROL_DIR = "00_制作控制"
CONFIG_FILE = "项目配置.json"
RECORD_FILE = "制作记录.json"
ALLOWED_RATIOS = {"21:9", "16:9", "4:3", "1:1", "3:4", "9:16"}
MODEL_LIMITS = {
    "seedance 2.0 fast": (4, 15),
    "seedance 2.0 mini": (4, 15),
    "seedance 2.0": (4, 15),
    "seedance 2.5": (5, 30),
}
MODEL_ALIASES = {
    "seedance_2.0_fast": "seedance 2.0 fast",
    "seedance_2.0_mini": "seedance 2.0 mini",
    "seedance_2.0": "seedance 2.0",
    "seedance_2.5": "seedance 2.5",
}
EVENTS = {
    "plan_ready",
    "batch_confirmed",
    "segment_generated",
    "segment_delivered",
    "post_completed",
    "final_delivered",
    "cover_completed",
    "publish_copy_completed",
    "blocked",
}


class PipelineError(Exception):
    """An expected, user-correctable pipeline error."""


def timestamp() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def read_json(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except FileNotFoundError as exc:
        raise PipelineError(f"文件不存在：{path}") from exc
    except json.JSONDecodeError as exc:
        raise PipelineError(f"JSON 格式错误：{path}（第 {exc.lineno} 行）") from exc
    if not isinstance(value, dict):
        raise PipelineError(f"JSON 顶层必须是对象：{path}")
    return value


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def normalize_model(value: str) -> str:
    compact = re.sub(r"\s+", " ", value.strip().lower())
    compact = MODEL_ALIASES.get(compact, compact)
    if compact not in MODEL_LIMITS:
        supported = "、".join(MODEL_LIMITS)
        raise PipelineError(f"未识别的模型“{value}”；当前预检支持：{supported}")
    return compact


def project_paths(project: Path) -> tuple[Path, Path]:
    control = project / CONTROL_DIR
    return control / CONFIG_FILE, control / RECORD_FILE


def load_project(project_value: str) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    project = Path(project_value).expanduser().resolve()
    if not project.is_dir():
        raise PipelineError(f"项目目录不存在：{project}")
    config_path, record_path = project_paths(project)
    return project, read_json(config_path), read_json(record_path)


def safe_local_file(project: Path, value: Any, label: str) -> tuple[Path | None, str | None]:
    if value is None:
        return None, f"{label} 不能为空"
    if not isinstance(value, str) or not value.strip():
        return None, f"{label} 必须是非空的项目相对路径"
    candidate = Path(value)
    if candidate.is_absolute() or PureWindowsPath(value).is_absolute() or ".." in candidate.parts:
        return None, f"{label} 必须是项目内相对路径，且不能包含 ..：{value}"
    resolved = (project / candidate).resolve()
    if project != resolved and project not in resolved.parents:
        return None, f"{label} 指向项目目录之外：{value}"
    if not resolved.is_file():
        return None, f"{label} 对应的文件不存在：{value}"
    return resolved, None


def make_slug(topic: str) -> str:
    normalized = unicodedata.normalize("NFKC", topic)
    pieces: list[str] = []
    pending_dash = False
    for char in normalized:
        if char.isalnum():
            if pending_dash and pieces:
                pieces.append("-")
            pieces.append(char.lower())
            pending_dash = False
        else:
            pending_dash = True
    slug = "".join(pieces).strip("-")[:36].rstrip("-")
    return slug or "未命名主题"


def command_init(args: argparse.Namespace) -> dict[str, Any]:
    topic = args.topic.strip()
    if not topic:
        raise PipelineError("主题不能为空")

    root = Path(args.root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    if not root.is_dir():
        raise PipelineError(f"输出位置不是目录：{root}")

    default_path = Path(__file__).resolve().parents[1] / "assets" / "default_config.json"
    config = read_json(default_path)
    if args.config:
        config = deep_merge(config, read_json(Path(args.config).expanduser().resolve()))

    model = normalize_model(args.model or config["video"]["model"])
    ratio = args.ratio or config["video"]["aspect_ratio"]
    if ratio not in ALLOWED_RATIOS:
        raise PipelineError(f"不支持的比例：{ratio}")

    duration: float | int | None = args.duration
    if duration is None:
        duration = config["video"].get("total_duration_seconds")
    if duration is not None and (isinstance(duration, bool) or not isinstance(duration, (int, float)) or duration <= 0):
        raise PipelineError("总时长必须是正数")

    base = f"{make_slug(topic)}-AI动画"
    for version in range(1, 1000):
        project = root / f"{base}-v{version:02d}"
        if not project.exists():
            break
    else:
        raise PipelineError("无法分配新项目版本号")

    control = project / CONTROL_DIR
    control.mkdir(parents=True, exist_ok=False)

    config["project"].update(
        {
            "name": base,
            "topic": topic,
            "platform": args.platform or config["project"].get("platform", "douyin"),
            "created_at": timestamp(),
        }
    )
    config["creative"]["mode"] = args.mode
    config["video"]["model"] = model
    config["video"]["aspect_ratio"] = ratio
    config["video"]["total_duration_seconds"] = duration
    config["publishing"]["auto_publish"] = False

    now = timestamp()
    record: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "project": {"name": base, "video_id": "video_1"},
        "current_stage": "initialized",
        "created_at": now,
        "updated_at": now,
        "segments": {},
        "batches": {},
        "deliverables": {
            "final_video": None,
            "final_delivery_status": "pending",
            "cover": None,
            "publish_copy": None,
        },
        "history": [
            {
                "time": now,
                "event": "project_initialized",
                "detail": {"topic": topic, "mode": args.mode},
            }
        ],
    }

    config_path, record_path = project_paths(project)
    write_json(config_path, config)
    write_json(record_path, record)
    return {
        "ok": True,
        "project_dir": str(project),
        "config": str(config_path.relative_to(project)),
        "record": str(record_path.relative_to(project)),
    }


def configured_segments(config: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    video = config.get("video")
    if not isinstance(video, dict):
        return [], "缺少 video 配置对象"
    segments = video.get("segments")
    if not isinstance(segments, list):
        return [], "video.segments 必须是数组"
    if not all(isinstance(item, dict) for item in segments):
        return [], "video.segments 的每一项都必须是对象"
    return segments, None


def validate_project(
    project: Path,
    config: dict[str, Any],
    record: dict[str, Any],
    phase: str,
    batch: int | None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    segments, segment_error = configured_segments(config)
    if segment_error:
        errors.append(segment_error)
        segments = []

    video = config.get("video", {})
    project_config = config.get("project", {})
    publishing = config.get("publishing", {})

    if not str(project_config.get("topic", "")).strip():
        errors.append("project.topic 不能为空")
    if video.get("aspect_ratio") not in ALLOWED_RATIOS:
        errors.append("video.aspect_ratio 不是支持的比例")
    if video.get("count") != 1:
        errors.append("每个项目只组织一条完整视频，video.count 必须为 1")
    batch_size = video.get("batch_size")
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 2:
        errors.append("video.batch_size 必须为 1 或 2")
    if publishing.get("auto_publish") is not False:
        errors.append("publishing.auto_publish 必须保持 false；发布需要单独授权")

    try:
        model = normalize_model(str(video.get("model", "")))
        minimum, maximum = MODEL_LIMITS[model]
    except PipelineError as exc:
        errors.append(str(exc))
        minimum, maximum = 0, float("inf")

    total_duration = video.get("total_duration_seconds")
    if phase in {"plan", "batch", "final"} and total_duration is None:
        errors.append("生成确认前必须确定 video.total_duration_seconds")
    elif total_duration is not None and (
        isinstance(total_duration, bool)
        or not isinstance(total_duration, (int, float))
        or total_duration <= 0
    ):
        errors.append("video.total_duration_seconds 必须是正数")

    if phase in {"plan", "batch", "final"} and not segments:
        errors.append("生成确认前必须至少规划一个生成段")

    batches: dict[int, int] = {}
    duration_sum = 0.0
    previous_id: str | None = None
    segment_by_id: dict[str, dict[str, Any]] = {}

    for index, segment in enumerate(segments, start=1):
        expected_id = f"SEG{index:02d}"
        segment_id = segment.get("segment_id")
        if segment_id != expected_id:
            errors.append(f"第 {index} 段 ID 应为 {expected_id}，实际为 {segment_id!r}")
            continue
        if segment_id in segment_by_id:
            errors.append(f"生成段 ID 重复：{segment_id}")
        segment_by_id[segment_id] = segment

        duration = segment.get("duration_seconds")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)):
            errors.append(f"{segment_id} 的 duration_seconds 必须是数字")
        else:
            duration_sum += float(duration)
            if not minimum <= duration <= maximum:
                errors.append(f"{segment_id} 时长 {duration} 秒超出 {model} 的 {minimum}–{maximum} 秒范围")

        batch_id = segment.get("batch")
        if isinstance(batch_id, bool) or not isinstance(batch_id, int) or batch_id < 1:
            errors.append(f"{segment_id} 的 batch 必须是正整数")
        else:
            batches[batch_id] = batches.get(batch_id, 0) + 1

        transition = segment.get("transition")
        if transition not in {"physical", "montage"}:
            errors.append(f"{segment_id} 的 transition 必须为 physical 或 montage")
        if transition == "physical":
            if previous_id is None:
                errors.append("第一段不能使用 physical 接续")
            elif segment.get("depends_on") != previous_id:
                errors.append(f"{segment_id} 物理续接的 depends_on 必须为 {previous_id}")

        prompt_value = segment.get("prompt_file")
        prompt_path, prompt_error = safe_local_file(project, prompt_value, f"{segment_id}.prompt_file")
        if prompt_error:
            errors.append(prompt_error)
        elif prompt_path is not None:
            text = prompt_path.read_text(encoding="utf-8").strip()
            if not text:
                errors.append(f"{segment_id} 的提示词文件为空")
            if "TODO" in text or "[待补]" in text:
                errors.append(f"{segment_id} 的提示词仍含占位标记")

        if phase == "batch" and batch_id == batch and transition == "physical" and previous_id:
            dependency_record = record.get("segments", {}).get(previous_id, {})
            dependency_status = dependency_record.get("status", "planned")
            dependency_batch = segments[index - 2].get("batch") if index >= 2 else None
            start_frame = segment.get("start_frame")
            if dependency_status in {"generated", "delivered"} and not start_frame:
                errors.append(f"{segment_id} 执行前必须绑定来自 {previous_id} 的真实 start_frame")
            elif dependency_status not in {"generated", "delivered"}:
                if dependency_batch != batch_id:
                    errors.append(f"{segment_id} 的依赖 {previous_id} 尚未生成，且不在当前批次")
                else:
                    warnings.append(f"{segment_id} 必须等待同批 {previous_id} 的真实状态帧后串行执行")
        previous_id = segment_id

    effective_batch_size = batch_size if isinstance(batch_size, int) and not isinstance(batch_size, bool) else 2
    for batch_id, count in sorted(batches.items()):
        if count > effective_batch_size or count > 2:
            errors.append(f"批次 {batch_id} 含 {count} 项任务，超过每批两项上限")

    if isinstance(total_duration, (int, float)) and not isinstance(total_duration, bool) and segments:
        if abs(duration_sum - float(total_duration)) > 0.001:
            errors.append(f"分段时长之和 {duration_sum:g} 秒与总时长 {total_duration:g} 秒不一致")

    if phase == "batch":
        if batch is None:
            errors.append("--phase batch 必须同时提供 --batch")
        elif batch not in batches:
            errors.append(f"批次 {batch} 不存在")

    if phase == "final":
        deliverables = record.get("deliverables", {})
        if not deliverables.get("final_video"):
            errors.append("缺少最终成片真实入口")
        if deliverables.get("final_delivery_status") != "delivered":
            errors.append("最终成片尚未登记为真实交付")
        post = config.get("post", {})
        if post.get("cover") and not deliverables.get("cover"):
            errors.append("缺少默认封面产物")
        if post.get("publish_copy"):
            publish_copy = deliverables.get("publish_copy")
            _, publish_error = safe_local_file(project, publish_copy, "发布文案")
            if publish_error:
                errors.append(publish_error)

    return {
        "ok": not errors,
        "phase": phase,
        "batch": batch,
        "checked_segments": len(segments),
        "errors": errors,
        "warnings": warnings,
    }


def command_validate(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    project, config, record = load_project(args.project)
    result = validate_project(project, config, record, args.phase, args.batch)
    return result, 0 if result["ok"] else 2


def require_segment(config: dict[str, Any], segment_id: str) -> dict[str, Any]:
    segments, error = configured_segments(config)
    if error:
        raise PipelineError(error)
    for segment in segments:
        if segment.get("segment_id") == segment_id:
            return segment
    raise PipelineError(f"配置中不存在生成段：{segment_id}")


def command_record_event(args: argparse.Namespace) -> dict[str, Any]:
    project, config, record = load_project(args.project)
    event = args.event
    now = timestamp()
    detail: dict[str, Any] = {}

    if event == "plan_ready":
        validation = validate_project(project, config, record, "plan", None)
        if not validation["ok"]:
            raise PipelineError("plan 预检未通过：" + "；".join(validation["errors"]))
        record["current_stage"] = "plan_ready"

    elif event == "batch_confirmed":
        if args.batch is None:
            raise PipelineError("batch_confirmed 需要 --batch")
        segments, _ = configured_segments(config)
        if not any(item.get("batch") == args.batch for item in segments):
            raise PipelineError(f"批次 {args.batch} 不存在")
        validation = validate_project(project, config, record, "batch", args.batch)
        if not validation["ok"]:
            raise PipelineError("batch 预检未通过：" + "；".join(validation["errors"]))
        record.setdefault("batches", {})[str(args.batch)] = {
            "confirmed": True,
            "confirmed_at": now,
            "note": args.note or "",
        }
        record["current_stage"] = "batch_confirmed"
        detail["batch"] = args.batch

    elif event == "segment_generated":
        if not args.segment or not args.result:
            raise PipelineError("segment_generated 需要 --segment 和 --result")
        segment = require_segment(config, args.segment)
        batch_id = segment.get("batch")
        if not record.get("batches", {}).get(str(batch_id), {}).get("confirmed"):
            raise PipelineError(f"{args.segment} 所属批次 {batch_id} 尚未登记真实确认")
        segment_record = record.setdefault("segments", {}).setdefault(args.segment, {"status": "planned"})
        if segment_record.get("status") in {"generated", "delivered"}:
            raise PipelineError(f"{args.segment} 已有成功生成记录，不覆盖或重复登记")
        segment_record.update({"status": "generated", "result": args.result, "generated_at": now})
        record["current_stage"] = "generation_in_progress"
        detail.update({"segment": args.segment, "result": args.result})

    elif event == "segment_delivered":
        if not args.segment:
            raise PipelineError("segment_delivered 需要 --segment")
        require_segment(config, args.segment)
        segment_record = record.setdefault("segments", {}).get(args.segment)
        if not segment_record or segment_record.get("status") != "generated":
            raise PipelineError(f"{args.segment} 只有在取得真实生成结果后才能登记交付")
        segment_record.update({"status": "delivered", "delivered_at": now})
        record["current_stage"] = "segment_delivered"
        detail["segment"] = args.segment

    elif event == "post_completed":
        if not args.result:
            raise PipelineError("post_completed 需要 --result")
        segments, _ = configured_segments(config)
        undelivered = [
            item.get("segment_id")
            for item in segments
            if record.get("segments", {}).get(item.get("segment_id"), {}).get("status") != "delivered"
        ]
        if undelivered:
            raise PipelineError("以下片段尚未真实交付，不能登记后期完成：" + "、".join(undelivered))
        deliverables = record.setdefault("deliverables", {})
        if deliverables.get("final_video") and deliverables.get("final_video") != args.result:
            raise PipelineError("最终成片已有记录，不原地覆盖；修改请新建版本")
        deliverables["final_video"] = args.result
        deliverables["final_delivery_status"] = "pending"
        record["current_stage"] = "post_completed"
        detail["result"] = args.result

    elif event == "final_delivered":
        deliverables = record.setdefault("deliverables", {})
        if not deliverables.get("final_video"):
            segments, _ = configured_segments(config)
            if len(segments) == 1:
                only_id = segments[0].get("segment_id")
                segment_record = record.get("segments", {}).get(only_id, {})
                if segment_record.get("status") == "delivered":
                    deliverables["final_video"] = segment_record.get("result")
                    deliverables["final_source"] = only_id
            if not deliverables.get("final_video"):
                raise PipelineError("缺少可登记为最终成片的真实入口")
        if deliverables.get("final_delivery_status") == "delivered":
            raise PipelineError("最终成片已登记交付，不重复登记")
        deliverables["final_delivery_status"] = "delivered"
        deliverables["final_delivered_at"] = now
        record["current_stage"] = "final_delivered"

    elif event == "cover_completed":
        if not args.result and not args.path:
            raise PipelineError("cover_completed 需要 --result 或 --path")
        cover = args.result
        if args.path:
            _, path_error = safe_local_file(project, args.path, "封面")
            if path_error:
                raise PipelineError(path_error)
            cover = args.path
        record.setdefault("deliverables", {})["cover"] = cover
        detail["cover"] = cover

    elif event == "publish_copy_completed":
        if not args.path:
            raise PipelineError("publish_copy_completed 需要 --path")
        _, path_error = safe_local_file(project, args.path, "发布文案")
        if path_error:
            raise PipelineError(path_error)
        record.setdefault("deliverables", {})["publish_copy"] = args.path
        detail["path"] = args.path

    elif event == "blocked":
        if not args.note:
            raise PipelineError("blocked 需要 --note 说明真实阻塞")
        detail["note"] = args.note

    else:
        raise PipelineError(f"不支持的事件：{event}")

    if args.note and "note" not in detail:
        detail["note"] = args.note
    record["updated_at"] = now
    record.setdefault("history", []).append({"time": now, "event": event, "detail": detail})
    _, record_path = project_paths(project)
    write_json(record_path, record)
    return {"ok": True, "event": event, "project_dir": str(project), "current_stage": record["current_stage"]}


def command_status(args: argparse.Namespace) -> dict[str, Any]:
    project, config, record = load_project(args.project)
    segments, _ = configured_segments(config)
    segment_records = record.get("segments", {})
    counts = {"planned": 0, "generated": 0, "delivered": 0}
    for segment in segments:
        segment_id = segment.get("segment_id")
        status = segment_records.get(segment_id, {}).get("status", "planned")
        counts[status if status in counts else "planned"] += 1

    deliverables = record.get("deliverables", {})
    generated_not_delivered = [
        item.get("segment_id")
        for item in segments
        if segment_records.get(item.get("segment_id"), {}).get("status") == "generated"
    ]
    missing = [
        item
        for item in segments
        if segment_records.get(item.get("segment_id"), {}).get("status", "planned") == "planned"
    ]

    if not segments:
        next_action = "完成文字分镜、分段、批次和提示词，然后运行 plan 预检"
    elif generated_not_delivered:
        next_action = "先恢复已生成片段的真实交付，不重新生成：" + "、".join(generated_not_delivered)
    elif missing:
        next_batch = min(item.get("batch", 1) for item in missing)
        if record.get("batches", {}).get(str(next_batch), {}).get("confirmed"):
            next_action = f"继续已确认批次 {next_batch}，遵守真实依赖顺序"
        else:
            next_action = f"准备并确认批次 {next_batch}"
    elif config.get("post", {}).get("concat") and len(segments) > 1 and not deliverables.get("final_video"):
        next_action = "按授权完成已定拼接，并登记真实最终入口"
    elif len(segments) == 1 and not deliverables.get("final_video"):
        next_action = "将已交付的单段原始结果登记为最终成片采用关系"
    elif deliverables.get("final_video") and deliverables.get("final_delivery_status") != "delivered":
        next_action = "交付最终成片"
    elif config.get("post", {}).get("cover") and not deliverables.get("cover"):
        next_action = "准备默认封面"
    elif config.get("post", {}).get("publish_copy") and not deliverables.get("publish_copy"):
        next_action = "准备发布文案"
    else:
        next_action = "项目已完成；无后期单段项目需确认最终成片采用关系已登记"

    return {
        "ok": True,
        "project_dir": str(project),
        "current_stage": record.get("current_stage"),
        "segment_counts": counts,
        "deliverables": deliverables,
        "next_action": next_action,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="创建不覆盖已有文件的新项目")
    init_parser.add_argument("--root", required=True, help="输出根目录")
    init_parser.add_argument("--topic", required=True, help="动画主题")
    init_parser.add_argument("--platform", help="发布平台，默认读取配置")
    init_parser.add_argument("--ratio", help="画幅比例")
    init_parser.add_argument("--duration", type=float, help="目标成片总时长（秒）")
    init_parser.add_argument("--model", help="视频模型的用户可见名称")
    init_parser.add_argument("--mode", choices=["auto", "text", "image", "mixed"], default="auto")
    init_parser.add_argument("--config", help="可选配置覆盖 JSON")

    validate_parser = subparsers.add_parser("validate", help="验证配置、分段、批次和提示词")
    validate_parser.add_argument("--project", required=True)
    validate_parser.add_argument("--phase", choices=["plan", "batch", "final"], required=True)
    validate_parser.add_argument("--batch", type=int)

    event_parser = subparsers.add_parser("record-event", help="登记真实发生的制作或交付事件")
    event_parser.add_argument("--project", required=True)
    event_parser.add_argument("--event", choices=sorted(EVENTS), required=True)
    event_parser.add_argument("--segment")
    event_parser.add_argument("--batch", type=int)
    event_parser.add_argument("--result")
    event_parser.add_argument("--path")
    event_parser.add_argument("--note")

    status_parser = subparsers.add_parser("status", help="输出当前恢复点建议")
    status_parser.add_argument("--project", required=True)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "init":
            result = command_init(args)
            exit_code = 0
        elif args.command == "validate":
            result, exit_code = command_validate(args)
        elif args.command == "record-event":
            result = command_record_event(args)
            exit_code = 0
        elif args.command == "status":
            result = command_status(args)
            exit_code = 0
        else:
            raise PipelineError(f"未知命令：{args.command}")
    except (PipelineError, OSError, KeyError, TypeError) as exc:
        result = {"ok": False, "error": str(exc)}
        exit_code = 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
