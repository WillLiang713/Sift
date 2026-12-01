<h1 align="center">Sift</h1>

<p align="center">无节点 Mihomo 分流模板</p>

<p align="center">
  <img alt="Rules" src="https://img.shields.io/badge/rules-MRS-green?style=flat-square">
  <img alt="Nodes" src="https://img.shields.io/badge/nodes-not%20included-lightgrey?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square">
</p>

## 规则模板

| 文件 | 模式 | 说明 |
| --- | --- | --- |
| [core.yaml](./rules/core.yaml) | 大陆白名单 | 国内服务（含 apple-cn / microsoft-cn / games-cn）直连，其余走节点选择。 |
| [gfwlist.yaml](./rules/gfwlist.yaml) | GFWlist | GFWlist 域名及 `telegram` 域名、`telegramip` 地址走节点，其余直连。 |
| [full.yaml](./rules/full.yaml) | 完整服务组 | 按国内、AI、流媒体、游戏和 Telegram 等服务分组。流媒体按域名匹配，纯 IP 流量走其他适用规则。 |

`core.yaml` 和 `full.yaml` 使用 `custom-direct-domain`、`custom-direct-ip` 和 `steam-cdn-ip` 补充直连。Abema、Hulu、Prime Video、HBO Asia 和暴雪的指定 Akamai 主机在 `core.yaml` 走节点选择，在 `full.yaml` 走对应的服务组。

客户端每 24 小时尝试从 Fastly jsDelivr 拉取镜像规则集。镜像仓库每日从上游分支同步，来源与运行记录见 [Sift 规则集镜像](https://github.com/WillLiang713/sift-ruleset-mirror)。配置不包含节点。DNS 默认监听 `127.0.0.1:1053`（依赖客户端 TUN `dns-hijack` 或客户端接管，不再监听局域网 `:53`），直连出站强制使用国内 DoH（`direct-nameserver`）。OpenWrt 上的 nikki 等客户端会用 LuCI mixin（如 `nikki.mixin.dns_listen`）覆盖模板的 `listen`，这类部署要改监听端口需同时改 mixin，模板里的 `listen` 不生效。

## 开源许可

本项目以 [MIT License](./LICENSE) 开源发布，可自由使用、修改与再分发，但须保留版权声明与许可条款。
