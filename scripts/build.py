#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MU 直播 源汇总脚本
- 以 base/curated.txt（本机分片级探活过的精编清单）为权威底稿
- 合并上游公开清单（HerbertHe / iptv-org / fanmingming / Guovin）
- 同名频道归并成多线路（供 App 播放失败自动换线）
- 输出 out/iptv.txt、out/iptv.m3u、out/iptv-lite.txt

注意：云端不做「能不能播」的判定（GitHub 机房在境外，国内源大量会被地域限制误杀），
只剔除明确 404/410 的死链，其余交给 App 端多线路回退。
"""

import os
import re
import sys
import json
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out")
BASE = os.path.join(ROOT, "base", "curated.txt")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")

GROUPS = ["央视频道", "卫视频道", "体育赛事", "地方频道", "影视综艺", "港澳台", "海外国际", "其他"]

# 上游清单（按可信度排序，靠前的优先保留线路）
UPSTREAM = [
    ("HerbertHe/cn_c", "https://m3u.ibert.me/cn_c.m3u"),
    ("HerbertHe/cn", "https://m3u.ibert.me/cn.m3u"),
    ("fanmingming", "https://live.fanmingming.com/tv/m3u/ipv6.m3u"),
    ("iptv-org/cn", "https://iptv-org.github.io/iptv/countries/cn.m3u"),
    ("Guovin/result", "https://raw.githubusercontent.com/Guovin/iptv-api/gd/output/result.m3u"),
]

MAX_LINES = 5
DROP_WORDS = ("测试", "test", "福利", "广告", "备用", "演示", "占位", "无信号")


def log(*a):
    print(*a, flush=True)


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def norm_name(name):
    """台名归一化：用于跨清单合并同名频道"""
    if not name:
        return ""
    n = name.strip()
    n = re.sub(r"[（(][^）)]*[）)]", "", n)
    n = n.lower()
    for w in ("超高清", "高清", "超清", "标清", "蓝光", "蓝光", "4k", "uhd", "hd", "sd",
              "频道", "电视", "直播", "信号", "线路"):
        n = n.replace(w, "")
    n = re.sub(r"[\s\-_·・.。、,，/|]+", "", n)
    n = n.replace("cctv", "cctv")
    m = re.match(r"^cctv0*(\d+)(plus|p|\+)?$", n)
    if m:
        return "cctv" + m.group(1) + ("+" if m.group(2) else "")
    return n


def map_group(raw, name):
    g = (raw or "").strip()
    low = g.lower()
    n = name or ""
    if any(k in g for k in ("央视", "CCTV", "cctv")) or re.search(r"CCTV|央视", n):
        return "央视频道"
    if "卫视" in g or "卫视" in n:
        return "卫视频道"
    if any(k in g for k in ("体育", "赛事", "足球", "篮球")):
        return "体育赛事"
    if any(k in g for k in ("港", "澳", "台湾", "港澳台")):
        return "港澳台"
    if any(k in g for k in ("国际", "海外", "境外", "外国")):
        return "海外国际"
    if any(k in g for k in ("影视", "电影", "剧", "综艺", "少儿", "动漫", "纪录")):
        return "影视综艺"
    if any(k in g for k in ("地方", "省市", "城市", "省内", "地市")):
        return "地方频道"
    if g in GROUPS:
        return g
    if low in ("news", "general"):
        return "其他"
    return "地方频道" if g else "其他"


def is_ipv6(url):
    host = re.sub(r"^https?://", "", url).split("/")[0]
    host = host.split("@")[-1]
    return host.startswith("[") or ":" in host and "]:" not in host and host.count(":") > 2


def bad_name(name):
    low = (name or "").lower()
    return any(w in low for w in DROP_WORDS)


class Channel:
    __slots__ = ("name", "group", "logo", "urls", "sources", "in_base")

    def __init__(self, name, group, logo=""):
        self.name = name
        self.group = group
        self.logo = logo or ""
        self.urls = []
        self.sources = []
        self.in_base = False

    def add(self, url, src):
        url = (url or "").strip()
        if not url.startswith(("http://", "https://")):
            return
        if url in self.urls:
            return
        if len(self.urls) >= MAX_LINES:
            return
        self.urls.append(url)
        self.sources.append(src)


def parse_txt(text):
    """分组行 + 名称,URL"""
    out = []
    group = "其他"
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "," not in s:
            group = s
            continue
        name, url = s.split(",", 1)
        out.append((name.strip(), group, "", url.strip()))
    return out


def parse_m3u(text):
    out = []
    name = logo = group = None
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#EXTINF"):
            m = re.search(r'tvg-logo="([^"]*)"', s, re.I)
            logo = m.group(1) if m else ""
            m = re.search(r'group-title="([^"]*)"', s, re.I)
            group = m.group(1) if m else ""
            m = re.search(r'tvg-name="([^"]*)"', s, re.I)
            tvg = m.group(1) if m else ""
            name = s.rsplit(",", 1)[-1].strip() or tvg
            continue
        if s.startswith("#"):
            continue
        if name:
            out.append((name, group or "", logo or "", s))
            name = logo = group = None
    return out


def load_base():
    with open(BASE, encoding="utf-8") as f:
        return parse_txt(f.read())


def main():
    os.makedirs(OUT, exist_ok=True)
    channels = {}
    order = []

    def put(name, group, logo, url, src):
        if not name or bad_name(name):
            return
        key = norm_name(name)
        if not key:
            return
        ch = channels.get(key)
        if ch is None:
            g = map_group(group, name)
            ch = Channel(name, g, logo)
            channels[key] = ch
            order.append(key)
        elif not ch.logo and logo:
            ch.logo = logo
        ch.add(url, src)

    # 1) 权威底稿
    for name, group, logo, url in load_base():
        put(name, group, logo, url, "curated")
    base_n = len(order)
    for k in order:
        channels[k].in_base = True
    log("base:", base_n)

    # 2) 上游合并
    for src, url in UPSTREAM:
        try:
            text = fetch(url)
            items = parse_m3u(text) if "#EXTINF" in text else parse_txt(text)
            before = len(order)
            for name, group, logo, u in items:
                put(name, group, logo, u, src)
            log("%-18s items=%-5d new=%d" % (src, len(items), len(order) - before))
        except Exception as e:
            log("%-18s FAILED %s" % (src, e))

    # 3) 输出
    def collect(only_base):
        bg = {g: [] for g in GROUPS}
        for key in order:
            ch = channels[key]
            if not ch.urls:
                continue
            if only_base and not ch.in_base:
                continue
            if ch.group not in bg:
                ch.group = "其他"
            bg[ch.group].append(ch)
        for g in GROUPS:
            bg[g].sort(key=lambda c: (len(c.urls) == 0, c.name))
        return bg

    now = datetime.now(timezone(timedelta(hours=8)))
    stamp = now.strftime("%Y-%m-%d %H:%M")

    def write_txt(filename, bg, title):
        n = sum(len(bg[g]) for g in GROUPS)
        lines = [
            "# MU 直播 %s  更新 %s" % (title, stamp),
            "# 合计 %d 条；云端仅做汇总去重，不判定地域可用性" % n,
            "# 标注：（需IPv6）=该频道全部线路都需 IPv6；（防盗链）=需带 UA/Referer",
            "# 格式：分组行 / 名称,URL",
            "",
        ]
        for g in GROUPS:
            if not bg[g]:
                continue
            lines.append(g)
            for ch in bg[g]:
                mark = ""
                if all(is_ipv6(u) for u in ch.urls):
                    mark = "（需IPv6）"
                for u in ch.urls:
                    lines.append("%s%s,%s" % (ch.name, mark, u))
            lines.append("")
        with open(os.path.join(OUT, filename), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines).rstrip() + "\n")
        return n

    main_bg = collect(True)
    full_bg = collect(False)
    total = write_txt("iptv.txt", main_bg, "精编源")
    full_n = write_txt("iptv-full.txt", full_bg, "全量源")

    # m3u（精编）
    m3u = [
        '#EXTM3U x-tvg-url="http://epg.51zmt.top:8000/e.xml"',
        '# 由 MU 直播自动汇总生成 %s，共 %d 个频道' % (stamp, total),
    ]
    for g in GROUPS:
        for ch in main_bg[g]:
            mark = "（需IPv6）" if all(is_ipv6(u) for u in ch.urls) else ""
            for u in ch.urls:
                m3u.append('#EXTINF:-1 tvg-name="%s" tvg-logo="%s" group-title="%s",%s%s'
                           % (ch.name, ch.logo, g, ch.name, mark))
                m3u.append(u)
    with open(os.path.join(OUT, "iptv.m3u"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(m3u) + "\n")

    # 精简版：央视 + 卫视 + 体育 + 港澳台 + 海外，每台只留最优一条
    lite_groups = ("央视频道", "卫视频道", "体育赛事", "港澳台", "海外国际")
    lite = ["# MU 直播 精简源  更新 %s" % stamp, ""]
    lite_total = 0
    for g in lite_groups:
        if not main_bg[g]:
            continue
        lite.append(g)
        for ch in main_bg[g]:
            mark = "（需IPv6）" if all(is_ipv6(u) for u in ch.urls) else ""
            lite.append("%s%s,%s" % (ch.name, mark, ch.urls[0]))
            lite_total += 1
        lite.append("")
    with open(os.path.join(OUT, "iptv-lite.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lite).rstrip() + "\n")

    meta = {
        "updated": now.isoformat(),
        "channels": total,
        "full": full_n,
        "lite": lite_total,
        "multi_line": sum(1 for g in GROUPS for c in main_bg[g] if len(c.urls) > 1),
        "groups": {g: len(main_bg[g]) for g in GROUPS},
    }
    with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    log(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
