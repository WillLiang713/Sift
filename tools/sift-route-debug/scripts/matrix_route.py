#!/usr/bin/env python3
"""Regression matrix: first-match domain routes for all Sift templates under rules/.

Uses template-declared providers only (via explain_route helpers).
Domain-only diagnosis: providers with behavior ipcidr are
skipped for domain input.

Exit 0 if all FAIL-level expectations pass; exit 1 on any FAIL.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

# scripts/ -> sift-route-debug -> tools -> repo root
REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import explain_route as er  # noqa: E402

DEFAULT_CACHE = REPO_ROOT / ".cache" / "sift-route-debug"
UPDATE_CACHE = SCRIPTS / "update_cache.py"


def utf8_python_env() -> Dict[str, str]:
    """Return an environment that makes child Python output UTF-8 on Windows."""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


WHITELIST = "Sift"
GFWLIST = "Sift-GFW"
FULL = "Sift-Full"

TEMPLATES: Dict[str, str] = {
    WHITELIST: "rules/core.yaml",
    GFWLIST: "rules/gfwlist.yaml",
    FULL: "rules/full.yaml",
}

# Canonical probe domains for whole-tree regression after routing design changes.
CUSTOM_DIRECT_OVERLAPS = ("liveperson.net", "chii.in", "tiktokcdn.com.akamaized.net")
FULL_CN_OVERLAPS = (("amazonprimevideo.cn", "流媒体"), ("bluearchive-cn.com", "游戏平台"))
FULL_REAL_IP_SERVICES = (("joox.com", "流媒体"), ("battle.net", "游戏平台"), ("www.battle.net", "游戏平台"))

STEAM_CN_HOST = "alibaba.cdn.steampipe.steamcontent.com"

DEFAULT_DOMAINS: List[str] = [
    STEAM_CN_HOST,
    "ton.org",
    "router.lan",
    "stun.l.google.com",
    "probe.stun.l.google.com",
    "gemini.google.com",
    *CUSTOM_DIRECT_OVERLAPS,
    *(d for d, _ in FULL_CN_OVERLAPS + FULL_REAL_IP_SERVICES),
    "localhost",
    "ad.doubleclick.net",
    "pagead2.googlesyndication.com",
    "googleapis.cn",
    "gstatic.cn",
    "www.google.cn",
    "www.google.com",
    "dl.google.com",
    "update.googleapis.com",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "connectivitycheck.gstatic.com",
    "mtalk.google.com",
    "redirector.gvt1.com",
    "play.googleapis.com",
    "xn--ngstr-lra8j.com",
    "recaptcha.net",
    "cm.steampowered.com",
    "steamcontent.com",
    "steamserver.net",
    "steamcdn-a.akamaihd.net",
    "abematv.akamaized.net",
    "assetshuluimcom-a.akamaihd.net",
    "avodmp4s3ww-a.akamaihd.net",
    "hboasia1-i.akamaihd.net",
    "blzddist1-a.akamaihd.net",
    "sunrisecontent.akamaized.net",
    "st.dl.eccdnx.com",
    "store.steampowered.com",
    "steamcommunity.com",
    "cmp1-hkg1.steamserver.net",
    "45.121.184.5",
    "198.41.192.1",
    "apps.apple.com",
    "download.windowsupdate.com",
    "metacubex.github.io",
    "www.youtube.com",
    "scholar.google.com",
    "challenges.cloudflare.com",
    "www.cloudflare.com",
    "chatgpt.com",
    "openai.com",
    "claude.ai",
    "www.netflix.com",
    "www.disneyplus.com",
    "open.spotify.com",
    "www.tiktok.com",
    "www.twitch.tv",
    "www.hulu.com",
    "iq.com",
    "www.apple.com",
    "icloud.com",
    "www.microsoft.com",
    "office.com",
    "onedrive.live.com",
    "github.com",
    "x.com",
    "discord.com",
    "web.telegram.org",
    "toncenter.com",
    "reddit.com",
    "www.baidu.com",
    "www.qq.com",
    "www.taobao.com",
    "www.bilibili.com",
    "www.jd.com",
    "www.163.com",
    "www.xiaomi.com",
    "www.huawei.com",
    "www.weibo.com",
    "www.xiaohongshu.com",
    "www.iqiyi.com",
    "www.ctrip.com",
    "www.didichuxing.com",
    "www.cmbchina.com",
    "www.volcengine.com",
    "feishucdn.com",
    "intltencentcos.com",
    "ae-rus.net",
    "adobe.com",
    "pool.ntp.org",
    "cn.pool.ntp.org",
    "msftconnecttest.com",
    "msftncsi.com",
    "services.googleapis.cn",
    "192.168.1.1",
    "223.5.5.5",
    "8.8.8.8",
    "149.154.167.50",
    "unlisted-sift-probe-73921.com",
]

SHORT = {
    "节点选择": "节点",
    "全球直连": "直连",
    "漏网之鱼": "漏网",
    "游戏平台": "游戏",
    "流媒体": "流媒",
    "Telegram": "TG",
    "DIRECT": "DIR",
    "AI": "AI",
}

Expectation = Tuple[str, Sequence[str], Set[str], str]
DnsExpectation = Tuple[str, Sequence[str], str, str, str]


def default_expectations() -> Sequence[Expectation]:
    """Per-template product contract.

    ``Sift`` is the mainland whitelist: private / custom-direct-domain /
    custom-direct-ip / apple-cn / microsoft-cn / games-cn / cn / cnip /
    Steam CDN and mainland IPs go direct. Remaining traffic goes to 节点选择.
    ``Sift-GFW`` proxies ``telegram``, ``telegramip`` and ``gfw``, everything else goes
    direct. ``Sift-Full`` uses
    DustinWin service sets plus custom-direct-domain / custom-direct-ip and
    Steam CDN sets. Upstream publishes these sets unchanged, so the
    Custom Direct Akamai wildcards make those hosts direct in both templates
    and the Steam CDN set keeps ``+.steamserver.net`` direct. CN
    Apple/Microsoft/games go to 全球直连. ``google-cn`` is not loaded:
    ``gstatic.cn`` stays direct via ``cn``. The current ``proxy`` set
    matches ``google.cn`` first. Chrome downloads, fonts, FCM and connectivity
    checks stay on ``proxy`` or a service group. AI/media/games/Telegram(+IP) go
    to theirs, ``proxy`` to 节点选择, MATCH to 漏网之鱼.
    """
    cn_major_sites = (
        "www.jd.com",
        "www.163.com",
        "www.xiaomi.com",
        "www.huawei.com",
        "www.weibo.com",
        "www.xiaohongshu.com",
        "www.iqiyi.com",
        "www.ctrip.com",
        "www.didichuxing.com",
        "www.cmbchina.com",
        "www.volcengine.com",
        "feishucdn.com",
    )
    overseas_cn_brand_sites = ("intltencentcos.com", "ae-rus.net")
    whitelist_direct = ("localhost", "metacubex.github.io", "www.baidu.com", "www.qq.com",
                        "www.taobao.com", "www.bilibili.com", *cn_major_sites,
                        "192.168.1.1", "223.5.5.5",
                        "st.dl.eccdnx.com", "45.121.184.5", "198.41.192.1",
                        "adobe.com", "pool.ntp.org", "steamcdn-a.akamaihd.net",
                        "cn.pool.ntp.org", "msftconnecttest.com", "msftncsi.com",
                        "cm.steampowered.com", "cmp1-hkg1.steamserver.net",
                        "abematv.akamaized.net", "assetshuluimcom-a.akamaihd.net",
                        "avodmp4s3ww-a.akamaihd.net", "hboasia1-i.akamaihd.net",
                        "blzddist1-a.akamaihd.net", "sunrisecontent.akamaized.net",
                        "apps.apple.com", "iosapps.itunes.apple.com",
                        "appleid.cdn-apple.com",
                        "download.windowsupdate.com")
    whitelist_proxy = ("play.googleapis.com", "googleapis.cn", "services.googleapis.cn",
                       "xn--ngstr-lra8j.com", "github.com", "8.8.8.8", "149.154.167.50",
                       "unlisted-sift-probe-73921.com", *overseas_cn_brand_sites,
                       "store.steampowered.com", "steamcommunity.com", "web.telegram.org", "toncenter.com",
                       "office.com", "onedrive.live.com", "www.google.cn",
                       "www.microsoft.com", "steamcontent.com")
    whitelist_ai = ("chatgpt.com", "openai.com", "claude.ai", "gemini.google.com")
    gfwlist_direct = ("localhost", "www.baidu.com", "www.qq.com", "www.taobao.com",
                      "www.bilibili.com", *cn_major_sites, *overseas_cn_brand_sites,
                      "192.168.1.1", "223.5.5.5", "8.8.8.8",
                      "googleapis.cn", "services.googleapis.cn",
                      "unlisted-sift-probe-73921.com",
                      "cm.steampowered.com", "steamcontent.com", "steamserver.net",
                      "sunrisecontent.akamaized.net")
    gfwlist_proxy = ("www.google.com", "www.google.cn", "play.googleapis.com", "github.com",
                     "chatgpt.com", "openai.com", "www.youtube.com", "x.com", "discord.com",
                     "149.154.167.50", "store.steampowered.com", "steamcommunity.com", "web.telegram.org",
                     "toncenter.com",
                     "abematv.akamaized.net", "assetshuluimcom-a.akamaihd.net",
                     "avodmp4s3ww-a.akamaihd.net", "hboasia1-i.akamaihd.net",
                     "blzddist1-a.akamaihd.net")
    full_groups = (
        ("localhost", "DIRECT"),
        ("www.baidu.com", "全球直连"),
        ("www.qq.com", "全球直连"),
        ("www.taobao.com", "全球直连"),
        ("www.bilibili.com", "全球直连"),
        *((d, "全球直连") for d in cn_major_sites),
        *((d, "漏网之鱼") for d in overseas_cn_brand_sites),
        ("223.5.5.5", "全球直连"),
        ("apps.apple.com", "全球直连"),
        ("www.apple.com", "全球直连"),
        ("www.microsoft.com", "节点选择"),
        ("download.windowsupdate.com", "全球直连"),
        ("cmp1-hkg1.steamserver.net", "全球直连"),
        ("45.121.184.5", "全球直连"),
        ("198.41.192.1", "全球直连"),
        ("googleapis.cn", "节点选择"),
        ("www.google.com", "节点选择"),
        ("services.googleapis.cn", "节点选择"),
        ("xn--ngstr-lra8j.com", "节点选择"),
        ("gstatic.cn", "全球直连"),
        ("www.google.cn", "节点选择"),
        ("dl.google.com", "节点选择"),
        ("update.googleapis.com", "节点选择"),
        ("fonts.googleapis.com", "节点选择"),
        ("fonts.gstatic.com", "节点选择"),
        ("connectivitycheck.gstatic.com", "节点选择"),
        ("mtalk.google.com", "节点选择"),
        ("redirector.gvt1.com", "节点选择"),
        ("www.youtube.com", "流媒体"),
        ("iq.com", "全球直连"),
        *((d, "AI") for d in whitelist_ai),
        ("github.com", "节点选择"),
        ("web.telegram.org", "Telegram"),
        ("toncenter.com", "Telegram"),
        ("149.154.167.50", "Telegram"),
        ("icloud.com", "节点选择"),
        ("office.com", "节点选择"),
        ("x.com", "节点选择"),
        ("discord.com", "节点选择"),
        ("8.8.8.8", "漏网之鱼"),
        ("unlisted-sift-probe-73921.com", "漏网之鱼"),
        ("adobe.com", "全球直连"),
        ("pool.ntp.org", "全球直连"),
        ("cn.pool.ntp.org", "全球直连"),
        ("msftconnecttest.com", "全球直连"),
        ("msftncsi.com", "全球直连"),
        ("steamcdn-a.akamaihd.net", "全球直连"),
        ("cm.steampowered.com", "全球直连"),
        ("abematv.akamaized.net", "全球直连"),
        ("assetshuluimcom-a.akamaihd.net", "全球直连"),
        ("avodmp4s3ww-a.akamaihd.net", "全球直连"),
        ("hboasia1-i.akamaihd.net", "全球直连"),
        ("blzddist1-a.akamaihd.net", "全球直连"),
        ("sunrisecontent.akamaized.net", "全球直连"),
    )
    return ([("router.lan", [WHITELIST, FULL, GFWLIST], {"DIRECT"}, "FAIL"),
             ("metacubex.github.io", [FULL, GFWLIST], {"DIRECT"}, "FAIL"),
             (STEAM_CN_HOST, [WHITELIST, GFWLIST], {"DIRECT"}, "FAIL"),
             (STEAM_CN_HOST, [FULL], {"全球直连"}, "FAIL"),
             ("ton.org", [WHITELIST, GFWLIST], {"节点选择"}, "FAIL"),
             ("ton.org", [FULL], {"Telegram"}, "FAIL")]
            + [(d, [WHITELIST, FULL, GFWLIST], {"节点选择"}, "FAIL")
               for d in ("stun.l.google.com", "probe.stun.l.google.com")]
            + [(d, [WHITELIST], {"节点选择"}, "FAIL") for d, _ in FULL_REAL_IP_SERVICES]
            + [(d, [GFWLIST], {"DIRECT"}, "FAIL") for d, _ in FULL_REAL_IP_SERVICES]
            + [(d, [WHITELIST], {"DIRECT"}, "FAIL") for d in (*whitelist_direct, *CUSTOM_DIRECT_OVERLAPS)]
            + [(d, [WHITELIST], {"节点选择"}, "FAIL") for d in whitelist_proxy]
            + [(d, [WHITELIST], {"节点选择"}, "FAIL") for d in whitelist_ai]
            + [(d, [GFWLIST], {"DIRECT"}, "FAIL") for d in gfwlist_direct]
            + [(d, [GFWLIST], {"节点选择"}, "FAIL") for d in gfwlist_proxy]
            + [(d, [FULL], {policy}, "FAIL") for d, policy in full_groups]
            + [(d, [FULL], {"全球直连"}, "FAIL") for d in CUSTOM_DIRECT_OVERLAPS]
            + [(d, [FULL], {policy}, "FAIL") for d, policy in FULL_CN_OVERLAPS + FULL_REAL_IP_SERVICES])


def default_dns_expectations() -> Sequence[DnsExpectation]:
    """Fake-IP and nameserver-policy contract for representative domains."""
    all_templates = [WHITELIST, FULL, GFWLIST]
    domestic_domains = (
        "www.baidu.com",
        "www.qq.com",
        "www.taobao.com",
        "www.bilibili.com",
        "www.jd.com",
        "www.163.com",
        "www.xiaomi.com",
        "www.huawei.com",
        "www.weibo.com",
        "www.xiaohongshu.com",
        "www.iqiyi.com",
        "www.ctrip.com",
        "www.didichuxing.com",
        "www.cmbchina.com",
        "www.volcengine.com",
        "feishucdn.com",
        "apps.apple.com",
        "download.windowsupdate.com",
        "gstatic.cn",
    )
    overseas_domains = (
        "dl.google.com",
        "update.googleapis.com",
        "fonts.googleapis.com",
        "fonts.gstatic.com",
        "connectivitycheck.gstatic.com",
        "mtalk.google.com",
        "www.google.cn",
        "googleapis.cn",
        "chatgpt.com",
        "web.telegram.org",
        "www.youtube.com",
        "intltencentcos.com",
        "ae-rus.net",
    )
    gfw_domestic = ("www.baidu.com", "www.jd.com", "intltencentcos.com", "ae-rus.net")
    gfw_overseas = ("www.google.com", "www.google.cn", "web.telegram.org", "chatgpt.com")
    return (
        [(d, all_templates, "real-ip", "*domestic-dns", "FAIL")
         for d in ("router.lan", "metacubex.github.io", STEAM_CN_HOST)]
        + [("ton.org", all_templates, "fake-ip", "*overseas-dns", "FAIL"),
         ("stun.l.google.com", all_templates, "real-ip", "*overseas-dns", "FAIL"),
         ("probe.stun.l.google.com", all_templates, "fake-ip", "*overseas-dns", "FAIL")]
        + [(d, all_templates, "fake-ip", "*overseas-dns", "FAIL")
           for d in ("claude.ai", "gemini.google.com", "www.netflix.com")]
        + [(d, [WHITELIST, FULL], "real-ip", "*domestic-dns", "FAIL") for d in (*domestic_domains, *CUSTOM_DIRECT_OVERLAPS)]
        + [(d, [FULL], "fake-ip", "*overseas-dns", "FAIL") for d, _ in FULL_CN_OVERLAPS]
        + [(d, [WHITELIST, FULL], "real-ip", "*overseas-dns", "FAIL") for d, _ in FULL_REAL_IP_SERVICES]
        + [(d, [GFWLIST], "real-ip", "*domestic-dns", "FAIL") for d, _ in FULL_REAL_IP_SERVICES]
        + [(d, [WHITELIST, FULL], "fake-ip", "*overseas-dns", "FAIL") for d in overseas_domains]
        + [(d, [GFWLIST], "real-ip", "*domestic-dns", "FAIL") for d in gfw_domestic]
        + [(d, [GFWLIST], "fake-ip", "*overseas-dns", "FAIL") for d in gfw_overseas]
    )


def update_all_caches(cache_dir: Path, labels: Sequence[str]) -> bool:
    """Refresh rule caches once for all selected templates (URL-deduped, parallel)."""
    templates = [str(REPO_ROOT / TEMPLATES[label]) for label in labels]
    if not templates:
        return True
    proc = subprocess.run(
        [
            sys.executable,
            str(UPDATE_CACHE),
            *templates,
            "--cache-dir",
            str(cache_dir),
        ],
        cwd=str(REPO_ROOT),
        env=utf8_python_env(),
    )
    if proc.returncode != 0:
        print(
            f"  [FAIL] update_cache exited {proc.returncode} for {len(templates)} template(s)",
            file=sys.stderr,
        )
        return False
    return True


def run_matrix(
    engine: er.RouteEngine,
    labels: Sequence[str],
    domains: Sequence[str],
) -> Dict[str, Dict[str, Dict[str, Optional[str]]]]:
    """Evaluate every domain/template cell in-process with shared indexes."""
    results: Dict[str, Dict[str, Dict[str, Optional[str]]]] = {}
    template_paths = {label: (REPO_ROOT / TEMPLATES[label]) for label in labels}

    # Warm templates and domain provider indexes once so lookups stay O(suffixes).
    for path in template_paths.values():
        template = engine.load_template(path)
        for provider in template.providers.values():
            if provider.behavior.lower() == "ipcidr":
                continue
            provider_file = er.resolve_provider_file(provider, engine.cache_dir)
            if provider_file is not None:
                engine.domain_index_for(provider_file)

    for domain in domains:
        row: Dict[str, Dict[str, Optional[str]]] = {}
        for label in labels:
            row[label] = engine.diagnose(template_paths[label], domain)
        results[domain] = row
    return results


def run_expectations(
    results: Dict[str, Dict[str, Dict[str, Optional[str]]]],
    expectations: Sequence[Expectation],
) -> Tuple[int, int]:
    fails = 0
    warns = 0
    print()
    print("=" * 130)
    print("ASSERTIONS")
    print("-" * 130)
    for domain, labs, allowed, level in expectations:
        if domain not in results:
            continue
        for lab in labs:
            if lab not in results[domain]:
                continue
            pol = results[domain][lab].get("policy")
            if pol not in allowed:
                tag = level
                if level == "FAIL":
                    fails += 1
                else:
                    warns += 1
                print(f"  [{tag}] {domain} @ {lab}: got {pol!r}, want {sorted(allowed)}")
                detail = results[domain][lab]
                if detail.get("rule"):
                    print(f"         rule={detail.get('rule')}")
            else:
                print(f"  [OK] {domain} @ {lab}: {pol}")
    return fails, warns


def run_dns_expectations(
    engine: er.RouteEngine,
    labels: Sequence[str],
    domains: Sequence[str],
    expectations: Sequence[DnsExpectation],
) -> Tuple[int, int]:
    fails = 0
    warns = 0
    domain_set = set(domains)
    label_set = set(labels)
    template_paths = {label: (REPO_ROOT / TEMPLATES[label]) for label in labels}

    print()
    print("=" * 130)
    print("DNS ASSERTIONS")
    print("-" * 130)
    for domain, labs, want_fake_ip, want_ns, level in expectations:
        if domain not in domain_set:
            continue
        for lab in labs:
            if lab not in label_set:
                continue
            detail = engine.diagnose_dns(template_paths[lab], domain)
            got_fake_ip = detail.get("fake_ip")
            got_ns = detail.get("nameserver")
            if got_fake_ip != want_fake_ip or got_ns != want_ns:
                if level == "FAIL":
                    fails += 1
                else:
                    warns += 1
                print(
                    f"  [{level}] {domain} @ {lab}: "
                    f"got ({got_fake_ip!r}, {got_ns!r}), want ({want_fake_ip!r}, {want_ns!r})"
                )
            else:
                print(f"  [OK] {domain} @ {lab}: {got_fake_ip}, {got_ns}")
    return fails, warns


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=DEFAULT_CACHE,
        help="Route-debug cache directory",
    )
    parser.add_argument(
        "--update-cache",
        action="store_true",
        help="Run update_cache.py for selected templates before testing",
    )
    parser.add_argument(
        "--domain",
        action="append",
        dest="domains",
        help="Probe domain (repeatable). Default: built-in regression set",
    )
    parser.add_argument(
        "--no-assert",
        action="store_true",
        help="Only print the matrix; do not evaluate expectations",
    )
    parser.add_argument(
        "--templates",
        nargs="*",
        choices=list(TEMPLATES.keys()),
        help="Subset of template labels (default: every Sift template)",
    )
    args = parser.parse_args()

    cache_dir = args.cache_dir
    if not cache_dir.is_absolute():
        cache_dir = REPO_ROOT / cache_dir

    labels = args.templates or list(TEMPLATES.keys())
    domains = args.domains or list(DEFAULT_DOMAINS)

    if args.update_cache and not update_all_caches(cache_dir, labels):
        print("FAIL")
        return 1

    engine = er.RouteEngine(cache_dir)
    results = run_matrix(engine, labels, domains)

    print("=" * 130)
    print(f"{'domain':<28}" + "".join(f"{lab:<10}" for lab in labels))
    print("-" * 130)
    for domain in domains:
        cells = []
        for lab in labels:
            pol = results[domain][lab].get("policy") or "?"
            cells.append(f"{SHORT.get(pol, (pol or '?')[:8]):<10}")
        print(f"{domain:<28}" + "".join(cells))

    if args.no_assert:
        return 0

    expectations = default_expectations()
    fails, warns = run_expectations(results, expectations)
    dns_fails, dns_warns = run_dns_expectations(
        engine, labels, domains, default_dns_expectations()
    )
    fails += dns_fails
    warns += dns_warns

    print()
    print("=" * 130)
    print(f"SUMMARY: {fails} FAIL, {warns} WARN")
    print("Notes:")
    print("  - Domain-only diagnosis; pure IP providers skipped for domain probes.")
    print("  - Sift and Sift-Full use upstream Custom Direct and Steam CDN domain sets. CN Apple/Microsoft/games go direct.")
    print("  - Sift proxies unmatched traffic. Sift-Full sends unmatched traffic to 漏网之鱼.")
    print("  - Sift-GFW proxies gfw and Telegram domains and telegramip addresses, with a direct fallback.")
    print("  - Steam download path: cm.steampowered.com / steamserver.net pick the region, steamcontent.com carries the payload.")
    print("  - In-process RouteEngine reuses provider indexes across all probes.")
    if fails:
        print("FAIL")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
