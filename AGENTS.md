# Repository Guidelines

Sift 维护三档 Mihomo 无节点分流模板：`rules/core.yaml`（大陆白名单）、`rules/gfwlist.yaml`（GFWlist）与 `rules/full.yaml`（完整服务组）。用户文档以 README.md 为准。

## 策略组（Stash 兼容）

「节点选择」不要同时写 `include-all` 与嵌套策略组：Stash iOS 会压掉嵌套选项。手选节点放到独立的「全部节点」select（`include-all`）；「自动测速」「故障转移」继续各自 `include-all`。

## 规则集格式（MRS）

- **尽可能使用 MRS**（`format: mrs`）作为 rule-provider 交付格式，优先于 `.list` / classical 文本集，以降低加载体积与匹配开销、保证性能。
- 三档模板的 domain / ipcidr 提供者默认走 MRS 锚点（如 `mrs-domain` / `mrs-ip`）；新增或更换规则源时，优先选上游已发布的 `.mrs`。
- 三档 rule-provider 的单文件 `size-limit` 为 10 MiB（`10485760`）。
- rule-provider 统一带 `header: {Accept-Encoding: [identity]}`：MRS 已是 zstd 压缩，避免 CDN 再按 `Accept-Encoding` 分一次缓存变体，identity 体积也更小。
- 仅当上游没有可用 MRS、或必须保留 classical 语义时，才允许临时使用其他格式，并在 PR 说明原因与回退计划。
- 规则集直接引用上游仓库的 raw 地址：DustinWin `ruleset_geodata@mihomo-ruleset`、Aethersailor `Custom_OpenClash_Rules@main/rule`、MetaCubeX `meta-rules-dat@meta`，不改写、不派生、不过滤内容。provider 的 `proxy` 统一为 `节点选择`，经代理下载：国内部分链路直连 `raw.githubusercontent.com` 的 IPv4 会被 RST（2026-12 实测公司 5G 链路 13 个全部 EOF，home 链路正常），IPv6 直连正常但客户端 `ipv6: false` 只解析 A 记录。曾用 `fastly.jsdelivr.net` 镜像中转，因分支缓存 `s-maxage` 12 小时且分支引用无法 purge，已弃用。
- 不要把「能跑」当成「可以混用格式」：同一行为的规则集，有 MRS 就不要并行引入 `.list` / classical。

## 产品合同（摘要）

三档共用：

- 规则主源仍以 DustinWin 为主；Aethersailor / MetaCubeX 等仅作窄补充（如 Custom Direct、Steam CDN IP、Telegram 域名）。
- `custom-direct-domain` / `custom-direct-ip` 和 `steam-cdn-domain` / `steam-cdn-ip` 仅供 `core.yaml` 和 `full.yaml` 使用。Custom Direct 保留紧随私有网络的直连优先级，`steam-cdn-domain` 在两者之间补充 Steam CDN 直连。规则集直接引用上游集合，不做剔除。
- Akamai 前端主机按上游集合归类：`custom-direct-domain` 的 `+.akamaihd.net` / `+.akamaized.net` / `+.sunrisecontent.akamaized.net` 会让命中的主机在 `core.yaml` / `full.yaml` 直连，`gfwlist.yaml` 由 `gfw` 集决定。`steam-cdn-domain` 保留上游的 `+.steamserver.net`。模板不维护手写域名表。
- `core.yaml` 与 `full.yaml` 使用 `cn-lite` 匹配国内域名，保留 `cnip` 作为大陆 IP 兜底，并保留 `games-cn` 以覆盖 `cn-lite` 未收录的国内游戏域名。
- 两档在 `cn-lite` 之后引用 MetaCubeX 的 `tencent`、`alibaba` 和 DustinWin 的 `bilibili` MRS，以补充 QQ、淘宝、哔哩哔哩等国内服务的直连覆盖。三组在 DNS 和路由中均排在 `proxy` 之后。
- 直连域名集合在 `fake-ip-filter` 标 `real-ip`，并让 `nameserver-policy` 走国内 DNS；`custom-direct-domain` 的策略项排在 `proxy` 之前。
- `apple-cn` 在 `core.yaml` 与 `full.yaml` 一律直连（国内有 CDN，且 Apple 按出口 IP 判商店地区；`proxy` 集的 `+.apple.com` 会先吃掉它，必须把 `apple-cn` 排在 `proxy` 前面）；`gfwlist.yaml` 靠 `MATCH,DIRECT` 已直连，不重复引入。
- `microsoft-cn` 在 `core.yaml` 与 `full.yaml` 一律直连（排在 `proxy` 前面，避免 Windows 更新与微软国内服务被 `proxy` 抢先命中）；`gfwlist.yaml` 靠 `MATCH,DIRECT` 已直连，不重复引入。
- 不引入 `google-cn`。`gstatic.cn` 由 `cn-lite` 直连，当前 `google.cn` 在 `core.yaml` / `full.yaml` 先命中 `proxy`，在 `gfwlist.yaml` 命中 `gfw`。`google-cn` 还包含 `dl.google.com`、`fonts.googleapis.com`、`fonts.gstatic.com`、`update.googleapis.com`、`mtalk.google.com`、`connectivitycheck.gstatic.com`，排在 `proxy` 之前会把这些国内直连不通的域名强制直连。
- 保留 include-all 与信息节点 exclude-filter；三档健康检查统一 `expected-status: 204`、`lazy: true`（空闲时不探测，有流量经过时仍按各自 interval 检查）。
- `core.yaml` 与 `full.yaml` 用低唤醒长连接档（减少晚高峰出口抖动与移动端唤醒）：url-test interval 300、timeout 5000、tolerance 150、max-failed-times 2；fallback interval 180、timeout 5000、max-failed-times 1。
- `gfwlist.yaml` 用快速故障转移档：url-test interval 60、timeout 3000、tolerance 50、max-failed-times 2；fallback interval 30、timeout 2000、max-failed-times 1。
- 开启嗅探（HTTP / TLS / QUIC）；不提交节点、订阅或密钥。

`core.yaml` / `gfwlist.yaml`：策略组保持精简（节点选择 / 自动测速 / 故障转移 / 全部节点），不恢复品牌独立组。

`full.yaml`：保留服务组及香港、新加坡、日本、美国、澳门、台湾六个地区组。已移除「其他节点」，手选冷门地区使用「全部节点」。`apple-cn` / `microsoft-cn` / `games-cn` → 全球直连。流媒体匹配 `media` 域名集，纯 IP 流量继续匹配后续规则。

客户端升级至新版 `core.yaml` 或 `full.yaml` 后，可清理旧的 `ruleset/cn.mrs` 缓存。

## 本地工具（tools/sift-route-debug）

模板为 `rules/core.yaml`（矩阵标签 `Sift`）、`rules/gfwlist.yaml`（`Sift-GFW`）与 `rules/full.yaml`（`Sift-Full`）。

```sh
python tools/sift-route-debug/scripts/check.py            # 全量：Mihomo 加载 + 单元测试 + 刷新 MRS 缓存 + 路由矩阵 + diff 检查
python tools/sift-route-debug/scripts/check.py --quick    # 复用已有缓存
python tools/sift-route-debug/scripts/explain_route.py rules/core.yaml googleapis.cn
python tools/sift-route-debug/scripts/explain_route.py rules/core.yaml 223.5.5.5
```

- 全量检查用固定版本 Mihomo（默认 `v1.19.29`，`--version` / `--mihomo` 可覆盖），刷新模板声明的 MRS 缓存后执行路由矩阵并检查 `git diff`；缓存位于 `.cache/`，不提交。
- 变更路由时同步 `matrix_route.py` 的 `default_expectations()`；增删脚本用例放在 `tools/sift-route-debug/tests/`。规则与来源以 YAML 为准，不硬编码其他来源。
- 路由合同：`Sift` / `Sift-GFW` 私有域名与 IP 直连、不设品牌策略组；`Sift` 国内域名（含 Custom Direct、`apple-cn`、`microsoft-cn`、`games-cn`）和大陆 IP 直连，其余未命中直连规则的流量走节点选择；`Sift-GFW` 的 `gfw` / `telegram` 域名和 `telegramip` 走节点选择，其余直连（含 Apple，靠 `MATCH,DIRECT`）；`Sift-Full` 按 DustinWin 服务集拆组（`apple-cn` / `microsoft-cn` / `games-cn` 进全球直连；不加载 `google-cn`，Chrome 下载、字体、FCM 与 Google 连通性检测留给 `proxy` 或服务组），未收录进漏网之鱼。
- 诊断限制：域名诊断不做 DNS 查询，会跳过 IP 规则；未收录域名在运行时可能因解析到大陆 IP 而直连，明确 IP 输入用于验证 IP 集。矩阵不能证明 DNS 上游出口、真实应答、嗅探或节点可用性，部署验证需单独执行。

## 修改与验证

YAML 两空格缩进，不写注释。行为变化同步 README（如有）与路由矩阵。

验证：`python tools/sift-route-debug/scripts/check.py`。

提交使用 Conventional Commits；说明行为变化、验证范围与客户端迁移影响。
