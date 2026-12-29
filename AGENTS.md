# ShortsStudio 项目协作约定

本项目的主仓库为 [fanbohan0822-maker/ShortsStudio](https://github.com/fanbohan0822-maker/ShortsStudio)。进入项目先读 README、docs/roadmap.md 和 CHANGELOG.md，检查当前分支、远端和未提交修改。

项目负责人已要求持续归档 ShortsStudio 的进度。后续在本仓库开展工作时，按以下方式执行，尊重用户更新的指示。

1. 将影响实现的决定和验收条件整理到 docs/roadmap.md。区分已确认、建议和待验证。旧版需求保留历史原文。
2. 交付功能、修复问题或获得可复用的制作经验后，更新 CHANGELOG.md。使用方式变化时同步 README 或使用说明。只记录项目相关结果，不上传对话原文。
3. 代码有变化时运行相关测试，基础测试为 `python -X utf8 -m unittest -v`。文档改动核对链接、状态与实际能力。仅暂存本次相关文件，检查差异和敏感信息。
4. 将有价值的改动按主题提交，推送至本项目对应的 GitHub 分支并核对远端提交。在 main 上工作时同步 main。遇到推送冲突或权限问题保留本地成果，如实说明同步状态。不要强推或覆盖他人修改。
5. 保留媒体、小说原文、密钥、账号凭据、模型文件和本机构建产物在版本控制之外。项目同步授权仅用于 ShortsStudio，不包括其他项目、模型付费、账号权限变更或视频公开。
