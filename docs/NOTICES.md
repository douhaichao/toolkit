# 许可与分发范围

Copyright (c) 2026 douhaichao

[MIT 许可证](../LICENSE) 适用于本版本中权利人已授权的 Toolkit 业务代码。第三方作品保留各自的许可和版权。名称、标识和外部服务的使用仍受各自条款约束。

## 随附内容

- 共享 UI 和 Web 镜像包含 Phosphor core 2.1.1 的 164 个名称、492 个形态。保留 Copyright (c) 2023 Phosphor Icons 及三份完整的 MIT 声明，分发对应构建时一起提供。[共享源码](../shared/ui/LICENSE.phosphor) · [Web](../toolkit-web/web/public/licenses/phosphor.txt) · [Desktop](../toolkit-desktop/public/licenses/phosphor.txt)。
- 服务端通用业务逻辑、结构脚本、Web 与 Desktop 前端源码随附。运营者应在启用服务前自行核定并填写隐私、服务条款及联系渠道。现有法律页只是未生效模板。
- package-lock.json 和 requirements.txt 描述外部依赖。安装包、字体、素材库、服务凭据、浏览器、模型和原生运行时未随附。再分发构建产物时应按实际捆绑内容逐项保留许可、版权和 NOTICE，另行处理原生依赖的源码等义务，包括部分平台 sharp 依赖中的 LGPL 条件。

## 功能边界

本版本不提供原生安装包、受限解析及解密实现、专用说明和私有资源。明文 MP4 只做文件头判别。需要部署方提供的外部服务、凭据、通用 Skill 模板和媒体资源不会自动取得。详见[配置表](CONFIGURATION.md)和[初始化说明](scripts/README.md)。
