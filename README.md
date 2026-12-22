# MU 直播 · 源汇总仓库

给 **MU 直播**（com.doubao.mulivetv）用的自动更新直播源。每天 03:20（北京时间）由 GitHub Actions 跑一次，把精编底稿和几个公开清单合并去重，输出 App 可直接订阅的 txt / m3u。

## 订阅地址

App 设置页「订阅地址」填任意一个：

| 用途 | 地址 |
|---|---|
| 全量（推荐，走 jsDelivr CDN） | `https://testingcf.jsdelivr.net/gh/nidetaiyang5777/mulive@main/out/iptv.txt` |
| 全量（GitHub 原始） | `https://raw.githubusercontent.com/nidetaiyang5777/mulive/main/out/iptv.txt` |
| 精简（央视+卫视+体育+港澳台+海外） | `https://cdn.jsdelivr.net/gh/nidetaiyang5777/mulive@main/out/iptv-lite.txt` |
| 标准 m3u（给别的播放器用） | `https://cdn.jsdelivr.net/gh/nidetaiyang5777/mulive@main/out/iptv.m3u` |
| 当前统计 | `https://cdn.jsdelivr.net/gh/nidetaiyang5777/mulive@main/out/meta.json` |

## 它做了什么

1. `base/curated.txt` 是本机做过**分片级深度探活**的精编底稿（manifest → variant → 末尾分片全部可取），权威优先。
2. 合并上游：HerbertHe `cn_c` / `cn`、fanmingming、iptv-org、Guovin，同名频道归并成多线路（最多 5 条），供 App 播放失败自动换线。
3. 输出 `out/`：`iptv.txt`、`iptv.m3u`、`iptv-lite.txt`、`meta.json`。

## 为什么云端不判「能不能播」

GitHub 机房在境外，国内源大量会被地域限制/运营商策略误判为死链（同一批 URL 在国内实测是活的）。所以在云端只做汇总去重，明确 404/410 才丢；可用性交给 App 端多线路回退解决。真正需要重扫时，在本地跑一次再更新 `base/curated.txt`。

## 手动触发

仓库 Actions → update-sources → Run workflow。

