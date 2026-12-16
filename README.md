# 庆庆视频工作室 · Qingqing Video Studio

## V4 · 从两行台词到产品演示

[在线试看三条成片](https://charlielau.github.io/qingqing-video-studio/v4/) · [工作台源码与使用说明](V4/) · [下载练习包和随课素材](https://github.com/CharlieLau/qingqing-video-studio/releases/download/v4.0.0-rc.2/qingqing-v4-review-1217.zip)

先解压下载的练习包，在 V4/工作室 里双击“开始制作.cmd”。选“体验样片”，第一次导出无需连接 H3。完整安装说明和已知限制见 [V4 指南](V4/README.md)。

## V3 · 互动拆片与原版工程

让 AI 帮你把产品演示从一句需求做到可以交付的版本。你来决定观众要记住什么，程序负责生成任务、剪辑、缓存、送审和返工。

[互动拆片台](https://charlielau.github.io/qingqing-video-studio/)　·　[下载练习包与随课素材](https://github.com/CharlieLau/qingqing-video-studio/releases/tag/v3.0.0)　·　[反馈问题](https://github.com/CharlieLau/qingqing-video-studio/issues)

## 第一次来，从这里开始

打开上方的互动拆片台，先看 69 秒成片，再点一张画面对比原始素材。到第 07 步填产品、受众和希望对方记住的一件事，点「生成制作单」。没有自己的项目可以用会议示例。

**给自己留一份制作单。** 把它复制给能读取素材的 AI，附上允许使用的录屏，请它交付带时间码的分镜表、补拍清单和审片清单。没有素材的地方要求它标明待补拍。

**受邀试读只交一份反馈。** 到第 08 步写下至少一个学会的做法或一个卡点，把导出的反馈 TXT 发给邀请人。无需提交视频、代码或个人制作单。

## 从一条 69 秒的片子开始

顾客问能不能打八折，客服端亮起红字。录屏只拍到了提醒，你会让 AI 在解说里写“系统拦住了发送”吗？

在互动拆片台里点开第 50 秒的镜头，比对录屏和解说。再换到剪辑实验，听听同样两秒录屏，为什么一种剪法打断人声，另一种能让人边看边听。页面里的任务单由本地模板生成。案例用真实生成片段、既有旁白和单独的剪辑时间线制作，角色分工是教学复原。

![本地工作台，选题、制作和版本管理](docs/workbench.png)

## 选一条路线

- **直接运行**　下载本版本源码或克隆仓库，按下方说明启动。
- **从空缺处练习**　从 Release 下载 exercises.zip，解压到独立目录，进入目录后用 python practice.py list 查看课号。
- **看片跟练**　下载 course-assets.zip 并完整解压，打开 assets/拆片台.html。[查看素材对照](docs/materials.md)。

默认 Mock 会生成带提示音的占位视频。它能验证任务和渲染流程，不会生成真人口播。H3 适配器需要另外部署的服务，模型和工作流不随仓库分发。联网服务可能计费。只在本机运行工作台。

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
| `llm.py` / `produce.py` / `cover.jsx` | 无框架 OpenAI 兼容 HTTP 层（Repair Loop + Tool Calling）、编导拆多镜、独立封面与两层缓存 | 第二篇 |
| `library.py` / `templates/` | 可插拔模板库（`template.json` Schema 注册）与统一资料库（SQLite `assets` 幂等与指纹新鲜度校验） | 第二、三篇 |
| `desk.py` / `desk.html` / `agent_cli.py` | FastAPI + 零构建 Vue 3 响应式 6 区块工作台、`cron` 补采、异步幂等队列、`claude` CLI + 智谱 GLM 多 Agent 隔离基座 | 第三篇 |
| `review.py` / `versions.py` / `change.py` / `memory.py` | 抽帧冻结隔离 VLM 审片、不可变批次与并发版本锁、局部返工、退回/返工自动复盘提炼与反例审批闭环 | 第四、五篇 |
| `final.py` / `e2e.py` / `practice.py` | 隔离临时库全流程回归、Playwright 并发/重启回归、读者分步练习包构建（`python practice.py build`） | 第六篇 |

## AI 时代跟练方式

- **路径 A（规格驱动实战）**：运行 `python practice.py build` 生成 `out/exercises.zip` 解压到独立目录，按每课的「任务规格（Spec）」交给 AI IDE 实现（禁止修改 `test_*.py`），再跑本课 `unittest` 验收；
- **路径 B（参考仓库实跑）**：直接在当前目录精读完整参考实现并运行单测与工作台。

在解压后的练习目录执行 `python practice.py list` 查看 22 课与练习片段的对应关系。需要对照答案时，执行 `python practice.py lesson 05` 恢复第 05 课仍保留独立占位标记的片段。自己写代码时请替换掉整行标记。单片段命令（如 `python practice.py 04c`）仍然可用，内部编号沿用旧版，与 V3 课号分开。第 22 课另有独立迁移实验。

Windows 用户可在本机的 `local.private.ps1` 里设置额外工具路径，运行 `. ./local.ps1` 加载。私有配置已从 Git 和练习包排除。


## 使用边界

仓库配套《用 AI 搭建视频工作室》六篇 22 课。课程正文、个人配置、数字人参考照片与参考音频不在此仓库中。请使用自己有权使用的素材。反馈问题时请附版本、复现步骤和脱敏日志，勿粘贴密钥、客户数据或私人文件。
