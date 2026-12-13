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

## 故障转移与手动恢复

需要按订阅顺序优先使用主节点时，在「节点选择」中选「故障转移」。检查间隔不等于切换耗时。新连接失败可能触发额外检查。如果仅探测请求超时，可能要等到下一轮检查才切换。主节点通过复检后，新连接可重新使用它。空闲时暂停周期检查，启动时仍可能探测。

三套模板分开探测两个地址，都要求返回 `204`。自动测速和 Full 地区组使用 `https://cp.cloudflare.com/generate_204`，故障转移使用 `https://www.gstatic.com/generate_204`。各组保持原有检查周期。节点可以访问一个地址但无法访问另一个，因此两组的可用性判断可能不同。

**组内自动选节点，组间需要手动切换。** 如果当前组的探测地址异常，所有节点都可能被判为不可用，组内仍可能选中失效的首个节点。

1. 在「节点选择」中从「故障转移」切到「自动测速」，或反向切换。使用 Full 时，让受影响的服务组跟随「节点选择」。
2. 新建连接访问实际需要的服务。若两组都异常，在「全部节点」中手选一个可用节点，再把「节点选择」切到「全部节点」。
3. 原探测地址恢复后，按需切回原组。若节点本身无法访问 Google 服务，请优先使用「自动测速」或手选节点。

## 节点筛选与规则优先级

三套模板按名称排除流量余额、套餐到期等信息条目。名称中单独出现“机场”“流量”“Traffic”或“距离”仍可入组，例如“日本 Traffic 0.5x”。

`full.yaml` 的地区组按节点名称推断出口。`日本 via HK` 归日本，`新加坡 → US` 和 `SG -> US` 归美国，`香港中转-日本落地` 归日本。未标明方向的多地区名称仍可能进入多个组，可在「全部节点」中手选。

同一域名命中多条规则时，排在前面的规则生效。`full.yaml` 中 Custom Direct 优先于服务组，例如 `liveperson.net` 进入「全球直连」。服务组优先于通用 `cn` 集，例如 `amazonprimevideo.cn` 进入「流媒体」。Fake-IP 例外只决定是否返回真实地址，例如 `www.battle.net` 返回真实地址，按域名匹配时仍进入「游戏平台」。示例随上游规则集更新可能变化。

## DNS 与 Fake-IP 诊断

在域名规则集中，单独的主机名只匹配自身，`+.battle.net` 则同时匹配根域名和子域名。例如当前三套模板中，`stun.l.google.com` 返回真实地址，测试用子域名 `probe.stun.l.google.com` 返回 Fake-IP。两者按域名分流时都走「节点选择」。

可用 `python tools/sift-route-debug/scripts/explain_route.py rules/core.yaml stun.l.google.com` 查看本地规则预测。DNS 策略表示需要解析真实地址时选用的上游，返回 Fake-IP 时不一定查询该上游。实际连接只携带 IP 且无法恢复域名时，域名规则可能不生效。

## 升级迁移

- 三套模板的「故障转移」探测地址从 Cloudflare 改为 Google 的 `www.gstatic.com`。已选该组的用户更新后请检查节点可用性，客户端若覆盖了探测地址，以实际加载的配置为准。

- `full.yaml` 已移除「其他节点」。原先选用该组的用户可在对应的策略组切换到「全部节点」并重新手选。

## 开源许可

本项目以 [MIT License](./LICENSE) 开源发布，可自由使用、修改与再分发，但须保留版权声明与许可条款。
