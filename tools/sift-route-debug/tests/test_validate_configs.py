from __future__ import annotations

import ipaddress
import re
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import explain_route as er  # noqa: E402
import validate_configs as vc  # noqa: E402
import matrix_route as mr  # noqa: E402
import update_cache as uc  # noqa: E402

# raw.githubusercontent.com 的 IPv4 直连在国内部分链路会被 RST，规则集统一经「节点选择」下载。
ALLOWED_PROVIDER_HOSTS = {"raw.githubusercontent.com"}
PROVIDER_PROXY = "节点选择"


class ValidateConfigsTest(unittest.TestCase):
    def test_platform_aliases(self) -> None:
        with mock.patch.object(vc.platform, "system", return_value="Windows"), mock.patch.object(
            vc.platform, "machine", return_value="AMD64"
        ):
            self.assertEqual(vc.platform_id(), ("windows", "amd64", ".zip"))

    def test_selects_compatible_amd64_release_asset_first(self) -> None:
        release = {
            "assets": [
                {"name": "mihomo-linux-amd64-v1.2.3.gz"},
                {"name": "mihomo-linux-amd64-compatible-v1.2.3.gz"},
            ]
        }
        asset = vc.select_asset(release, "linux", "amd64", ".gz", "v1.2.3")
        self.assertEqual(asset["name"], "mihomo-linux-amd64-compatible-v1.2.3.gz")

    def test_falls_back_to_plain_amd64_release_asset(self) -> None:
        release = {"assets": [{"name": "mihomo-linux-amd64-v1.2.3.gz"}]}
        asset = vc.select_asset(release, "linux", "amd64", ".gz", "v1.2.3")
        self.assertEqual(asset["name"], "mihomo-linux-amd64-v1.2.3.gz")

    def test_selects_plain_non_amd64_release_asset_first(self) -> None:
        release = {
            "assets": [
                {"name": "mihomo-linux-arm64-compatible-v1.2.3.gz"},
                {"name": "mihomo-linux-arm64-v1.2.3.gz"},
            ]
        }
        asset = vc.select_asset(release, "linux", "arm64", ".gz", "v1.2.3")
        self.assertEqual(asset["name"], "mihomo-linux-arm64-v1.2.3.gz")

    def test_rejects_unusable_cached_binary(self) -> None:
        result = mock.Mock(returncode=1)
        with mock.patch.object(vc.subprocess, "run", return_value=result):
            self.assertFalse(vc.binary_is_usable(Path("mihomo")))

    def test_discovers_all_repository_templates(self) -> None:
        templates = vc.discover_templates([])
        self.assertEqual(
            [path.relative_to(vc.REPO_ROOT).as_posix() for path in templates],
            ["rules/core.yaml", "rules/full.yaml", "rules/gfwlist.yaml"],
        )

    def test_rule_provider_hosts_stay_mobile_friendly(self) -> None:
        for path in vc.discover_templates([]):
            relative = path.relative_to(vc.REPO_ROOT).as_posix()
            text = path.read_text(encoding="utf-8")
            anchors = {
                f"*{match.group(1)}": match.group(2)
                for match in re.finditer(r"&(mrs-\w+)\s+\{(.*)\}", text)
            }
            for name, fields in uc.parse_template(path)["providers"].items():
                host = urlparse(fields.get("url", "")).hostname or ""
                reference = fields.get("<<")
                inherited = anchors.get(reference, "") if reference else ""
                proxy = fields.get("proxy") or (
                    PROVIDER_PROXY if f"proxy: {PROVIDER_PROXY}" in inherited else None
                )
                with self.subTest(template=relative, provider=name):
                    self.assertIn(
                        host,
                        ALLOWED_PROVIDER_HOSTS,
                        f"{relative} 的 {name} 使用 {host}，IPv4 直连拉取不可靠",
                    )
                    self.assertEqual(
                        proxy,
                        PROVIDER_PROXY,
                        f"{relative} 的 {name} 应经「{PROVIDER_PROXY}」下载",
                    )

    def test_cache_collects_fake_ip_filter_provider(self) -> None:
        templates = vc.discover_templates([])
        for path in templates:
            relative = path.relative_to(vc.REPO_ROOT).as_posix()
            parsed = uc.parse_template(path)
            with self.subTest(template=relative):
                self.assertIn("fakeip-filter", parsed["providers"])
                self.assertIn("fakeip-filter", parsed["used_providers"])

        jobs, _ = uc.collect_jobs(templates)
        labels = {job.names[0] for job in jobs}
        self.assertIn("fakeip-filter", labels)

    def test_route_matrix_covers_every_repository_template(self) -> None:
        discovered = {
            path.relative_to(vc.REPO_ROOT).as_posix() for path in vc.discover_templates([])
        }
        self.assertEqual(set(mr.TEMPLATES.values()), discovered)

    def test_sniffer_skips_private_dst_without_skipping_fake_ip(self) -> None:
        required_cidrs = {
            "127.0.0.0/8",
            "10.0.0.0/8",
            "172.16.0.0/12",
            "192.168.0.0/16",
            "100.64.0.0/10",
        }
        fake_ip_net = ipaddress.ip_network("198.18.0.0/16")

        for path in vc.discover_templates([]):
            relative = path.relative_to(vc.REPO_ROOT).as_posix()
            lines = path.read_text(encoding="utf-8").splitlines()
            in_sniffer = False
            in_skip_dst = False
            cidrs: list[str] = []
            for raw in lines:
                stripped = raw.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                indent = len(raw) - len(raw.lstrip(" "))
                if indent == 0:
                    in_sniffer = stripped == "sniffer:"
                    in_skip_dst = False
                    continue
                if not in_sniffer:
                    continue
                if indent == 2:
                    in_skip_dst = stripped == "skip-dst-address:"
                    continue
                if in_skip_dst and stripped.startswith("- "):
                    cidrs.append(er.clean_value(stripped[2:]))

            with self.subTest(template=relative):
                self.assertTrue(required_cidrs.issubset(set(cidrs)), f"{relative} 缺少私有网段 skip-dst-address")
                for cidr in cidrs:
                    net = ipaddress.ip_network(cidr, strict=False)
                    self.assertFalse(
                        net.overlaps(fake_ip_net),
                        f"{relative} 的 skip-dst-address ({cidr}) 不得覆盖 Fake-IP 网段",
                    )

    def test_resolved_privateip_guard_in_whitelist_templates(self) -> None:
        for relative in ("rules/core.yaml", "rules/full.yaml"):
            parsed = er.parse_template(vc.REPO_ROOT / relative)
            raw_rules = [rule.raw for rule in parsed.rules]
            privateip_rules = [r for r in raw_rules if r.startswith("RULE-SET,privateip,")]
            with self.subTest(template=relative):
                self.assertEqual(privateip_rules, ["RULE-SET,privateip,DIRECT"])
                resolved_idx = raw_rules.index("RULE-SET,privateip,DIRECT")
                steam_ip_idx = next(i for i, r in enumerate(raw_rules) if r.startswith("RULE-SET,steam-cdn-ip,"))
                self.assertLess(resolved_idx, steam_ip_idx)

        gfw = er.parse_template(vc.REPO_ROOT / "rules/gfwlist.yaml")
        gfw_privateip = [rule.raw for rule in gfw.rules if rule.raw.startswith("RULE-SET,privateip,")]
        self.assertEqual(gfw_privateip, ["RULE-SET,privateip,DIRECT,no-resolve"])

    def test_node_exclusions(self) -> None:
        for relative in mr.TEMPLATES.values():
            text = (vc.REPO_ROOT / relative).read_text(encoding="utf-8")
            pattern = re.search(r'^  node-exclude: &node-exclude "(.+)"$', text, re.MULTILINE)[1]
            for node in ("香港 低流量倍率", "日本 Traffic 0.5x", "新加坡 机场专线", "美国 短距离"):
                with self.subTest(template=relative, node=node):
                    self.assertNotRegex(node, pattern)
            for node in ("剩余流量 2 GB", "流量：0 GB", "套餐到期", "机场入口", "距离 3 天",
                         "Traffic: 1GB", "流量 1.5 GB", "Traffic 5GiB", "Remaining Traffic", "Traffic Left", "Expires tomorrow"):
                with self.subTest(template=relative, node=node):
                    self.assertRegex(node, pattern)

    def test_health_check_profiles(self) -> None:
        for path in vc.discover_templates([]):
            text = path.read_text(encoding="utf-8")
            fast = path.stem == "gfwlist"
            profiles = {
                "url-test": (60, 3000, 2, 50) if fast else (300, 5000, 2, 150),
                "fallback": (30, 2000, 1, None) if fast else (180, 5000, 1, None),
            }
            anchors = dict(re.findall(r"^  [\w-]+: &([\w-]+)\n((?:    .+\n)+)", text, re.M))
            groups = dict(re.findall(r"^  - name: (.+)\n((?:    .+\n)+)", text, re.M))
            with self.subTest(template=path.name, group="节点选择"):
                self.assertIn("      - 故障转移\n", groups["节点选择"])
                self.assertIn("      - 全部节点\n", groups["节点选择"])
                self.assertIn("    type: select\n", groups["全部节点"])
                self.assertIn("    include-all: true\n", groups["全部节点"])

            expected = {"自动测速": "url-test", "故障转移": "fallback"}
            if path.stem == "full":
                for region in ("香港", "新加坡", "日本", "美国", "澳门", "台湾"):
                    expected[region + "节点"] = "url-test"

            for name, kind in expected.items():
                with self.subTest(template=path.name, group=name):
                    # Match the repository's flat group anchors, including per-group overrides.
                    fields = dict(re.findall(r"^    ([\w-]+): (.+)$", anchors[kind], re.M))
                    self.assertIn(f"    <<: *{kind}\n", groups[name])
                    fields.update(re.findall(r"^    ([\w-]+): (.+)$", groups[name], re.M))
                    interval, timeout, failures, tolerance = profiles[kind]
                    self.assertEqual(fields["type"], kind)
                    self.assertEqual(fields["lazy"], "true")
                    host = "www.gstatic.com" if kind == "fallback" else "cp.cloudflare.com"
                    self.assertEqual(fields["url"], f"https://{host}/generate_204")
                    self.assertEqual(fields["expected-status"], "204")
                    self.assertEqual(fields["interval"], str(interval))
                    self.assertEqual(fields["timeout"], str(timeout))
                    self.assertEqual(fields["max-failed-times"], str(failures))
                    if tolerance is not None:
                        self.assertEqual(fields["tolerance"], str(tolerance))

    def test_full_region_filters_match_expected_nodes(self) -> None:
        text = (vc.REPO_ROOT / "rules/full.yaml").read_text(encoding="utf-8")
        anchor_values = dict(
            re.findall(r'^  (filter-[a-z]+): &\1 "(.+)"$', text, re.MULTILINE)
        )

        for node, key in (
            ("日本 Osaka via HK", "filter-jp"),
            ("HK VIA Singapore", "filter-hk"),
            ("新加坡 Singapore → US", "filter-us"),
            ("香港中转-日本落地", "filter-jp"),
            ("🇭🇰 HK -> 🇹🇼 TW", "filter-tw"),
            ("香港中转-01", "filter-hk"),
            ("澳门中转", "filter-mo"),
            ("HKG-01", "filter-hk"),
            ("狮城-01", "filter-sg"),
            ("US-Ashburn-01", "filter-us"),
            ("弗吉尼亚-01", "filter-us"),
            ("圣荷西-01", "filter-us"),
            ("JP-Chiba-01", "filter-jp"),
            ("千叶-01", "filter-jp"),
            ("TW-Hinet-01", "filter-tw"),
            ("MFM-01", "filter-mo"),
        ):
            with self.subTest(node=node, key=key):
                matched = {k for k, pattern in anchor_values.items() if re.search(pattern, node)}
                self.assertEqual(matched, {key})

    def test_whitelist_templates_use_cn_without_brand_patches(self) -> None:
        for relative in ("rules/core.yaml", "rules/full.yaml"):
            parsed = er.parse_template(vc.REPO_ROOT / relative)
            with self.subTest(template=relative):
                self.assertIn("cn", parsed.providers)
                for removed in ("cn-lite", "tencent", "alibaba", "bilibili"):
                    self.assertNotIn(removed, parsed.providers)

    def test_full_optimizations_keep_service_routing_and_drop_other_region(self) -> None:
        full_path = vc.REPO_ROOT / "rules/full.yaml"
        text = full_path.read_text(encoding="utf-8")
        self.assertNotIn("other-region-exclude", text)
        self.assertNotIn("其他节点", text)

        parsed = er.parse_template(full_path)
        fake_ip_sets = {r.parts[1] for r in parsed.fake_ip_filter if r.parts and r.parts[0] == "RULE-SET"}
        ns_sets = {name for names, _ in parsed.nameserver_policy for name in names}
        route_rules = [r.raw for r in parsed.rules]
        self.assertNotIn("ai", fake_ip_sets)
        self.assertNotIn("telegram", fake_ip_sets)
        self.assertNotIn("ai", ns_sets)
        self.assertNotIn("telegram", ns_sets)
        self.assertIn("RULE-SET,ai,AI", route_rules)
        self.assertIn("RULE-SET,telegram,Telegram", route_rules)


if __name__ == "__main__":
    unittest.main()
