# AI Animation Autoflow

把一句话主题、脚本或已有参考图，自动制作成可恢复的进阶 AI 动画短视频项目：创意补全、文字分镜、提示词留档、Seedance 文生 / 图生视频分段生成、物理或蒙太奇接续、正式拼接与字幕、封面和抖音发布文案，一条链路走完。

## 什么时候用

- 说"全自动做 AI 动画""从主题或参考图出成片并准备发布物料""分段生成后自动合成""继续上次动画项目"，或显式调用本 Skill 时
- 不用于：只讨论工作流、只要单条提示词、短剧或剧情影视、纯剪辑、单次普通视频生成

## 能做什么

- **创意补全**：一个主题、一句话想法，补全成完整内容、视觉风格、声音策略与结尾状态。
- **文字分镜**：全片分镜、生成段、批次和物理 / 蒙太奇接缝一次规划好，每段提示词完整写出。
- **分段生成**：按 Seedance 文生 / 图生视频分段生成；物理续接等前段真实尾帧，不拿概念图冒充。
- **逐段交付**：成功一段交付一段、登记一段，不等全片做完，不扣留结果。
- **正式后期**：全部片段就绪后，按已定方案拼接、加字幕、加水印、封装，不擅自改画面和声音。
- **发布物料**：封面和抖音发布文案默认交付，不直接登录、上传或发布到平台。
- **断点恢复**：项目配置和制作记录全程留档，中断后 `status` 看一眼就知道做到哪了，只续做没完成的部分，不重复生成。

## 工作流程

1. **建立项目**：`pipeline.py init`，定主题、平台、比例、时长、模型。
2. **生成前母版**：内容、风格、声音、分镜、批次、接缝、每段提示词、素材用途、封面和文案方向一次定好。
3. **预检**：`pipeline.py validate --phase plan`，只验可执行性，不评价创意。
4. **分批生成**：每批最多两项，确认后再执行；结果逐项交付登记。
5. **完成已定后期**：确认后拼接、字幕、封装。
6. **准备发布物料**：封面与发布文案。
7. **恢复与修改**：`pipeline.py status` 查恢复点；改动只让受影响的下游失效，不重做全片。

## 包里有什么

| 文件 | 内容 |
|---|---|
| `source/SKILL.md` | 工作流总纲：目标、路由、默认值、七步闭环、完成判据 |
| `source/references/workflow.md` | 执行工作流细则 |
| `source/references/prompt-and-continuity.md` | 提示词写法与段间连续性 |
| `source/references/publishing.md` | 发布物料规范（封面、文案） |
| `source/references/project-record.md` | 项目记录字段与事件 |
| `source/scripts/pipeline.py` | 项目管理脚本：建项目、预检、记事件、查状态（只用 Python 标准库，不生成媒体、不联网） |
| `source/assets/default_config.json` | 默认配置：抖音、9:16、Seedance 2.0 fast、每批 2 项、不自动发布 |

## 怎么用

```bash
# 新建项目
python3 scripts/pipeline.py init --root "<输出目录>" --topic "<主题>"

# 生成前预检
python3 scripts/pipeline.py validate --project "<项目目录>" --phase plan

# 当前批次执行前检查
python3 scripts/pipeline.py validate --project "<项目目录>" --phase batch --batch 1

# 记录真实发生的阶段事件
python3 scripts/pipeline.py record-event --project "<项目目录>" --event plan_ready
python3 scripts/pipeline.py record-event --project "<项目目录>" --event segment_generated --segment SEG01 --result "<真实结果引用>"
python3 scripts/pipeline.py record-event --project "<项目目录>" --event segment_delivered --segment SEG01

# 查看恢复点
python3 scripts/pipeline.py status --project "<项目目录>"
```

## 默认配置

- 平台：抖音竖屏；比例：`9:16`；模型：Seedance 2.0 fast（Seedance 2.5 为会员模型，生成前会明确说明）。
- 每批最多两项视频生成；物理续接串行，独立蒙太奇段可并行。
- 默认不自动发布，`auto_publish` 仅作为显式关闭的保护字段。

## 守则

- "全自动"指自动补全创意、规划、校验、记录、断点恢复和已定后期，不重复问审美偏好。
- 不越过宿主要求的生成或拼接确认，不自动发布，不自动审片、评分、返修或重新生成。
- 不把技术成功写成"内容全部达标"，不声称已自动发布或完成未执行的检查。

## 要求

- 需要一个带 Seedance（或同等）文生 / 图生视频能力的宿主来执行媒体生成；本仓库的脚本只做项目管理，不代替生成、后期、确认或交付。
- `pipeline.py` 只依赖 Python 3 标准库。

## 作为 Muse skill 安装

`source/` 就是 skill 本体（SKILL.md 头部的 frontmatter 里写了名字和触发说明）。在 Muse 里使用时，把 `source/` 整个目录复制到 `~/workspace/custom-skills/ai_animation_autoflow/` 即可调用。

注意：Muse 自带视频生成，没有 Seedance，生成步骤需按 Muse 的视频工具适配。

## 版本

- v1.0（2026-12-06）：首版。Seedance / 抖音取向的进阶 AI 动画工作流。

开源协议：MIT。
