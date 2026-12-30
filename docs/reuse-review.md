# ShortsStudio 现有项目复用调研

2026-12-30 · 技术建议，尚未选定依赖。[开发计划](roadmap.md) · [进展记录](../CHANGELOG.md)

**建议先在本机试用 ArcReel v1.2.0，让它承担从原文到剪辑的工作。** 先用它已有的工作台和外部工具接口验证一集。保留 ShortsStudio 现有 FFmpeg 剪辑器作对照。如果已有界面足够好，就省去重复开发编辑器的工作。首轮只用本地测试材料，无需购买模型额度。

## 候选筛选

比较四件事。能否按用户指定的段落分集，能否从外部程序控制，能否交付竖屏成片，能否在失败时查清已完成的任务与费用。许可证标识取自所查版本的 LICENSE。引入代码、修改分发或提供在线服务前，按具体用法复核许可和第三方依赖。

| 候选与许可证 | 值得复用的部分 | 取舍 |
| --- | --- | --- |
| [ArcReel v1.2.0](https://github.com/ArcReel/ArcReel/releases/tag/v1.2.0) · [AGPL-3.0](https://github.com/ArcReel/ArcReel/blob/v1.2.0/LICENSE) | [外部 MCP](https://docs.arc-reel.com/guide/agent-engines/) 可连接自动化程序。覆盖整本或单集导入、角色与素材、分镜、配音、时间线、成片及剪映草稿。 | 优先独立运行，暂不合入源码。要测跨镜字幕、无需人工点选的范围、模型授权和版本升级。 |
| [ViMax](https://github.com/HKUDS/ViMax/tree/dbbe9479ba5efade0a12b3c97ea632d3a51efebb) · [MIT](https://github.com/HKUDS/ViMax/blob/dbbe9479ba5efade0a12b3c97ea632d3a51efebb/LICENSE) | [规划、渲染、查状态](https://github.com/HKUDS/ViMax/blob/dbbe9479ba5efade0a12b3c97ea632d3a51efebb/agent_runtime/mcp_server.py) 分开调用。[小说流程](https://github.com/HKUDS/ViMax/blob/dbbe9479ba5efade0a12b3c97ea632d3a51efebb/pipelines/novel2movie_pipeline.py) 保存事件、场景和人物。 | 若要把生成流程嵌入自有 Python 服务，优先验证它。所查 MCP 入口单次原文最多 200,000 字符，长篇需要分批。规划仍可能产生模型费用。 |
| [Toonflow](https://github.com/HBAI-Ltd/Toonflow-app/tree/51faf98863adbcdfce8058bd8cf01cc772f4f53f) · [MIT](https://github.com/HBAI-Ltd/Toonflow-app/blob/51faf98863adbcdfce8058bd8cf01cc772f4f53f/LICENSE) | 可视化画布、人物素材和多模型节点，适合导演手动调整。[MCP 说明](https://github.com/HBAI-Ltd/Toonflow-app/blob/51faf98863adbcdfce8058bd8cf01cc772f4f53f/packages/mcp/README.md) 区分服务端和界面操作。 | 文件与媒体能力可单独使用，部分画布操作依赖打开的窗口或网页，先作为精修候选。 |
| [Jellyfish](https://github.com/Forget-C/Jellyfish/tree/80c49a6b77ca9a44389b6ea33100073e9c51fff4) · [Apache-2.0](https://github.com/Forget-C/Jellyfish/blob/80c49a6b77ca9a44389b6ea33100073e9c51fff4/LICENSE) | 读取了 [OpenAPI 描述](https://github.com/Forget-C/Jellyfish/blob/80c49a6b77ca9a44389b6ea33100073e9c51fff4/front/openapi.json)，有章节拆分、分镜候选、差异、重试和连续性检查。 | 需要自建前端时再试。接口由其前后端共用，版本兼容性和独立授权流程需实测。 |
| [Drama Skills](https://github.com/zenstory-ai/drama-skills/tree/590755059d9d0d32c05a06effdabe6a25adc5869) · [MIT](https://github.com/zenstory-ai/drama-skills/blob/590755059d9d0d32c05a06effdabe6a25adc5869/LICENSE) | 适合参考剧本、视觉设定和跨镜一致性检查。 | 辅助创作候选。脚本对中文文档结构有约定，需验证英文字幕工作流。 |

## 为什么先试 ArcReel

已对照 v1.2.0 源码核实下面 14 个工具的声明。实际实例还需通过工具列表和调用回执验证可用性。

| 步骤 | 工具与证据 | 需由 ShortsStudio 控制的部分 |
| --- | --- | --- |
| 分集 | [项目与原文](https://github.com/ArcReel/ArcReel/blob/v1.2.0/server/agent_toolset/project_entry.py) 的 `create_project`、`upload_source`、`read_source_window`、`cut_episodes`、`get_episode_source` | 保留段落编号、人工锁定的切点和原文版本。自动判断剧情切点仍需规则或模型。 |
| 素材 | [素材工具](https://github.com/ArcReel/ArcReel/blob/v1.2.0/server/agent_toolset/materials.py) 的 `import_material` | 外部调用需先取得上传票据。记录媒体版本，避免每次重做都上传整集。 |
| 开支 | [生成工具](https://github.com/ArcReel/ArcReel/blob/v1.2.0/server/agent_toolset/media_generation.py) 的 `estimate_generation` 和 `submit_generation` | 估价和提交分开。费用未知或超出授权预算时停在估价阶段。 |
| 恢复 | [批量任务](https://github.com/ArcReel/ArcReel/blob/v1.2.0/server/agent_toolset/generation_batches.py) 的 `get_generation_status`、`get_project_cost`、`retry_task_download` | 保存回执。已生成但下载失败时只重新取件，状态未知时不重复下单。 |
| 交付 | [时间线](https://github.com/ArcReel/ArcReel/blob/v1.2.0/server/agent_toolset/edit_timelines.py) 的 `create_timeline`、`edit_timeline`、`export_timeline` | 对照现有样片，验证字幕、音轨和画幅。成片与剪映草稿分别验收。 |

[火山方舟 Seedance API](https://docs.volcengine.com/docs/ark/video-generation-tutorial?lang=zh) 是可评估的模型入口。[ArcReel 方舟后端](https://github.com/ArcReel/ArcReel/blob/v1.2.0/lib/backends/video_backends/ark.py) 有对应实现。不能据此假定即梦网页会员或积分可用。模型权限、单价和额度在实际接入前单独确认。

## 第一次验证怎样算通过

1. **本机隔离运行。** 采用官方 v1.2.0 对应版本，核实版本后启动，保留认证，只监听本机。先验证工具发现和创建空项目，不配置付费模型。用合成测试素材验证导入，无需上传私人媒体。
2. **原文可逆。** 用三个自编段落，前两段合成第一集，第三段为第二集。按[原文参数](https://github.com/ArcReel/ArcReel/blob/v1.2.0/server/services/project/entry.py)保存版本和 Unicode 码点位置，逐集读回，拼接后必须与原文逐字相同。旧版本不能覆盖新分段。
3. **现有成片可复现。** 用 [E01](../E01) 的 10 个镜头、4 条音轨与 9 条字幕做本地对照。竖屏 1080 × 1920，30 fps，37.5 秒，允许相差一帧。已核对第 7、8 条字幕分别跨过 23.2 秒与 29.2 秒的剪切点，须保持至 26.2 和 29.3 秒。避免按镜头切断台词。若外部时间线有损，保留原有剪辑器完成最终混音和压字幕。
4. **再测付费与恢复。** 获得模型调用与费用授权后，只生成一个镜头。核对预估、实际扣费与任务编号，模拟取件中断。确认只下载一次有效结果且不重复扣费后再考虑整集。

本轮完成的是 GitHub 版本、许可证、源码和接口描述核对，以及现有时间表检查。未安装或执行上游代码，未发送剧本、调用模型或发布视频。以上验证步骤仍待运行。跨集长期记忆、混合部署和 YouTube 三档发布保留为单独验收项。
