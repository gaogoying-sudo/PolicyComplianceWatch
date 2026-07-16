# Stitch 设计交付入口

当前设计源位于：

`../../stitch/stitch_compliance_watch_intelligence_system/`

其中包含 82 组页面 `code.html + screen.png` 和 `compliance_watch/DESIGN.md`。导出未包含真实 Figma Frame ID，目录名暂作为稳定 `frame_export_id`。

实现规则：

- `docs/frontend/frame-route-matrix.md` 是人工可审阅的 Frame→Route→API 事实表；
- `route-map.yaml` 是当前已承接路由的机器可读索引；
- 原始 HTML 仅作为视觉和信息层级输入，不直接复制静态数据、`href="#"` 或重复组件；
- API 和领域状态以本仓库 FastAPI/OpenAPI 为准；
- 未有真实数据闭环的 Frame 不开放生产路由。
