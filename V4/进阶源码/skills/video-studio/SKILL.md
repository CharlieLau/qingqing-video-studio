---
name: video-studio
description: 协助制作可直接发布的技术分享与产品演示短视频。负责生成数字人口播、套用统一版式模板、直接给刚渲染的成片插入 B-roll 混剪，并输出可发布成片。
---

# 视频工作室 Skill（MVP）

在项目根目录执行以下命令。不要跳过任何校验步骤，不要替用户擅自决定拍哪条题。

## 1. 核对选题与台词
1. 如需从资料库挑选题，先读取 `sources.json`，只从 `origin=true` 的原文挑选 1～3 个不同 `event` 的候选，按 `sample.json` 的数组格式（每项含 `id/title/quote/reason`）写入 `out/candidates.json` 并运行校验：
   ```bash
   python topics.py --verify out/candidates.json
   ```
2. 把候选与原文摘录展示给用户，**等用户确认台词与模板**后再建节目。新题用未占用的小写英文名，如 `daily01`，避开 `window` 和 `discount` 两个专用场景。第 04 课复制 `episodes/harness.json` 为 `episodes/daily01.json`，保留 `tech` 模板，更新 `topic/title/line/code/caption`，把 `speaker` 改成 `daily01.mp4`。保留原有节目和回执供后续课程复用。

## 2. 生成数字人口播与版式成片
1. 校验节目配置：
   ```bash
   python studio.py check <name>
   ```
2. 如缺少 `private/<name>.mp4`，经用户确认后执行（默认 `--provider mock`，可按环境切换 `dashscope` 或 `h3`）：
   ```bash
   python studio.py speak <name> --provider mock --submit
   ```
3. 渲染带标题、字幕与画面区的竖屏底片到 `out/<name>.mp4`：
   ```bash
   python studio.py render <name>
   ```

## 3. 直接给刚渲染的成片插入 B-roll 混剪
1. 把无字幕技术 B-roll（默认自动生成 `private/fixtures/tech-broll.mp4`，也可用 `--insert window.mp4` 指定素材）直接切入第 2 步产出的 `out/<name>.mp4`：
   ```bash
   python edit.py preview <name>
   ```
2. 向用户汇报最终成片路径（`out/<name>-cut.mp4`）与声明式清单文件（`out/<name>.json`），等待确认后再决定是否发布或继续调整。
