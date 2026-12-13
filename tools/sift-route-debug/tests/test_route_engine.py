from __future__ import annotations

import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import explain_route as er  # noqa: E402
import matrix_route as mr  # noqa: E402


class DomainProviderIndexTest(unittest.TestCase):
    def test_cache_refresh_failure_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            failed = mock.Mock(returncode=1)
            with mock.patch.object(mr.subprocess, "run", return_value=failed):
                self.assertFalse(mr.update_all_caches(Path(temp_dir), list(mr.TEMPLATES)))

    def test_first_match_order_and_suffix_exact(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "rules.list"
            path.write_text(
                "\n".join(
                    [
                        "DOMAIN-SUFFIX,example.com",
                        "DOMAIN,www.example.com",
                        "DOMAIN-KEYWORD,ads",
                        "+.cdn.example.com",
                        "DOMAIN-REGEX,^foo[0-9]+\\.bar$",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            index = er.build_domain_index(path)

            # Earlier broader suffix wins over later more-specific entries.
            self.assertEqual(index.match("www.example.com")[1], "DOMAIN-SUFFIX,example.com")
            self.assertEqual(index.match("a.cdn.example.com")[1], "DOMAIN-SUFFIX,example.com")
            self.assertEqual(index.match("tracker-ads.example.org")[1], "DOMAIN-KEYWORD,ads")
            self.assertEqual(index.match("foo12.bar")[1], "DOMAIN-REGEX,^foo[0-9]+\\.bar$")
            self.assertIsNone(index.match("unrelated.test"))

            # When the specific suffix is listed first, it wins for that host.
            path.write_text("+.cdn.example.com\nDOMAIN-SUFFIX,example.com\n", encoding="utf-8")
            index = er.build_domain_index(path)
            self.assertEqual(index.match("a.cdn.example.com")[1], "+.cdn.example.com")
            self.assertEqual(index.match("www.example.com")[1], "DOMAIN-SUFFIX,example.com")

    def test_decoded_mrs_host_is_exact_unless_suffix_is_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "filter.list"
            path.write_text("time.example.org\n+.cdn.example.org\n", encoding="utf-8")
            index = er.build_domain_index(path)
            self.assertIsNotNone(index.match("TIME.example.org."))
            self.assertIsNone(index.match("probe.time.example.org"))
            self.assertIsNotNone(index.match("cdn.example.org"))
            self.assertIsNotNone(index.match("probe.cdn.example.org"))

    def test_route_engine_ruleset_domain(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cache = root / "cache"
            ruleset_dir = cache / "ruleset" / er.cache_key("https://example.test/ads.list")
            ruleset_dir.mkdir(parents=True)
            (ruleset_dir / "ads.list").write_text("DOMAIN-SUFFIX,doubleclick.net\n", encoding="utf-8")
            (ruleset_dir / "manifest.json").write_text(
                '{"url":"https://example.test/ads.list","file":"ads.list"}\n',
                encoding="utf-8",
            )
            template = root / "t.yaml"
            template.write_text(
                "\n".join(
                    [
                        "rule-providers:",
                        "  ads:",
                        "    type: http",
                        "    behavior: domain",
                        "    format: text",
                        "    url: https://example.test/ads.list",
                        "rules:",
                        "  - RULE-SET,ads,广告拦截",
                        "  - MATCH,节点选择",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            engine = er.RouteEngine(cache)
            hit = engine.diagnose(template, "ad.doubleclick.net")
            miss = engine.diagnose(template, "www.baidu.com")
            self.assertEqual(hit.get("policy"), "广告拦截")
            self.assertEqual(miss.get("policy"), "节点选择")

    def test_route_engine_dns_fake_ip_and_nameserver_policy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cache = root / "cache"
            for name, url, content in (
                ("proxy", "https://example.test/proxy.list", "+.google.com\n"),
                ("cn", "https://example.test/cn.list", "+.jd.com\ndl.google.com\n"),
            ):
                ruleset_dir = cache / "ruleset" / er.cache_key(url)
                ruleset_dir.mkdir(parents=True)
                (ruleset_dir / f"{name}.list").write_text(content, encoding="utf-8")
                (ruleset_dir / "manifest.json").write_text(
                    f'{{"url":"{url}","file":"{name}.list"}}\n',
                    encoding="utf-8",
                )
            template = root / "dns.yaml"
            template.write_text(
                "\n".join(
                    [
                        "dns:",
                        "  fake-ip-filter:",
                        "    - RULE-SET,proxy,fake-ip",
                        "    - RULE-SET,cn,real-ip",
                        "    - MATCH,fake-ip",
                        "  nameserver: *overseas-dns",
                        "  nameserver-policy:",
                        '    "rule-set:proxy": *overseas-dns',
                        '    "rule-set:cn": *domestic-dns',
                        "rule-providers:",
                        "  proxy:",
                        "    type: http",
                        "    behavior: domain",
                        "    format: text",
                        "    url: https://example.test/proxy.list",
                        "  cn:",
                        "    type: http",
                        "    behavior: domain",
                        "    format: text",
                        "    url: https://example.test/cn.list",
                        "rules:",
                        "  - MATCH,节点选择",
                        "",
                    ]
                ),
                encoding="utf-8",
            )
            engine = er.RouteEngine(cache)
            cn_dns = engine.diagnose_dns(template, "www.jd.com")
            self.assertEqual(cn_dns.get("fake_ip"), "real-ip")
            self.assertEqual(cn_dns.get("nameserver"), "*domestic-dns")

            google_dns = engine.diagnose_dns(template, "dl.google.com")
            self.assertEqual(google_dns.get("fake_ip"), "fake-ip")
            self.assertEqual(google_dns.get("nameserver"), "*overseas-dns")

            unlisted_dns = engine.diagnose_dns(template, "unlisted.example")
            self.assertEqual(unlisted_dns.get("fake_ip"), "fake-ip")
            self.assertEqual(unlisted_dns.get("nameserver"), "*overseas-dns")

            # A later CN hit cannot prove the answer when the earlier proxy set is missing.
            proxy_dir = cache / "ruleset" / er.cache_key("https://example.test/proxy.list")
            (proxy_dir / "proxy.list").unlink()
            incomplete = engine.diagnose_dns(template, "dl.google.com")
            self.assertEqual(incomplete.get("raw"), "missing cache: proxy")
            self.assertIsNone(incomplete.get("fake_ip"))


if __name__ == "__main__":
    unittest.main()
