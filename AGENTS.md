# Repository Guidelines

Sift 维护三档 Mihomo 无节点分流模板：`rules/core.yaml`（大陆白名单）、`rules/gfwlist.yaml`（GFWlist）与 `rules/full.yaml`（完整服务组）。用户文档以 README.md 为准。

## 策略组（Stash 兼容）

「节点选择」不要同时写 `include-all` 与嵌套策略组：Stash iOS 会压掉嵌套选项。手选节点放到独立的「全部节点」select（`include-all`）；「自动测速」「故障转移」继续各自 `include-all`。

## 规则集格式（MRS）

- **尽可能使用 MRS**（`format: mrs`）作为 rule-provider 交付格式，优先于 `.list` / classical 文本集，以降低加载体积与匹配开销、保证性能。
- 三档模板的 domain / ipcidr 提供者默认走 MRS 锚点（如 `mrs-domain` / `mrs-ip`）；新增或更换规则源时，优先选上游已发布的 `.mrs`。
- 仅当上游没有可用 MRS、或必须保留 classical 语义时，才允许临时使用其他格式，并在 PR 说明原因与回退计划。
- 规则集主机统一用 `fastly.jsdelivr.net`（与 `cdn.jsdelivr.net` 同源同内容）。`cdn.jsdelivr.net` 在中国移动直连会被 RST（2026-11 实测移动探测点 0/9，换域名后 9/9），而 provider 以 `proxy: DIRECT` 拉取，不要把主机改回去。
- 不要把「能跑」当成「可以混用格式」：同一行为的规则集，有 MRS 就不要并行引入 `.list` / classical。

## 产品合同（摘要）

三档共用：

- 规则主源仍以 DustinWin 为主；Aethersailor / MetaCubeX 等仅作窄补充（如 Custom Direct、Steam CDN IP、Telegram 域名）。
- `custom-direct-domain` / `custom-direct-ip` 直连优先级仅次于 private（与上游顺序一致），Steam CDN 只保留 IP 集。
- 直连域名集合在 `fake-ip-filter` 标 `real-ip`，并让 `nameserver-policy` 走国内 DNS；`custom-direct-domain` 的策略项排在 `proxy` 之前。
- `apple-cn` 在 `core.yaml` 与 `full.yaml` 一律直连（国内有 CDN，且 Apple 按出口 IP 判商店地区；`proxy` 集的 `+.apple.com` 会先吃掉它，必须把 `apple-cn` 排在 `proxy` 前面）；`gfwlist.yaml` 靠 `MATCH,DIRECT` 已直连，不重复引入。
- `microsoft-cn` 在 `core.yaml` 与 `full.yaml` 一律直连（排在 `proxy` 前面，避免 Windows 更新与微软国内服务被 `proxy` 抢先命中）；`gfwlist.yaml` 靠 `MATCH,DIRECT` 已直连，不重复引入。
- 不引入 `google-cn`。`google.cn` / `gstatic.cn` 已由 `cn` 直连；该集还包含 `dl.google.com`、`fonts.googleapis.com`、`fonts.gstatic.com`、`update.googleapis.com`、`mtalk.google.com`、`connectivitycheck.gstatic.com`，排在 `proxy` 之前会把这些国内直连不通的域名强制直连。
- 保留 include-all 与信息节点 exclude-filter；url-test/自动测速健康检查默认 interval 60、timeout 3000、expected-status 204、max-failed-times 2、lazy true；fallback/故障转移默认 interval 30、timeout 2000、expected-status 204、max-failed-times 1、lazy true（空闲时不探测，有流量经过时仍每 30 秒检查一次）。
- 开启嗅探（HTTP / TLS / QUIC）；不提交节点、订阅或密钥。

`core.yaml` / `gfwlist.yaml`：策略组保持精简（节点选择 / 自动测速 / 故障转移 / 全部节点），不恢复品牌独立组。

`full.yaml`：可有服务组与地区组；`apple-cn` / `microsoft-cn` / `games-cn` → 全球直连。

## 修改与验证

YAML 两空格缩进，不写注释。行为变化同步 README（如有）与路由矩阵。

验证：

```sh
python .agents/skills/sift-route-debug/scripts/check.py
```

提交使用 Conventional Commits；说明行为变化、验证范围与客户端迁移影响。
