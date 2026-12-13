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

`core.yaml` 和 `full.yaml` 使用 Custom Direct 和 Steam CDN 的域名与 IP 规则集补充直连。规则集直接引用上游仓库发布的文件，不做改写，Custom Direct 的 Akamai 通配规则会让命中的主机直连。

客户端每 24 小时从上游仓库的 raw 地址拉取规则集，下载经「节点选择」组，避免国内网络对 raw IPv4 的干扰。配置不包含节点。DNS 默认监听 `127.0.0.1:1053`（依赖客户端 TUN `dns-hijack` 或客户端接管，不再监听局域网 `:53`），直连出站强制使用国内 DoH（`direct-nameserver`）。OpenWrt 上的 nikki 等客户端会用 LuCI mixin（如 `nikki.mixin.dns_listen`）覆盖模板的 `listen`，这类部署要改监听端口需同时改 mixin，模板里的 `listen` 不生效。

`core.yaml` 和 `full.yaml` 采用低唤醒健康检查，自动测速每 300 秒、故障转移每 180 秒检查一次，空闲时暂停。完整服务组的香港、新加坡、日本、美国、澳门和台湾节点组沿用自动测速档位。`gfwlist.yaml` 采用快速故障转移档，自动测速每 60 秒、故障转移每 30 秒检查一次。

## 节点筛选与规则优先级

三套模板按名称排除流量余额、套餐到期等信息条目。名称中单独出现“机场”“流量”“Traffic”或“距离”仍可入组，例如“日本 Traffic 0.5x”。

`full.yaml` 的地区组按节点名称推断出口。`日本 via HK` 归日本，`新加坡 → US` 和 `SG -> US` 归美国，`香港中转-日本落地` 归日本。未标明方向的多地区名称仍可能进入多个组，可在「全部节点」中手选。

同一域名命中多条规则时，排在前面的规则生效。`full.yaml` 中 Custom Direct 优先于服务组，例如 `liveperson.net` 进入「全球直连」。服务组优先于通用 `cn` 集，例如 `amazonprimevideo.cn` 进入「流媒体」。Fake-IP 例外只决定是否返回真实地址，例如 `www.battle.net` 返回真实地址，按域名匹配时仍进入「游戏平台」。示例随上游规则集更新可能变化。

## 升级迁移

- `full.yaml` 已移除「其他节点」。原先选用该组的用户可在对应的策略组切换到「全部节点」并重新手选。

## 开源许可

本项目以 [MIT License](./LICENSE) 开源发布，可自由使用、修改与再分发，但须保留版权声明与许可条款。
