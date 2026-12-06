# 项目记录

## 文件归属

项目初始化只创建：

```text
00_制作控制/
├── 项目配置.json
└── 制作记录.json
```

后续目录和文件仅在实际产物出现时建立。项目内正式地址使用相对路径；真实远端结果可登记其实际资源引用，不为留档重复创建媒体。

## 配置中的分段字段

规划完成后，将 `项目配置.json` 的 `video.segments` 写为：

```json
[
  {
    "segment_id": "SEG01",
    "duration_seconds": 6,
    "batch": 1,
    "transition": "montage",
    "depends_on": null,
    "start_frame": null,
    "prompt_file": "videos/video_1/05_视频片段/提示词_SEG01_v01_video_1.md"
  },
  {
    "segment_id": "SEG02",
    "duration_seconds": 6,
    "batch": 1,
    "transition": "physical",
    "depends_on": "SEG01",
    "start_frame": null,
    "prompt_file": "videos/video_1/05_视频片段/提示词_SEG02_v01_video_1.md"
  }
]
```

`start_frame` 在规划阶段可为空；物理续接段实际执行前必须绑定计划内取得的真实输入。提示词文件可以提前是完整模板，但事件、拍法和台词不得留空。

## 制作记录职责

`制作记录.json` 保存当前阶段、片段真实状态、交付状态、最终结果和事件历史。不得用单个“完成”同时代表生成、后期和交付。

片段状态只按真实事件推进：

```text
planned → generated → delivered
```

失败、阻塞、取消或结果未知保留在事件历史中，不伪装为成功。另有后期状态时，单独记录最终结果和最终交付。

## 事件类型

脚本 `record-event` 支持：

- `plan_ready`：规划、分段和提示词已就绪。
- `batch_confirmed`：当前批次已获得真实确认，需传 `--batch`。
- `segment_generated`：片段取得真实结果，需传 `--segment` 和 `--result`。
- `segment_delivered`：该片段已真实展示成功，需传 `--segment`。
- `post_completed`：已定后期取得真实最终入口，需传 `--result`。
- `final_delivered`：最终成片已真实展示成功。
- `cover_completed`：封面已完成，传 `--result` 或 `--path`。
- `publish_copy_completed`：发布文案已保存，传 `--path`。
- `blocked`：记录真实阻塞，可附 `--note`；不得用它覆盖已成功结果。

只有实际发生的事件才能登记。卡片已输出但没有展示成功反馈时，不登记为已交付。

## 恢复原则

`status` 只提供恢复建议，不自动执行媒体生成：

1. 没有分段：回到规划。
2. 有未生成片段：确定下一批及其授权状态。
3. 已生成未交付：先恢复真实交付，不重新生成。
4. 片段齐全但没有最终结果：完成已定后期或采用原始结果。
5. 最终成片已交付：补齐本 Skill 默认封面和发布文案。

已确认文件不原地覆盖；修改时另建版本并保留历史。
