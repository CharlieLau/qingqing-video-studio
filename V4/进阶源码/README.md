# 用 AI 搭建视频工作室（V3 配套工程）

本仓库是稀土掘金付费小册《用 AI 搭建视频工作室》（V3｜6 篇 22 课 MVP 渐进版）的配套本地全栈工程。

## 运行环境（已实测）

- **Python 3.12**（工作台服务与跨进程回归使用了 Python 3.11+ 的 `asyncio.Runner`）
- **Node.js 20+**（Remotion 渲染与 Playwright 回归）
- **FFmpeg / FFprobe**（音视频混剪、抽帧与局部返工）
- **Chrome / Edge**（可通过 `CHROME_BIN` 环境变量复用本机浏览器）

## 快速启动

```powershell
python -m venv .venv
. ./.venv/Scripts/Activate.ps1
python -m pip install -r requirements.txt -r requirements-desk.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
npm install --registry=https://registry.npmmirror.com
npm install --prefix web --registry=https://registry.npmmirror.com

# 运行全量单元测试（零费用、不依赖私有服务）
python -m unittest discover -p "test_*.py" -v

# 启动本地 6 区块工作台（http://127.0.0.1:8740/）
python desk.py examples
python desk.py serve --port 8740
```

## 核心模块一览

| 模块 | 职责 | 对应篇章 |
| :--- | :--- | :--- |
| `studio.py` / `providers.py` / `index.jsx` | 数字人异步生成（含 `.pending` 并发防重）、Remotion 多模板与通用卡片渲染 | 第一、二篇 |
| `edit.py` / `topics.py` / `skills/video-studio/SKILL.md` | 字幕驱动 B-roll 混剪（支持直连 `out/harness.mp4`）、VLM 打标、Tool Calling 找镜头、剪映双轨导出、MVP Skill | 第一、二、六篇 |
| `llm.py` / `produce.py` / `cover.jsx` | 145 行无框架 OpenAI 兼容 HTTP 层（Repair Loop + Tool Calling）、编导拆多镜、独立封面与两层缓存 | 第二篇 |
| `library.py` / `templates/` | 可插拔模板库（`template.json` Schema 注册）与统一资料库（SQLite `assets` 幂等与指纹新鲜度校验） | 第二、三篇 |
| `desk.py` / `desk.html` / `agent_cli.py` | FastAPI + 零构建 Vue 3 响应式 6 区块工作台、`cron` 补采、异步幂等队列、`claude` CLI + 智谱 GLM 多 Agent 隔离基座 | 第三篇 |
| `review.py` / `versions.py` / `change.py` / `memory.py` | 抽帧冻结隔离 VLM 审片、不可变批次与并发版本锁、局部返工、退回/返工自动复盘提炼与反例审批闭环 | 第四、五篇 |
| `final.py` / `e2e.py` / `practice.py` | 隔离临时库全流程回归、Playwright 并发/重启回归、读者分步练习包构建（`python practice.py build`） | 第六篇 |

## AI 时代跟练方式

- **路径 A（规格驱动实战）**：运行 `python practice.py build` 生成 `out/exercises.zip` 解压到独立目录，按每课的「任务规格（Spec）」交给 AI IDE 实现（禁止修改 `test_*.py`），再跑本课 `unittest` 验收；
- **路径 B（参考仓库实跑）**：直接在当前目录精读完整参考实现并运行单测与工作台。

在解压后的练习目录执行 `python practice.py list` 查看 22 课与练习片段的对应关系。需要对照答案时，执行 `python practice.py lesson 05` 恢复第 05 课仍保留独立占位标记的片段。自己写代码时请替换掉整行标记。单片段命令（如 `python practice.py 04c`）仍然可用，内部编号沿用旧版，与 V3 课号分开。第 22 课只做架构评审。

Windows 用户可在本机的 `local.private.ps1` 里设置额外工具路径，运行 `. ./local.ps1` 加载。私有配置已从 Git 和练习包排除。
