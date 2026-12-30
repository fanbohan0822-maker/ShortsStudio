# ShortsStudio

用文字、场景或小说选段制作竖屏短剧。创作者决定故事、授权范围和预算，平台的目标是自动完成从改编到交付的制作流程。

**M1 整季管理和本地剪辑可用。** 已有素材和时间表时，可以生成 1080 × 1920、30 fps 的 MP4 与 SRT 字幕。文字生成剧本、模型调用、跨集记忆、云端任务和 YouTube 发布仍在规划中。

[当前需求与开发计划](docs/roadmap.md) · [进展记录](CHANGELOG.md) · [素材与时间表说明](使用说明.txt) · [初始需求](docs/短剧自动化平台需求-v0.1.md)

## 已确定的方向

| 创作者的选择 | 平台要支持的行为 |
| --- | --- |
| 混合运行 | 本机与云端共用项目，允许迁移执行任务 |
| 自选交付方式 | 仅导出、上传私享后人工确认、按授权自动定时公开 |
| 自选改编粒度 | 一段一镜、一段一集、全书自动分集，也可逐段指定并锁定边界 |

## 整季管理

Windows 双击 [Studio.cmd](Studio.cmd)，或在仓库根目录运行 `python -X utf8 studio.py`，打开[本机工作台](http://127.0.0.1:1242/)。仅需 Python 3.12 标准库。手动启动时保持终端运行。

1. 新建项目，输入剧名和改编要求，粘贴原文或导入 UTF-8 TXT、Markdown。每季原文上限 500 万字符。可手动添加或插入分集，最多 100 集。
2. 点「保存版本」写入本机，重新打开该季会续建未完成的文本索引。修改剧名仅影响当前季。新建季沿用项目标识。归档会同时保存修改。
3. 从版本列表选取旧版，点「复制此版本」生成新版本。导出清单包含剧名和集名，省略原文、改编要求及凭据。完整备份请停止服务后复制 `projects/studio.sqlite`，勿公开。仅在可信本机使用，数据库未加密，服务无登录验证。

可选集成适用于运行中的本机 Docker 容器 `shortsstudio-arc`（ArcReel 1.2.0）。执行 `python arc_entry.py` 为容器静态首页添加整季管理链接，刷新页面生效。用 `python arc_entry.py --remove` 撤销，重建容器后需重新安装。两个工作台独立存储，此入口不会同步原文或自动启动服务。

## 快速验证

可选的 [ArcReel 分集验证](check_arc.py) 依赖独立运行的 ArcReel 1.2.0。仅在本机 127.0.0.1 的 1241 端口测试。将临时外部访问令牌放入当前进程的 `ARCREEL_TOKEN` 环境变量后运行 `python -X utf8 check_arc.py`。每次创建一个保留在本机的示例项目，按给定切点拆分并读回自编文本。完成后撤销临时令牌。此验证不调用模型。

本地使用 Windows、Python 3.12 和 FFmpeg 9.0.2 验证。剪辑器只用 Python 标准库。FFmpeg 需要支持 libx264、AAC、subtitles（libass）和 zoompan。

首次获取代码时，运行以下命令。

```powershell
git clone https://github.com/fanbohan0822-maker/ShortsStudio.git
cd ShortsStudio
```

将 FFmpeg 加入 PATH，或在 Windows 把可执行文件放在 `bin/ffmpeg.exe`。运行以下测试，它会在临时目录生成纯色画面和静音，不需要账号、API 密钥或原片。

```powershell
python -X utf8 -m unittest -v
```

## 制作一集

复制 [E02](E02) 为新的目录（例如 E03）。根据 [故事示例](E02/story.txt) 准备素材，使用下表填写 UTF-8 文件。每条记录占一行，字段用竖线分隔。

| 文件 | 示例 | 含义 |
| --- | --- | --- |
| [shots.txt](E02/shots.txt) | `02.png\|4\|110\|-` | 素材、秒数、静态图结束缩放百分比、转场 |
| [audio.txt](E02/audio.txt) | `voice.wav\|0\|0` | 音轨、全片起始秒、增益 dB |
| [lines.txt](E02/lines.txt) | `0.2\|3.7\|Hello/Studio` | 全片起止秒、字幕，斜线换行 |

视频原声默认静音，需单独在音轨表中引用。没有字幕或声音时，相应的表可留空。修改时长后需要同步调整字幕和音频位置。

在 Windows 双击该集的 `Render.cmd`，或在项目根目录运行 `python -X utf8 build.py E03`。在该集的 `renders/时间戳/` 下查看 `Short.mp4` 和 `English.srt`。MP4 已嵌入字幕。

## 样例与文件边界

- [E01 · The Last Phone Call](E01) 保存 37.5 秒自动剪辑样例的时间表、台词和发布文案。第一集的制作记录见[进展记录](CHANGELOG.md)。
- [E02 · The New Owner](E02) 是可复制的故事和剪辑模板，尚未制作成片。
- Git 只保存经过筛选的项目文件。原始媒体、小说原文、生成结果、软件二进制和凭据留在本地。单独克隆仓库后，渲染 E01/E02 原内容需要自行配齐对应素材。

## 导入本机 ArcReel

先在 ArcReel 1.2.0 建好项目和集，为目标集建立空白正式脚本。按上文设置临时令牌。将示例中的 my-project 换成项目标识。先预检，再写入。

```powershell
python -X utf8 arc_import.py E01 my-project 1
python -X utf8 arc_import.py E01 my-project 1 --apply
```

仅连接本机 1241 端口。按文件内容复用素材，按镜头与音频操作生成时间线名称。串行重跑时保留同名已编辑版本，请勿并发导入或重命名后重跑。只写初始空时间线。预检只统计缺少的素材，不验证脚本与源片时长。视频按入点 0 裁切，原声静音。最大正增益归零并保留相对音量。字幕、推镜和转场仍用本地剪辑器处理。用完撤销令牌。

## 参与贡献

欢迎改进代码、文档和示例。登录 GitHub 后，[Fork 本仓库](https://github.com/fanbohan0822-maker/ShortsStudio/fork)，在自己的分支提交修改，再向本仓库的 `main` 分支发起 [Pull Request](https://github.com/fanbohan0822-maker/ShortsStudio/pulls)。请简述改动目的和验证结果。提交前检查差异，避免包含凭据、私人素材或未公开的剧本。
