# Changelog

> 最后校对：2026-12-20，对应版本 v2.4.16（`package.json:4`）。

本文件记录 HanCast 的版本历史。口径说明：

- **一个版本一笔发布提交**，提交信息自带该轮的完整契约说明；版本号与 tag 同名（`v2.3.6` ↔ 提交里的 `（v2.3.6）`）。
- 版本号唯一来源是 **`package.json` 的 `version`**（`scripts/sync-version.cjs:4,17`），`npm run version:set <x.y.z>` 把它刷进 7 处契约点：`src-tauri/tauri.conf.json`、`src-tauri/Cargo.toml`、`src-tauri/Cargo.lock`（本地包那条，v2.3.8 起收进来——此前每版都靠人肉补）、`hancast-backend/pyproject.toml`、`hancast_sidecar/utils/config.py:39`、`src/api/commands.ts`（mock）、`src/stores/settings.ts`。`scripts/check-version.cjs` 自称以 `tauri.conf.json` 为源（口径相反），但全仓无人调用，是未接线的孤儿脚本——判定以 `sync-version.cjs` 为准。详见 [docs/构建与发布.md](docs/构建与发布.md) §1。
- 下表「提交」列即 `git tag <版本>` 指向的提交；细节以 `git show <提交>` 为准，本文只留用户可感知的变化。
- 新加版本时**同一次提交**里补这里，并按 [docs/README.md](docs/README.md) §4 的约定同步对应文档。

---

## v2.4.16 — 2026-12-20（吸收上游 v2.1.8 + DLNA 入站修复 + Windows CI 解压修复）

### 用户可感知变化

- **DLNA 入站渲染端状态应答补全**（`a69f57d`）：SetAVTransportURI 后补齐
  `CurrentTransportActions`、`PlayMedium=NETWORK`、`NumberOfTracks/CurrentTrack` 与
  时长/进度字段；投屏后 2 秒内的控制点探测动作（Get*）进 INFO 日志，便于现场定位。
- **DLNA Stop 竞态防抖**（`d4bba8c`）：忽略同一控制点 `SetAVTransportURI` 后 0.5 秒内
  紧随到达的 `Stop`（部分手机控制点会先发 Stop 清理旧会话，调度竞态导致 Stop 落在 Set
  之后，刚 loadfile 就被停掉并无限重试）；超过窗口或其它控制点的 Stop 仍正常生效。
- **吸收上游 `lanzeweie/HanCast` v2.1.8**（`588709e`）：合入 B 站「哔哩必连」（NVA）接收、
  MPV 全屏/换内容处理等上游更新，并保留本仓既有功能。
- **修复 Windows CI 构建**（`79873e7`）：Windows Git Bash 无 `unzip`，改用项目 uv 里的
  Python `zipfile` 解压 mpv 包。

### 发布记录

- **tag `v2.4.16` → 提交 `b74fa7a`**；CI run **`50603997207`**：`Resolve version` ✓、
  `macos-arm64` ✓、`windows-x64` ✓、`linux-x64` ✓、`Publish GitHub Release` ✓。
  Release 已 publish（`2026-12-20T09:14:21Z`，`draft: false`），**10 项资产**：
  6 个安装包 + 4 个规则包 zip。
- **产物 sha256**（GitHub Release 声明值）：
  - `HanCast_2.4.16_aarch64.dmg` 85,967,638 B / `393689c8f18fe8fcaf75cc20ecf09ce37035d693490ce7564607631eb0799fc6`
  - `HanCast_2.4.16_x64-setup.exe` 69,149,733 B / `2ab2398cfda42447987d96a7993fea9a4c7dff85a5fc94ad7ac69f2624dd7a7d`
  - `HanCast_2.4.16_amd64.deb` 55,355,004 B / `a233816c8350d1d3504ac7293dada4c65ec859dc6babbca233ca2b70f91a2b55`
  - `HanCast-2.4.16-1.x86_64.rpm` 55,363,348 B / `d80c50990872c2dc8c93620eca5de8d1286744d7756c2e7909c5db502e978e52`
  - `HanCast_2.4.16_amd64.AppImage` 203,377,144 B / `b996dc4d897695aae8d39694fcda905c760839944db11a3a961fe28c2c7318cd`
  - `hancast-2.4.16-1-x86_64.pkg.tar.zst` 52,120,427 B / `93876fea45d8aae867a6a3930ac5d56fd631a27d5bec7e56ac67847b33bef87b`
- **未做**：Windows / macOS 真机装包与三平台真机功能回归；本轮 CI 全平台构建与发布成功。

## v2.4.15 — 2026-11-15（= v2.4.14 全部缺陷修复 + 启动不再依赖反向 DNS）

**内容等于 v2.4.14**（见下一节 A–E，此处不重复），多出来的只有一件：两个内置 HTTP
服务器（DLNA 描述服务、媒体服务）绑定端口时不再调用 `socket.getfqdn()` 做反向 DNS。

### 为什么要多发一版

v2.4.14 的 tag 推上去后，`macos-arm64` 作业红在 sidecar 冒烟测试：进程 20 秒内没有
打印 `DLNA server started`，被超时脚本 SIGTERM 掉；同一次 run 的 `windows-x64` 与
`linux-x64` 全绿（Linux 的 deb 冒烟还要真喂 `get_settings`），说明不是新代码的确定性
缺陷，而是 macOS runner 上反向 DNS 卡住。

根因在标准库：`HTTPServer.server_bind` 绑定后会 `socket.getfqdn(host)`。macOS 上
mDNSResponder/DNS 慢、断网或 VPN 刚起时，这一步能阻塞几十秒；sidecar 是**同步**启动
的，真机上同样会表现为「点了图标停在启动」，CI 只是把 20 秒判据摆在明面上。这不是
本轮新增的代码，但既然它拦住了发布，就该一起修掉。

修法：两个服务器都覆写 `server_bind()`，只做 `TCPServer.server_bind()`，然后直接把
`server_name` / `server_port` 写成绑定到的地址与端口。UPnP 的 SERVER 头由
`build_server_info()` 生成，不读 `server_name`，跳过反查没有任何副作用。回归
`tests/test_http_bind_no_dns.py`：把 `socket.getfqdn` 换成一调用就抛（负向对照：旧代码
两例都红，新代码两例都绿）。

### 发布记录

- **tag `v2.4.15` → 提交 `164a418`**；CI run **`43731828732`**：`Resolve version` 11s →
  `macos-arm64` 17m25s ✓ / `windows-x64` 14m44s ✓ / `linux-x64` 18m21s ✓ →
  `Publish GitHub Release` 22s ✓。Release 已 publish（`2026-11-15T16:06:12Z`，
  `draft: false`、`prerelease: false`），**10 项资产**：6 个安装包 + 4 个规则包 zip。
  同一次修复让 v2.4.14 上红掉的 `macos-arm64` 冒烟测试转绿（`Fix macOS sidecar
  resource layout`），根因确认为反向 DNS。
- **产物 sha256**（GitHub 声明的 digest；本地下载后逐字节核对，两台机器都对上）：
  - `HanCast_2.4.15_aarch64.dmg` 85,530,332 B / `bcdc45f97027d2539880d72b12990ba14f8872216d96321f22329ba7286ab0f9`
  - `HanCast_2.4.15_x64-setup.exe` 68,938,577 B / `eca6867007c2fbefceb0e97efed1c062b9d0603a338828939ffdd37f3fbdad45`
  - `HanCast_2.4.15_amd64.deb` 56,204,962 B / `6e989bb3b351234640d769e5c0092814c9183c9ca670726c8eceaef5d4991879`
  - `HanCast-2.4.15-1.x86_64.rpm` 56,209,447 B / `a6ed397395feb54861d9e7c6a77254fafe6355a801775d34595480960f49a219`
  - `HanCast_2.4.15_amd64.AppImage` 204,237,304 B / `6f892795c40f3d880e095028b7bf335ad7b094a83d9ba754ebd4bc2c4d6669b3`
  - `hancast-2.4.15-1-x86_64.pkg.tar.zst` 53,043,100 B / `68292e9a2c0d770727542444381e003c34a236029eedee6bc654127c7827628f`
- **macOS 本机**：`tools/install-macos-artifact.sh 2.4.15 <dmg>` 装好（旧 2.4.13 移到
  `/tmp/HanCast_pre_2413_001341.app`），`CFBundleShortVersionString=2.4.15`；包内
  sidecar 喂 `get_settings` 回 `version: "2.4.15"`；已重新启动。
  装前遇到一件旧版遗留：2.4.13 的 sidecar **孤儿进程已跑 5 天**（`PPID 1`，占着
  8080/8899；`SIGTERM` 后卡在 `ssdp._do_byebye()` 的 `sendto` 里不退），只能 SIGKILL
  腾端口——正是本轮修的退出清理问题在现场的残留。装完顺手清掉 60+ 个旧 hancast
  mpv 孤儿进程。
- **Linux（CachyOS / Hyprland，`192.168.1.68`）**：pkg 走 LAN scp，远端 `sha256sum`
  与 release digest 一致；旧 2.4.13 先 `SIGTERM` 干净退出（GUI 与 sidecar 都退、
  8080/8899 释放），`sudo pacman -U --noconfirm` → `hancast 2.4.15-1`；
  `/usr/lib/HanCast/hancast-sidecar` 喂 `get_settings` 回 `version: "2.4.15"`；
  用会话 env（Hyprland `WAYLAND_DISPLAY=wayland-1` + `DBUS_SESSION_BUS_ADDRESS`）
  重新启动，GUI 与 sidecar 均在跑。
- **未做**：Windows 真机装包、三平台真机投屏回归；本轮只证明「装上的就是 2.4.15、
  sidecar 协议可用」，不等于功能验收（判据清单见 docs/构建与发布.md §6）。

## v2.4.14 — 未公开（tag 有、Release 无；内容随 v2.4.15 发布。本轮：全仓缺陷修复 40 项）

**这一版没有新功能。** 在 v2.4.13 上做了一轮全仓缺陷审计（三层逐文件审读 + 并发/生命周期推演
+ 静态分析 + 跑既有闸门），修掉 40 项现有测试与闸门覆盖不到的缺陷。用户可感知的典型症状
（这一版之后都应消失）：

- Windows 上打开屏幕投屏，面板拿不到任何屏幕/窗口/音频源；
- 投屏一段时间后，控制点的状态通知突然全部静默（事件线程已死，日志无报错）；
- 退出应用后留下 scrcpy 窗口、FFmpeg 进程或 MPV；
- 对一台设备按过一次「停止」之后，再投同一个文件夹毫无反应，必须先投一个单文件；
- 两台电视同时投屏，停掉其中一台，另一台的进度/seek/时长不再刷新；
- 应用内下载卡在「连接中」，后端其实还在下；
- 网页里能看的视频投到电视黑屏（浏览器 Cookie 一枚都没进解析会话）；
- 多地址规则的第一条是死链时，第二条永远不被尝试；
- 设置里调「单播确认超时」完全不生效。

### A. 平台层

- **Windows 捕获源枚举**：`_list_monitors()` 的 Windows 分支用了未导入的 `wintypes` 和不存在的
  `primary_flag`，而它被 `list_sources()` 无条件调用——Windows 上整条 `list_screen_sources`
  必然 `NameError`。补局部导入、`MONITORINFOF_PRIMARY`，并把枚举初始化包进 try。
  回归：`tests/test_screencast.py::TestWindowsMonitorEnumeration`（用假 `ctypes.windll`
  跑同一条代码路径；换回旧代码当场 `NameError`）。
- **DLNA 事件线程**：重复 `UNSUBSCRIBE` 让 `removed_device_queue` 里同一个 SID 出现两次，
  第二次 `del` 抛 `KeyError`，异常穿出 `event()` 的循环把线程永久打死（`running` 仍是 True，
  `start()` 见 running 直接返回，不会重启）。改 `pop(sid, None)` 并给每轮分发加兜底日志。
  回归：`tests/test_dlna_event_dispatch.py`。
- **订阅地址解析**：旧正则只认数字/点/冒号，`http://phone.local:1234/cb` 解析出空 host；
  没有 `//` 的 CALLBACK 直接 `IndexError` 打断 `do_SUBSCRIBE`。改用 `urlparse`，空 host
  只跳过 NOTIFY 不再逐条抛异常。
- **`mimeType` 为 null**：Rust 的 `start_cast` 是 `Option<String>`，前端不传时 JSON 里是
  **null** 而不是空串；`session.play()` 在 SetAVTransportURI + Play 已经发出去之后才
  `None.startswith` 抛错——电视在放、命令却回失败。命令层与 `play()` 都做规范化。
  回归：`tests/test_tv_url_suffix.py::test_null_mime_type_does_not_break_play`。

### B. Rust 壳层

- **退出清理**：原来只在托盘「退出」菜单里显式 `shutdown()`，且非 Windows 只等 1 秒
  （Windows 3 秒）就 SIGKILL，而 Python 清理镜像/屏幕投屏最长约 7 秒——正在投屏时退出必留
  孤儿进程。现在统一在 `RunEvent::ExitRequested` 收口（托盘、Cmd-Q、系统注销、应用内更新
  都走这里），宽限期 12 秒；应用内更新先等 sidecar 清理完再起安装脚本，避免 NSIS 在进程
  还活着时替换文件。
- **`send_command` 泄漏**：进程不在或写失败时直接 `?` 返回，`pending` 里的 oneshot 留在表里，
  sidecar 一死托盘每秒漏一条。补摘除。
- **导出日志**：`blocking_save_file()` 会占住 async 运行时工作线程直到用户选完文件；改回调 +
  oneshot，命令不再阻塞其它 invoke 与托盘轮询。
- **托盘菜单**：常驻轮询任务里的几处 `unwrap()` 一旦失败就 panic，整个托盘更新循环退出；
  改为 `Result` + stderr 日志，下一轮重试。
- **互斥锁中毒**：窗口尺寸/托盘 URL 这几把锁用 `unwrap()`，一次 panic 会让之后每次 resize、
  每次托盘刷新继续 panic。改为 `unwrap_or_else(|e| e.into_inner())`。
- **窗口配置原子写**：`window_config.json` 直接覆盖写，断电截断后只能回落默认尺寸；改为
  同目录临时文件 + `rename`。

### C. Sidecar

- **浏览器 Cookie 注入**：`inject_cookies()` 只认 `.set`，而默认配置走 curl_cffi，会话的
  jar 是 stdlib `CookieJar`（只有 `set_cookie`）——每枚 Cookie 都被静默丢弃，登录态进不了
  解析会话，代理给电视的分片 403。两种 API 都支持。
  回归：`tests/test_browser_channel.py::test_inject_cookies_into_stdlib_cookiejar`。
- **声明式规则多 output**：`resolve()` 在循环第一轮无条件 return，第一条被验证判死也照样交付。
  改为「明确不可播 → 试下一条，全部试完才报错」，网络故障仍按原样交付（旧语义保留）。
  回归：`tests/test_declarative_rules.py`。
- **JS 运行时并发串号**：`_deadline`/`_session` 在入队前写到 runtime 上，两个解析并发时
  会互相覆盖，`host.fetch` 可能带另一个任务的 Cookie/UA。改为在固定执行线程里赋值、退出清空。
- **遥控器页状态竞态**：aiohttp 线程直接迭代 `device_sessions`，与停止投屏撞上时
  `RuntimeError` 被吞成 `{"session": null}`。改为 `dict()` 原子快照（不抢 `_cast_lock`，
  避免 SOAP 慢调用卡住手机页）。
- **更新清单缓存键**：读用 `version or "latest"`、写用 `v{version}`，带版本号的请求每次都
  重新打 GitHub API（匿名限流 60 次/小时）。统一用 `_api_urls()` 的键。
  回归：`tests/test_update_manager.py::TestReleaseCache`。
- **死参数接线**：`discovery.guard_mx` 登记了很久但 Guard 写死 `SSDP_MX = 1`；现在单播探测的
  socket timeout 与 `MX:` 头都读这个参数（1–8 秒）。
- **临时文件**：手机相册上传成功路径从不删、字幕内封产物 `cleanup_cache()` 全仓零调用——
  单个视频 1–2 GB，长期只增不减。启动时清理超过 24 小时的上传、开机清空字幕缓存。
  回归：`tests/test_remote_control.py::test_启动时清理隔夜上传`。
- **`_probe_url` 泄漏**：历史面板一次三条并发探活，会话与 HEAD 响应都不关。改 `finally` 全关。
- **字幕内封死锁**：ffmpeg 的 stderr 写满管道后阻塞，stdout 永不 EOF，状态永远停在 running；
  stderr 改独立线程排空。
- **插件 zip 软链接拦截**：`attr & 0o170000 == 0o120000` 因优先级实际是 `attr & False`，
  这条检查从来没生效过。加括号。
- **SSDP restart 泄漏**：join 超时后旧线程走「代次已推进」分支直接 return，不关自己的 socket；
  改为关闭本代次持有的 socket 与每接口 socket。

### D. 前端

- **停止后投不了队列**：`castQueueItem` 在 `startCast` 之前按 `userStoppedDevices` 返回 false，
  而标记只在 `startCast` 里清——先有鸡还是先有蛋。自动续播仍被拦，手动投队列/切集/重投历史
  放行。回归：`verify-cast-ui` 新增用例。
- **多设备轮询**：停一台时 `activeDeviceIds.length <= 1` 就 `stopPolling()`，另一台还在播也会
  失去进度轮询。改为只在 0 台时停。
- **队列位置串设备**：停 A 时无条件 `setPlayingId(null)`，B 的「第 n / N」被抹掉、下一集会从
  第一集重新开始。改为仅当没有其它设备仍在队列项上时清。
- **手动切集双跳**：设备的过渡 STOPPED 会被自动续播当成「一集播完」；手动切集也占住
  「换集中」窗口（计时器纳入 unmount 清理）。
- **历史文件夹重投**：`castHistoryEntry` 没处理 `kind === 'queue'`，手机遥控页点一条文件夹
  历史只播一集。现在重新 `loadFolder` 并整队投第一项。
- **遥控器队列顺序不同步**：`watch` 只看 `items.length`，拖动排序不改变长度；改看 id 序列。
- **语言不落盘**：切到 English 重启回中文。`setLocale()` 写 localStorage，启动读回。
- **历史缩略图撑爆配额**：本地视频抽帧的 data URL 单张数百 KB，20 条/设备很快吃满 5 MB，
  之后历史和队列的落盘一起静默失效。持久化时剥掉 `data:` 缩略图，内存里仍显示。
- **确认弹窗硬编码中文**：倒计时「秒」「后自动拒绝」直接写死；补 `guard.secondsSuffix` /
  `guard.autoReject` 中英文案。
- **日志轮询泄漏**：首次刷新途中关面板，`startTail` 仍把 3 秒定时器装回去。
- **面板重复取数**：屏幕投屏/手机镜像面板打开时，入口按钮与面板 watch 各刷一遍（重复枚举
  窗口/音频，回包乱序还会覆盖）。
- **静默失败**：设备设默认/重命名/隐藏是 fire-and-forget；设置保存失败只 `console.error`。
  现在全部 await + 可见错误条/错误提示，并把输入框回退到后端真实值。
- **睡眠定时档位**：重启后按剩余分钟回填（13），不在 15/30/60/90 预设里，下拉框空白；改为
  连用户选的档位一起落盘。
- **队列「全不选」**：持久化的空集合被当成「没存过」而恢复成全选；改为区分 `[]` 与缺失。
- **重复选同一文件**：`<input type=file>` 的 value 没清，第二次 change 不触发；选择后清空。
- **dev mock**：`save_params` 拿「任意参数的默认值」比较、`get_logs` 的 limit 读错位置。

### E. 测试与验证（全部离线）

- Python：**707 passed / 3 subtests**（原 695；新增 `test_declarative_rules.py`、
  `test_dlna_event_dispatch.py`，另在 screencast / tv_url_suffix / browser_channel /
  update_manager / remote_control 里补用例）。
- 前端：`vue-tsc` 干净、`vite build` 成功；`tools/verify-cast-ui.cjs` **35/35**（新增 5 条，
  其中 3 条做过负向对照），playlist-advance 22、locale-keys / device-list-empty /
  section-boundary / remote-entry / media-theme / app-lifecycle 全过。
- Rust：`tools/rust-check.sh`（`cargo check`）通过。
- 其它：`verify-sidecar-utf8-protocol`、`verify-dlna-volume-chain`、`verify-tv-url-suffix`、
  `build-rule-packs.py --check` 全 PASS。
- 文档闸门：`tools/check-doc-freshness.py` 23 份文档 FAIL 0（代码行号整体位移后已重锚），
  `tools/audit-doc-refs.py` 4584 处引用 0 可疑。

### F. 发布记录

- tag `v2.4.14` → 提交 `5e6db69`。CI run **`43729395162`**：`Resolve version` ✓、
  `windows-x64` ✓、`linux-x64` ✓、**`macos-arm64` ✗**（`Fix macOS sidecar resource
  layout` 的冒烟测试 20 秒没等到 `DLNA server started`），`Publish GitHub Release`
  因此 skipped——**这一版没有产出 Release，也没有任何安装包产物**。
- 结论：只留 tag 与本记录，内容随 **v2.4.15** 发布（与 v2.4.12→v2.4.13 同一处理）。

## v2.4.13 — 2026-11-06（本轮实际发布的那一版：v2.4.12 全部内容 + CI runner 标签修复）

**内容等于 v2.4.12**（见下一节的 A/B/C/D/E 五节，此处不重复），多出来的只有一件：
`.github/workflows/build.yml` 的 macOS 矩阵标签从钉死的 `macos-14` 改成 `macos-latest`。

### 为什么要多发一版

v2.4.12 的 tag 推上去 26 秒，`macos-arm64` 作业**0 秒红**：

```
The configuration 'macos-14-arm64-us-default' is not supported
```

原因与代码无关——GitHub 在 **2026-11-02 退役 macOS 14 runner image**
（[changelog](https://github.blog/changelog/2026-10-01-github-actions-macos-14-runner-image-retirement)、
[actions/runner-images#13518](https://github.com/actions/runner-images/issues/13518)），
`macos-14` 从此是不可用配置。macOS 产物没产出 ⇒ release job 的
`Require a complete artifact set before publishing` 不会建 Release ⇒
**tag 公开了、用户什么都拿不到**——与 `v2.3.8` 当年 windows 作业挂掉后的情形同形。

### 处置（三条口径都按仓库既有规矩走，没有临时发明）

1. **不删 tag、不给旧版补一条空 release**。`releases/latest` 给的是「最近一次 publish」而不是版本号最大的那条，补一条说明性 release 会把线上更新检查当场指回旧版（`v2.3.8` 实测踩过，见 v2.4.12 节那条教训）。所以 `v2.4.12` 进 `tools/audit-releases.py` 的 `DECLARED_UNRELEASED`（23→**24** 个），对账时只报 INFO 不报 FAIL。
2. **往前发一版修复**（docs/构建与发布.md §7.1 末段写的正是这条路）：版本号 2.4.12 → **2.4.13**，内容一致，用户拿到的是同一份代码。
3. **标签不再钉 image 版本号**，与 `windows-latest` / `ubuntu-latest` 统一。macOS 的 `latest` 是 **ARM64**，与矩阵里的 `aarch64-apple-darwin` 一致。代价与理由记在 docs/构建与发布.md §4.1。

### 验证方式（别再靠猜标签存不存在）

先在一次性分支 `ci/macos-label-probe` 上加了个最小探针工作流（矩阵 `[macos-latest, macos-15]`，
只跑 `sw_vers` + `uname -m`），push 触发两个都绿，才改主干。踩到的一个工具性事实记在文档里：
**`gh workflow run` 要求该工作流存在于默认分支**，所以探针只能走 push 触发，不能 dispatch；
探针分支与文件跑完即删，主干历史里不留一次性脚本。

### 发布记录（2026-11-06，装端与产物取证做完的都在这里）

- **CI run `42182520558`**：`Resolve version` 5s → `macos-arm64` 11m22s ✓ / `windows-x64` 15m57s ✓ / `linux-x64` 18m34s ✓ → `Publish GitHub Release` 25s ✓。Release 已 publish（08:00:28Z，`draft: false`），**10 项资产**：dmg / setup.exe / deb / rpm / AppImage / `pkg.tar.zst` + 4 个规则包 zip。
- **下载**：GitHub 直连只有 ~1KB/s（8 分钟 460KB，下不完），改走仓库自己的默认镜像 `gh-proxy.com`；**摘要照旧按 GitHub 声明的 sha256 逐字节核**，两台都对上：
  - `HanCast_2.4.13_aarch64.dmg` 85,804,125 B → `50d9721f6d255b78f8ec04450365c9c24ed83785f70f76650d5f584e8612c2ec` ✓
  - `HanCast_2.4.13_x64-setup.exe` 68,917,524 B → `76d00c7fb76a6d94462b548f2413d2ae14897c7c995a71ff09f94ac790012580` ✓
- **macOS 装端**：`tools/install-macos-artifact.sh 2.4.13 <dmg>` → 装好（原 2.4.11 移到 `/tmp/HanCast_pre_2411_161936.app`，`Identifier=com.han.hancast` 没变）。
  `tools/accept-macos-artifact.sh 2.4.13` → **88 PASS / 0 FAIL / 1 SKIP**（唯一 SKIP 是 FFmpeg 下载源线路故障、需导出 `HC_FFMPEG_PROXY` 重跑，与本轮改动无关）。
- **Windows 装端（.68，v2.4.11 → v2.4.13）**：先用遥控器页 `/api/state` 确认**没有在投会话**，再 `Stop-Process` 关掉旧实例，`HanCast_2.4.13_x64-setup.exe /S` **退出码 0、6 秒**，`HanCast.exe` FileVersion 变 2.4.13。
  → 这一条把 v2.4.12 节里「静默装走 `/S` 只是推断、不是实测」变成了实测；但**「应用还开着时被 /S 撞上去」这一支仍未验**（我是先关再装）。
  装完新版没起来：从 ssh（会话 0）`Start-Process` 落不到交互窗口站，进程自己退了；改用一次性计划任务在交互会话里拉起才成功（跑完即删）。
- **产物级取证（修复真进了产物）**：macOS 主二进制里明文嵌着资源名 `assets/index-CQn_mGyI.js`，与本仓库在该 tag 提交上 `npm run build` 产出的同名文件一致（Vite 文件名是内容哈希），而那个 bundle 里既有 `imageDwellSeconds` 也有中文档位文案「图片停」→ 装好的包里带的就是本次改动的代码。Windows 侧资源名不同（`index-CLSJ4cO9.js` 等，runner 的 CRLF 检出会改变产物内容），不能同法对照，只能靠版本号与同源 tag 佐证。
- **发布面对账**：`python3 tools/audit-releases.py` → tag 65 / release 21（已发布 21、draft 0），`releases/latest` = v2.4.13，`v2.4.12` 走 `DECLARED_UNRELEASED`（24 个）只报 INFO，**exit 0**。
  注：这脚本第一次跑撞上 `IncompleteRead`（release 列表 ~390KB 被截断），重试第二次才过——网络毛刺，不是判据问题。

### 数字与文档

- 版本 2.4.12 → **2.4.13**（`npm run version:set`，7 处契约点）；
- `DECLARED_UNRELEASED` 23→**24**；
- docs/构建与发布.md §4.1 矩阵表 + 新增实测教训一段、§5.1 名单数字，AGENTS.md 矩阵表，
  全部校对戳刷到 v2.4.13。

### 没做 / 待办

- **应用内更新弹窗那条按钮路径仍未在产物上点过**（docs/构建与发布.md §6.12 的 #1/#2/#3/#5）：`update_apply` 的三条平台脚本这次是**由我从命令行等价执行的**（Windows 侧直接跑 `setup.exe /S`），不是用户点「退出并安装」走通的那条；「旧版里点检查更新 → 弹窗挑产物 → 下载 → 退出并安装 → 新版自起」这一整条还欠一次真机点击。
- **「程序还开着时被 `/S` 撞上去」未验**：我是先 `Stop-Process` 再装。Tauri NSIS 默认 `oneClick` 下会不会弹「程序正在运行」仍然只是推断。
- **ISSUE-026 的 GUI 端到端没跑成**：想用微信驱动（UIA）在那台 2.4.13 上点「📁 选文件夹」复现整夹投屏，`InvokePattern.Invoke()` 之后系统目录选择框没弹出来（顶层窗口只多出 Tauri 自己的 `com.han.hancast-siw` 隐形窗口）。那台机器上开着用户别的应用（浏览器、文件管理器、Steam），**我没继续硬试**——`SendKeys` 兜底一旦打偏就是骚扰别人的窗口。逻辑层已有 22 条断言 + 两次负向对照，产物层已证明改动进了包，差的正是这一下点击。
- `macos-latest` 会随 GitHub 漂移（Xcode / SDK 版本可能变）。下一次它换 image 时如果构建挂了，先看这里，别先看代码。
- 手机镜像（B 节）**真机未验**：本轮没有 Android 设备可接，adb/scrcpy 全链路只到代码与单测层。


## v2.4.12 — 未公开（tag 有、Release 无；内容随 v2.4.13 发布。本轮：应用内更新 + 发布面对账 + 手机镜像接收 + 队列图片项续播）

用户三条抱怨，指向同一件事：**「更新」这条路一直是交给别人走的**。

> 「github上的版本有些乱啊，release和tag都不一致，另外为啥release里为啥会有draft标签？」
> 「另外，实现下应用内更新，而且应用内可以选择是否走国内镜像地址来进行更新，现在每次都要去页面下载好麻烦」
> 「另外，现在点更新的时候还会出gitee这类的原始作者的地址」

### 为什么需要

1. **发布面确实烂着**（2026-11-06 对账实测）。63 个 tag、42 个 Release，其中 **22 个是从未 publish 的 draft**、21 个 tag 一个 Release 都没有。draft 的来历是 CI 的 release job 写死 `draft: true`（按 DEC-006「先装端验收、后 publish」），publish 由人点击——验收没做完就被下一版取代，draft 于是永远烂在仓库里，**1.67 GiB 产物没有任何用户能下载**。更要命的是它的用户可见后果：GitHub 的 `releases/latest` **不返回 draft**，所以「draft 攒着不发」直接等于「线上更新检查永远报旧版本」。
2. **「点更新出 gitee / 原作者地址」有确切根因**。`check_update` 的 `sources` 里硬编码了 `["github", "gitee"]`（`src-tauri/src/lib.rs`），而 gitee 那条源是 `gitee.com/buxiangqumingzi/han-cast`——**原作者（lanzeweie 那条线）的仓库**，它的 `releases/latest` 停在 **v2.1.0**，正文是原作者的 changelog。GitHub 一不通（墙内常态）gitee 就顶上来，用户于是看到「有新版 v2.1.0」并被打发到原作者的下载页。前端 `DownloadModal.vue` 又硬编码 GitHub / Gitee / 微软商店三个外链按钮，「前往下载」只是把用户丢到网页——挑哪个包、下完怎么校验、怎么装，全是用户的事。
3. **国内加速这件事此前只有半边**。后台参数里早就有 `github.mirror_enabled` / `github.mirror_prefix`（规则包与 FFmpeg 下载都过 `utils/ghmirror.py`），但更新检查用不上它，用户要在设置页里翻半天才知道有这么个开关。

### 改动

**A. 发布面清理（GitHub 侧，不可逆动作逐条做过）**

- 删除 22 个已被后续版本取代的 draft Release（`gh release delete <tag> --yes`，**tag 一个没删**——tag 指向那版的发布提交，属代码历史，不为发布面的整洁去改写它）。删除前的备份清单（tag / release id / 资产名 / 字节数 / sha256 / 上传时间）落在 `/tmp/hancast-release-backup/drafts_manifest.txt`。
- `v2.3.8` 是个特例：它的 `windows-x64` 作业当年在 `Build frontend` 就失败（`sync-version.cjs` 的契约点正则不认 CRLF，v2.3.9 修的正是这个），release job 整个被 skip，所以 GitHub 上从来没有过它的产物。对账时**一度为它补建了一条无产物的说明 release**，5 分钟内删掉——见下面那条实测教训。这件事的说明写在 CHANGELOG 本节与 v2.3.9 那节里。
- 现状：**20 条已发布 release、0 条 draft**，`releases/latest` 指向 v2.4.11。

> ⚠️ **实测教训（本轮最重要的一条）：GitHub 的 `releases/latest` 给的是「最近一次 publish」的那条，不是版本号最大的那条。**
> 给 v2.3.8 补一条说明 release 之后，`/releases/latest` 当场回指 2.3.8，而更新检查用的就是这个接口——
> 正在跑 2.4.11 的客户端从此报「已是最新版本」，界面上一个错误都不报。
> 所以：**不要为旧版补 publish 任何 release**；`{tag: 有, release: 无}` 就用文档记着，而不是拿一条空 release 去填。

**B. 发布链路改成「tag 即 publish」并加闸门**

- `.github/workflows/build.yml`：release job 改名 `Publish GitHub Release (draft when manually triggered)`，`draft: ${{ github.event_name != 'push' }}`——**推 tag 直接公开**，手动 dispatch 才留 draft 供人工验收；publish 前新增 `Require a complete artifact set before publishing`，缺 dmg / `-setup.exe` / deb / rpm / AppImage / `pkg.tar.zst` 任一项就失败并打印实际清单（缺产物的 release 比不发更糟，v2.3.8 就是这么欠了一条需要专门解释的记录）。
- 新脚本 `tools/audit-releases.py`（只读对账闸门）：tag / Release / CHANGELOG 三方一致性 + `releases/latest` 指针漂移 + 缺平台产物 + release tag 与安装包文件名版本不符 + 该删的 draft 清单（`--cleanup-commands` **只打印命令不执行**）。豁免线 `LEGACY_TAG_LINE = "v2.2.19"`（release job 之前那批）与 `DECLARED_UNRELEASED`（22 个明确决定不公开的 tag）写在文件头。
- 新工作流 `.github/workflows/release-audit.yml`：每周一 03:10 UTC 跑一遍对账，可手动触发。
- 新判据 `tools/verify-locale-keys.mjs`：`t()` 用到的键必须真的存在，且中英两份键集逐键一致（本仓此前**只**核对 zh 键数这个硬数字，漏加键不会红牌——本轮就是这么撞上一次的：`update.cancel` 忘了加，主按钮直接显示键名）。分组标题键按 `params.py` 的 section 现读现比，不写死名单。

**C. 应用内更新**

- **Sidecar 新模块 `hancast_sidecar/update/`**（`manager.py` 883 行）。四件事：
  - **取清单**：`get_release()` 拉 `GET /repos/pingod/HanCast/releases?per_page=100` 自己按语义版本挑（**不用** `/releases/latest`，理由见上面那条教训），排除 draft 与 prerelease；`parse_version()` 从 `commands.CommandHandler._parse_version` 原样搬来当全项目唯一实现（那条「2.1.0 被提示有 beta 可升」的历史教训跟着搬，docstring 里留着）。60 秒内存缓存，一次检查 1~2 个请求。
  - **挑产物**：`classify_asset()` 认 dmg / nsis / deb / rpm / arch / appimage 六种文件名（规则包 zip 明确排除），`describe_release()` 只回本平台可装的那几项并标 `arch_match`；Linux 默认产物按「这份 HanCast 是怎么装进来的」判（`APPIMAGE` 环境变量 → dpkg/rpm/pacman 真问过一遍），AppImage 免 root 所以优先级最高。
  - **下载**：单槽位任务表（重复 `start_download` 幂等，与 `utils/ffmpeg_deps.py` 同形）+ 后台线程流式写 `<配置目录>/updates/<文件名>.part`、完成后 `os.replace` 落正式名。**断点续传**（已有 `.part` 就带 `Range`，远端不认 Range 则显式 `wb` 截断重来）；**可取消**（`_cancel_event` 只在下载线程下一次分片检查时生效，界面拿到的是 `cancelling` 而不是假装已取消）；**sha256 必须校验**：按 GitHub asset 的 `digest` 对整包重算，不符就删掉半份并写明「镜像可能过期」——镜像给过坏字节时退回直连重取，官方摘要这道关不放宽。产物地址必须 https，只放行环回例外（给测试与内网代理用），明文 HTTP 一律拒绝。清理旧包时保住本次的 `.part`（早先只保最终名，等于断点续传永远从 0 开始，被 `test_resume_from_part_file` 当场抓住）。
  - **说该怎么装**：`install_plan()` 回 `kind` + `path` + `auto`。`nsis` / `dmg` / `appimage` 可由壳层自动执行；`deb` / `rpm` / `arch` 回 `kind: "command"` + 命令原文（`sudo apt install …` / `sudo rpm -Uvh …` / `sudo pacman -U …`），**Sidecar 与壳层都不替用户 sudo**。
- **装端冒烟加到三条**（收尾阶段补的，理由与 v2.3.17「存在性证明不了运行时依赖解析」同一条）：
  CI 解包 deb 后除 `get_settings`、`list_screen_sources`，再喂一条 `update_download_status`
  （`build.yml:353-369`），断言返回里带 `dir`——`commands.py` 的更新 handler 是函数内
  `from .update import manager`，Nuitka 漏收 `hancast_sidecar/update/` 时前两条照样绿，
  只有这条会炸。`scripts/build-arch-pkg.cjs` 的 Arch 容器实跑同步加了第三条。
  配套地，`download_status()` 现在**空任务表也回 `dir`**，否则「打开所在目录」在还没下载过时必失败。
- **发布页那条链接走 `plugin-shell.open`**（`stores/update.ts` 的 `openReleasePage()`）：
  Tauri 的 webview 里 `window.open` 不会交给系统浏览器，被删掉的 `DownloadModal.vue`
  用的正是 `plugin-shell.open`——拆掉它的时候这个差别差点跟着一起消失。

- **Sidecar 新增 5 条命令**（注册表 81→86）：`update_release_info` / `update_download_start` / `update_download_status` / `update_download_cancel` / `update_install_plan`；`_check_update` 退化成薄薄一层（真正现在 `update/manager.check_for_update`），**gitee 那条源与 `_fetch_github_release` 一并删除**，入参 `sources` 保留但不再生效（兼容旧壳层）。
- **Rust 新增 7 条命令**（`generate_handler!` 88→95）：上述 5 条转发 + `update_apply` + `open_update_dir`。`update_apply` 是本轮唯一真的动系统的地方：先向 Sidecar 取 `update_install_plan`（路径不接受前端传参，同 `open_ffmpeg_dir` 的规矩），再按平台写一份**能活过本进程**的安装脚本并 spawn 到新进程组：
  - Windows：NSIS `/S` 静默装 → 装完用 `current_exe()` 把新版拉起来；
  - macOS：`hdiutil attach` → 先把旧 `.app` 挪进 `/tmp` 当回滚 → `cp -R` 替换 → 失败就 `mv` 回旧版并改为 `open` dmg → `detach` → `touch` + `open`；不在 `.app` 布局（`cargo run`）时**只打开 dmg**，不去动 `target/debug` 那份裸二进制；
  - Linux AppImage：`chmod +x` 后直接起新的一份，旧位置不碰；
  - `cfg!(windows)` 之外一律 `process_group(0)`，Windows 侧带 `DETACHED_PROCESS`——主程序退出时脚本必须还活着。
  日志写 `<updates>/update-apply.log`：替换发生在应用退出之后，程序日志那时候已经没人看了。
- **事件 `update_download_done`**（Sidecar 发出 9→10、转发前端 8→9、前端监听 9→10）：下载完成由后端直接报一声，界面不用等下一次 1 秒轮询。
- **前端**：
  - **删除 `src/components/DownloadModal.vue`**（组件 24→23）——就是那个 GitHub / Gitee / 微软商店三按钮弹窗。
  - `UpdateModal.vue` 重写（593 行）：版本对 + changelog → 挑产物（多产物用 `CustomSelect`，非本机架构如实标注）→ **国内镜像开关与前缀就在弹窗里**（读写那两个后台参数，勾上时只提交 enabled、不顺手覆盖用户配好的前缀）→ 进度（阶段文案 / 百分比 / 速度与总量 / 「从断点续传」）→ 摘要校验结论（绿字「已按 GitHub 声明的 sha256 校验」/ 橙字「未声明摘要，未做校验」）→ 主按钮四态：`立即下载并安装（81.7 MB）` → `取消下载` → `退出并安装` → `正在退出并安装…`；要提权的产物主按钮变 `复制安装命令` 并把命令原文单独摆出来可点复制。
  - `src/stores/update.ts` 重写（451 行）：1 秒轮询 + 重开弹窗与后端对齐（`resumeDownload`）+ `applyUpdate` / `revealDownload` / `openReleasePage`（**只开我们自己的 GitHub release 页**）。加了 `epoch`/`starting` **代次守卫**：浏览器实测抓到「弹窗打开时那次状态查询的回包比 start 更晚返回，带着旧的 idle 把 `downloading` 按回 false」的竞态，表现是后端在正常下载而界面没有进度条、主按钮也不切成取消。`refreshPlan` 取不到装法时按任务表兜底拼一份，不把「退出并安装」锁死。
  - `src/types/update.ts` 补齐：`UpdateAsset` / `UpdateTask` / `UpdatePlan` / `UpdateApplyResult`，`UpdateInfo` 补上 `error`（这个键后端一直在给，前端此前连类型都没有，只能一律报「检查失败」）；`source` 类型去掉 `'gitee'`。
  - `SettingsView.vue`：「检查更新」不再把**没查到**说成**已是最新**——返回体带 `error` 时走 error 态并把原因显示出来（等待 4 秒而不是 2 秒，因为限流提示需要读）。
  - `src/api/commands.ts`：新增 7 个导出（87→94）+ 浏览器 mock（`?mockUpdate=1|slow|fail` 三个开关，产物清单按 UA 现算，Linux 演四选一）。mock 的 `update_apply` 与壳层同分叉：能自动装的回「已开始」，要提权的回 `manual` + 命令。
- **文档同轮改**：`AGENTS.md`（新增「应用内更新的三条硬边界」）、`docs/构建与发布.md`（§4.5 重写 + 新增「发布面对账」一节 + §7.4 划清 gitee 只是代码镜像）、`docs/HanCast-Frontend-API.md`、`docs/HanCast-Frontend-Spec.md`、`README.md` / `README_en.md`（删掉 Gitee 那一行、把 draft 流程说明改成 tag 即 publish、功能清单加应用内更新）、`tools/README.md`、`docs/README.md`。

**D. 手机屏镜像接收（Android → 本机）**

方向与「屏幕投屏」相反：那边是本项目 `ffmpeg` 切片往外推，这边是本项目 `adb` + `scrcpy` 往外起进程、把手机屏接到本机屏幕上。走 scrcpy 子进程 + 独立窗口（零拷贝、窗口可缩放录制），本项目只做工具链与生命周期编排；`adb` / `scrcpy` **不入库、不自动下载**，检测不到就在面板里教用户怎么装（Homebrew / winget / pacman）并支持手动指定路径。

- Sidecar 新模块 `hancast_sidecar/mirror/`：`tools.py`（跨平台定位与校验 adb/scrcpy、解析版本、枚举设备）+ `manager.py`（会话编排：校验设备在线 → `adb` 确保授权 → spawn `scrcpy --window-title` → 子进程退出回填结束原因；**pid 与设备序列号双校验**，防 PID 复用误判；`-s` 参数固定成数组下发，杜绝命令注入）。
- 6 条 Sidecar 命令 `mirror_status` / `mirror_devices` / `mirror_connect` / `mirror_start` / `mirror_stop` / `mirror_set_tool_path`，6 条同名 Rust 命令；新事件 `mirror_state_changed`：主动停止、进程退出、外部终止一律回报，界面不靠轮询猜。
- 前端：`src/stores/mirror.ts`（store 11→12）+ `src/components/MirrorPanel.vue`（首页第三颗常驻按钮，运行中带小圆点）+ `src/types/mirror.ts`；偏好（设备/画质/帧率/窗口开关/剪贴板共享）写 `hancast.mirror.settings`，**设备选择只存内存**——重启后 adb 端口可能已变，存下来就是给用户一堆连不上的条目。
- **真机未验**（本轮无 Android 设备可接）：`tests/test_mirror.py` 覆盖到编排与参数层；`--window-title` 转义、无线 `ip:port` 目标接受、GUI 断连回报这三条是本轮修掉的真实缺陷。详见 [docs/手机镜像.md](docs/手机镜像.md)。

**E. 修：投整个文件夹只出封面图，一集都不续（ISSUE-026）**

用户报「从 Windows 投整个文件夹到 macOS 不成功」，先怀疑是本轮投屏确认（Device Guard）改坏了——**排掉了**：接收端 `hancast_setting.json` 的 `device_guard.enabled=false`（此时 `guard.check()` 直接 return `"trusted"` 且不打日志），且 `guard.py` / `dlna.py` 本轮一行没动。

真因是**队列自动续播只有一个触发点**：设备自报 `STOPPED`/`IDLE`。图片永远等不到那一刻——后端对图片直接跳过进度轮询（`models/session.py:88-91`），接收端 mpv 挂静帧也不发 `end-file`。而 `list_folder` 认 `.jpg`（`media/parser.py:23`），自然序又把 `Cover.jpg` 排在 `《某剧…` 前面（字母 `c` 的码位低于 `《`），于是**队列第一项是封面图**：投出去后状态永久停在 playing，后面 39 集一集都不会起。现场目录 `H:\视频\动漫\JOJO的奇妙冒险1-6季\JOJO的奇妙冒险 S05 黄金之风`（39 个 mp4 + Cover.jpg；同级 6 季里 5 季都带封面，只有 S06 没有——所以「有时候又是好的」）。取证铁证：发送侧 `Play` 之后那句 `Image cast, skip progress polling: image/jpeg`，接收侧同一时刻 `update duration 0:00:00` 且只有 video-reconfig 没有 audio-reconfig。

- 修法在**发送端**（队列是前端权威，后端明确不复制一套队列逻辑，`commands.py:1011-1015`）：`castQueueItem` 投完一项按 `isImageMedia` 分流，图片项走新增的 `armImageDwell`（`cast.ts:836`），到点调**同一条** `advancePlaylistIfActive`——播放模式、播完即停、勾选子集、历史记账的语义一律不变。
- 计时器三条撤除路径：点停止（`cast.ts:587`）、组件卸载（`cast.ts:1182`）、被新起播取代（`castOp` 代次判定）。两个刻意的特例：**暂停时到点不跳走**而是重新挂起（用户按了暂停就别自己翻篇）；`repeat-one` 不计时（每 N 秒把同一张图重推一遍只会闪屏）。
- 停留时长可配：队列面板新增 `🖼 图片停 N 秒` 档位（`MediaInput.vue:1043`，**只有队列里真有图片项才出现**），点击循环 5/8/15/30（`IMAGE_DWELL_STEPS`，`playlist.ts:18`），随队列落盘进 `hancast.playlist.queue` 的 `imageDwellSeconds`。
- 回归：`tools/verify-playlist-advance.cjs` 断言 **10→22**（图片组⑥～⑨），两条关键判据做过**负向对照**——撤掉 `armImageDwell` 调用则「到点自动投下一项」FAIL；撤掉 `clearImageDwell(id)` 则「点停止必须撤掉在途计时器」FAIL（这条一开始写成数定时器总量，没有牙齿，改成按延时长筛才真抓住）。
- 顺带修两处**同一类老坑**（验收脚本没跟住代码的 import/清单变化，本仓库第四次）：`tools/verify-cast-ui.cjs` 的 `@/stores/playlist` 桩缺 `isImageMedia` 具名导出（在 `castQueueItem` 里当场炸）；`tools/verify-remote-entry.cjs` 与 `tools/verify-app-lifecycle.cjs` 不认 D 节新增的 `MirrorPanel.vue` / `@/stores/mirror`，且前者硬写「首页两颗常驻按钮」（现在三颗）——这两个脚本自 D 节那轮起就是红的，本轮补桩 + 把断言按新界面改准（三颗逐一点名，不放宽）。

### 数字

- `#[tauri::command]` 88→**95**（`lib.rs:2024-2120`）、Sidecar 注册 81→**86**（`commands.py:159-283`）、`commands.ts` 导出 87→**94**；
- 事件三个数：Sidecar 发出 **10**、转发前端 **9**、壳层自加 2 ⇒ 前端监听 **10**；
- 组件 24→**23**、store **12**（含 `mirror.ts`）、locale 各 456→**494** 键（zh/en 键集逐键一致，由新闸门核对）；
- 顶层脚本 60→**63**、`test_*.py` 41→**42**；`tools/verify-playlist-advance.cjs` 断言 10→**22**（E 节的图片组）；
- 后端全量 **695 passed / 0 failed**（3 subtests passed，2026-11-06 发布前跑；上一轮记的那条 `test_上传无聚焦设备报错` 失败是打包版占着 8080/8899 导致端口回退，本轮 `tests/conftest.py` 的隔离已让它不再复现）。

### 本轮被抓出来的四处缺陷（都不是设计时想到的，是判据跑出来的）

1. **壳层缺 `update_install_plan` 这条命令**：前端 `commands.ts` 有封装、Sidecar 有注册，但 `generate_handler!` 里没登记 ⇒ 打包版下载完成后拿不到装法，`primaryDisabled` 按「没有 plan」把**「退出并安装」永久置灰**。浏览器 mock 里有这条 case，所以 `?mockUpdate=1` 一路都是绿的——**只有真产物会坏**的那一类。修法：补 Rust 转发（88→95）＋ 前端在取装法失败时按任务表兜底自己拼一份，不把这条路锁死。
2. **勾选「走 GitHub 镜像」会把用户配好的前缀清掉**：开关一次提交两个参数，而那一刻前缀还没从参数表异步读回来，交的是空串。修法：勾选只提交 `enabled`，前缀只在点「保存」时提交，空前缀当场拒绝并说明该填成什么样。
3. **`update.cancel` 文案键漏加**：主按钮上直接显示 `update.cancel` 七个字符。本仓此前**没有任何脚本**校验过中英文键集（`check-doc-freshness.py` 只核对 zh 键数这个硬数字），所以这类漏法一直不会被拦——补了 `tools/verify-locale-keys.mjs`：静态键、动态形态键（按白名单展开）、`settings.paramsGroup.*`（取值集合直接从 `params.py` 现读，不写死名单）、两份键集逐键相等、不许有空白文案。
4. **弹窗打开时那次状态查询的回包会覆盖刚起的下载**：`resumeDownload()` 与 `startDownload()` 并发，前者带回旧的 `idle` 把 `downloading` 按回 false——后端在正常下载，界面却没有进度条、主按钮也不切成「取消」。修法：给两个动作发**代次号**（`epoch`）+「起下载在路上」标记（`starting`），旧回包一律不许写状态。这条是 `tools/verify-update-ui.mjs` 第一次跑就红的三条判据逼出来的。

另外两处顺手修：`download_status()` 在还没下载过时也要回 `dir`（否则「打开所在目录」必失败）；`openReleasePage()` 改走 `plugin-shell.open`（Tauri 的 webview 里 `window.open` 不交给系统浏览器，被删掉的 `DownloadModal.vue` 用的正是它）。

### 验收

- `node tools/verify-update-ui.mjs`（新增）——真实 Chromium 驱动弹窗走完整链路，**32 项判据全绿（其中 5 项是截图落点）**：版本对、**弹窗内不得出现 gitee / 原作者 / 商店地址**、主按钮必须是「立即下载并安装」而不是「前往下载」、镜像开关与前缀异步读回、进度条宽度真的在长、摘要校验文案、`退出并安装` 解禁与「正在退出并安装…」、Linux 四选一与默认 AppImage、选 deb 后给的是 `sudo apt install` 命令而不是假成功、失败时显示后端原因原文并能重试、取消落 `cancelled` 终态。截图落 `.tmp-win/hancast-update-*.png`。
- `node tools/verify-locale-keys.mjs`（新增）——426 个静态键 + 动态形态逐一对上，zh/en 各 **494** 键一致。
- `python3 tools/audit-releases.py` —— 12 项判据全绿（exit 0）。
- `hancast-backend` 定向 65 例（`tests/test_update_manager.py` 47 例 + `tests/test_ghmirror.py` 18 例）：产物识别、平台过滤、语义挑版、draft/prerelease 排除、截断保 `.part` 并续传、篡改丢弃、无摘要如实标「未做校验」、取消删半份、明文 HTTP 拒绝、旧包清理不碰用户文件、五种命令注册与返回体形状（含 `install_plan` 必须**原样**透传——包一层就让你的 Rust `plan.get("kind")` 全部落空）。
- `bash tools/rust-check.sh`、`npm run build`（vue-tsc + vite）均通过。
- **E 节收尾时补跑的一遍（2026-11-06，发布前闸门）**：`npx vue-tsc --noEmit` 干净；`node tools/verify-playlist-advance.cjs` **22/22**；`verify-cast-ui.cjs` **30/30**；`verify-app-lifecycle.cjs` **2/2**；`verify-remote-entry.cjs` **3/3**；`verify-device-list-empty.cjs` 4/4；`verify-section-boundary.cjs` 5/5；`verify-media-theme.cjs` 74 项；`hancast-backend` 全量 **695 passed**；`python3 tools/build-rule-packs.py --check` 产物与索引同步（4 个包）；`tools/audit-doc-refs.py` 4532 处引用可疑 0；`tools/check-doc-freshness.py` FAIL 0 / WARN 0。
- **E 节的负向对照**（判据有没有牙齿）：撤掉 `armImageDwell` 调用 → 「图片项：停留计时到点自动投下一项」FAIL；撤掉停止路径里的 `clearImageDwell(id)` → 「点停止必须撤掉在途计时器」FAIL。两次都当场还原。

### 没做 / 待办

- **打包产物层未验**（步骤与判据已写成 docs/构建与发布.md §6.12，等下一轮在 macOS 本机执行）：`update_apply` 的三条平台脚本（NSIS 静默、dmg 替换回滚、AppImage 改起）只在代码与判据层，**没在装好的产物上真装过一次**。按 DEC-006（本轮起改为「验收没过就别打 tag」），这一轮的 publish 前提正是这条验收。
- **Windows 那条尤其要复验**：静默装走的是 `installer.exe /S`，依赖 Tauri NSIS 模板对 `/S` 的处理；本仓 `tauri.conf.json` 的 `bundle.windows.nsis` 只写了 `languages`，`oneClick` / `installMode` 都吃 Tauri 默认（oneClick 默认 true、装到当前用户，所以 `/S` 应当全程无提示）——**这是推断，不是实测**。若真机上装完没把新版拉起来（或弹了「程序正在运行」），先看 `<updates>/update-apply.log` 与 `%TEMP%\hancast-apply.cmd`，再考虑把 `oneClick: true` 显式写进配置。退出与装机之间的 3 秒 `timeout` 是给文件解锁留的，不是可选项。
- **Linux 的 deb/rpm/Arch 只给命令**，不代跑 sudo；`pacman -U` 那条在 CachyOS 真机上要复验。
- GitHub Release 正文目前只有 `generate_release_notes` 自动生成的 compare 链接，`body` 在弹窗里就是这段。想让用户在更新弹窗里看到中文改动说明，下一步是把 CHANGELOG 对应小节自动填进 release 正文（CI 里做，别在应用里做）。
- 旧版升级路径：v2.4.11 之前的客户端仍带着 gitee 那条源，只有装了本版才不再被打发到原作者页面——本轮改动**救不了正在被误导的那批用户**，只能靠他们手动装一次新版。



## v2.4.11 — 2026-11-03

三件事，一条主线：**把「静默失败」变成看得见的东西**。用户报「首页中间的媒体输入模块自己消失了」——这类问题此前在程序里查无可查；同一轮把手机遥控页的设备列表修准，并改成手动刷新。

### 为什么需要
用户原话：「中间那个模块不知道为什么自己消失了，另外，手机控制页面无法准确列出局域网设备，而且你需要改成手动刷新方式」。

1. **媒体输入区自己消失，而且事后查不到任何痕迹**。`MediaInput.vue` 的模板穷举了 `mediaStore.state` 的所有取值，CSS 里也没有能把整块隐藏成高度 0 的规则，`HomeView.vue` 又是无条件渲染 `<MediaInput />` —— 那么「整块空白」只剩一种解释：子组件在**渲染期抛了异常**，Vue 把出错的组件整块卸掉。而这类异常在 v2.4.10 之前**任何地方都不落盘**（`hancast.log` 是 Python 侧的，`app.config.errorHandler` 根本没注册），用户只能看到「中间空了一块」。
2. **遥控器页的设备列表只列「有活动会话」的设备**。页面的 `renderDevSel()` 吃的是 `state.sessions`，所以没在投的电视在手机上根本选不到，只能回电脑上先投一次。
3. **页面自己在定时轮询设备列表**。电视开关机、网络抖动都会让下拉框自顾自跳一下，用户正在点的设备可能被换掉。

### 改动
1. 新增 `hancast-backend/hancast_sidecar/commands.py` 的 `frontend_log` 命令（`_frontend_log`，`commands.py:1653`）：前端错误写进**同一份** `hancast.log`，行首 `[webview/<source>]`，`message` 截 2000 字、`stack` 截 4000 字。命令注册表 74→75。
2. `src/api/commands.ts` 新增 `frontendLog()`（`:1523`）：整段 `try/catch` 吞掉异常——它是在错误处理里被调用的，自己再抛就会引发新错误。
3. `src/main.ts`：注册 `app.config.errorHandler`（`:50`）与 `unhandledrejection` / `error` 监听，共用 `:42` 的上报函数；为此把 `createApp` 与各 `use()` 提到 errorHandler 之前（否则 `vue-tsc` 报 TS2448/TS2454）。
4. 新增 `src/components/SectionBoundary.vue`（89 行）：`onErrorCaptured` 捕获子组件异常 → 记日志 → **原地**换成「这块内容没能加载出来，错误已记入日志 + 具体错误 + 重试」。`return false` 是刻意的（上面还有 errorHandler，重复记一遍没意义，继续上抛会让整页白掉）。
5. `src/views/HomeView.vue`：用 `<SectionBoundary :key="mediaKey" …>` 包住 `<MediaInput />`，重试时 `mediaKey += 1` 强制重新挂载。组件 22→23。
6. `src/locales/*.json`：新增 `home.sectionFailed` / `home.retry` / `home.mediaSection`，两份各 403 键。
7. `commands.py` 的 `_remote_sessions_state()` 返回新增 `devices`：SSDP **全量**设备表，跳过隐藏设备，逐台带 `online`（会话还在但 SSDP 已消失 ⇒ 离线）与 `session_status`；会话还在但设备已消失的也补进来。
8. `_remote_action` 新增 `refresh_devices` → `ssdp.scan()`；`focus_device` 改吃 `state.devices`（没在投的电视也能选）。三处取「当前控制目标」的地方统一成 `cast_state.device_id or state["focus"]`——**权威聚焦点是 `cast_state.device_id`**（`focus_device` 写的就是它），`state["focus"]` 只是页面显示用的兜底（它不在设备表里时会退到第一台）；反过来用会让正在控制的那台被设备表里的第一台盖掉（全量测试抓到的，见「验证」第 2 条）。
9. `hancast_sidecar/remote/server.py`：`renderDevSel()` 改吃 `state.devices`（带 `▶` 正在播 /「（离线）」标记），新增 `refresh()`（触发重扫 → 等 1.8 秒 → 拉一次 state），**去掉 state 的定时轮询**。
10. 新增 `tools/verify-section-boundary.cjs`（5 条断言）与 `hancast-backend/tests/test_remote_device_list_refresh.py`（10 条）；`tools/verify-app-lifecycle.cjs` 叶子白名单补 `SectionBoundary`。

### 验证
- `node tools/verify-section-boundary.cjs` → **5/5 PASS**；把 `SectionBoundary.vue:30` 的 `return false` 改成 `true`、或用裸 `<MediaInput />` 换掉 HomeView 里的边界 → **4/5 变红**。
- `cd hancast-backend && .venv/bin/python -m pytest tests/test_remote_device_list_refresh.py tests/test_remote_commands.py tests/test_remote_token_persistence.py -q` → **26 passed**；`git stash` 掉后端两处改动 → **9 failed / 1 passed**（唯一通过的是 HEAD 本就有的行为）。
- 全量 `pytest` 抓到一个**只有整套跑才出现**的回归：`test_remote_commands.py::test_切集指令回推事件不自己播` / `test_上传把临时文件投给聚焦设备` 单独跑绿、连跑红——`handler` fixture 会起真 SSDP 并发现局域网里真电视，于是 `state["devices"]` 非空、`state["focus"]` 退到「第一台真电视」，把测试里写死的 `cast_state.device_id = "d1"` 盖掉。改成 `cast_state.device_id or state["focus"]` 后 26 passed、全量 622 passed。教训：**涉 SSDP 的用例不能只单独跑**，设备表内容取决于本机网络。
- `node tools/verify-remote-entry.cjs` 3/3、`verify-cast-ui.cjs` 30/30、`verify-device-list-empty.cjs` 4/4、`verify-app-lifecycle.cjs` 2/0；`npx vue-tsc --noEmit` exit 0；`npm run build` ✓（主包 375.96 kB）；`bash tools/rust-check.sh` 通过。

### 诚实说明
「媒体输入区消失」的**具体触发条件这一轮没抓到**：打包版 WebView 里不方便挂调试器（`safaridriver` 需要用户手动打开 Safari 的「允许远程自动化」），代码路径又已逐层排除，无法稳定复现。本轮做的是让这类问题**下次能查、能看见、能重试**，而不是猜一个根因去改。若再次出现，按 [docs/故障排查.md](docs/故障排查.md) §5.9 第 1 步取 `[webview/` 日志。

### 发布
- 提交 `a742c8d`，tag `v2.4.11`；CI run **41638206642** 三平台全绿（macos-arm64 / windows-x64 / linux-x64 + Upload to draft Release）。
- 产物 `HanCast_2.4.11_aarch64.dmg` 85,684,153 字节，sha256 `11ce9d037d5fc999b3a7d8820b0ede97ae67b65aba7bd35a26e1b2ac9174bb56`。
- 装端验收：`tools/install-macos-artifact.sh 2.4.11 <dmg>` 装上（原 2.4.10 备份到 `/tmp/HanCast_pre_2410_210432.app`），`tools/accept-macos-artifact.sh 2.4.11` → **ALL PASS**（ffmpeg source=system `/opt/homebrew/bin/ffmpeg` 9.0.2、下载那份 6.0 也能跑、手动指定优先、ffprobe 未采纳）。
- **前端错误通道在真实产物上验过**：把装好的 `/Applications/HanCast.app/Contents/MacOS/hancast-sidecar` 单拉起来喂一条 `frontend_log`，返回 `{"ok": true}`，日志里出现 `hancast.commands ERROR: [webview/section] 装端自检：这条来自真实产物` —— 整条链路（`frontendLog()` → 命令 → `hancast.log`）在打包版成立。
- **遥控页在真实产物上验过**：启动装好的 2.4.11，`curl http://127.0.0.1:8899/r/<token>/` → 200，页面里**没有** `setInterval(poll`、有 `async function refresh()` 与 `refresh_devices`；`/api/state` 的 `devices` 列出了**没在投**的局域网设备（cl32 / 192.168.175.227）；`POST /api/cmd {"action":"refresh_devices"}` → `{"ok":true,"result":{"scanning":true}}`，重扫后 state 仍能列出该设备。
- 未做像素级复核的只剩「错误边界真的出现」这一幕——它只在组件渲染期抛异常时才出现，本机造不出稳定复现；由 `tools/verify-section-boundary.cjs`（5 条 + 负向验证）兜底。

---

## v2.4.10 — 2026-11-03

手机遥控器从「功能存在但用不上」变成能真正用起来：**首页常驻「手机遥控」按钮，弹窗给出地址并可一键复制**，同时把地址里的 token 从「每次启动换一段」改成**落盘复用**。

### 为什么需要
用户原话：「你好像还没告诉我手机端怎么访问页面，界面上我也没看到任何提示」。查下来两个问题叠在一起：

1. **入口根本不存在**。v2.4.6 加的手机遥控器页一直是「后端有个服务、但前端没有任何地方露出地址」，用户只能靠翻日志或自己想。功能等于没交付。
2. **地址不稳定，但界面文案写着「地址固定不变」**。token 每次进程启动都重新生成（`secrets.token_urlsafe(9)`），昨天存的书签今天必然 404——而遥控器页自己的文案承诺可以加书签。这是**文档对用户说谎**，比没入口更糟。

### 改动
1. 新增 `src/components/RemoteControlPanel.vue`（139 行）：弹窗展示完整地址（去掉 `http://` 便于手输）、点地址或「复制链接」即复制；打开时先 `remote_status`，服务没跑就自动补一次 `start_remote_control`。
2. `src/views/HomeView.vue`：屏幕投屏按钮旁新增常驻「手机遥控」按钮，两者包进 `.home__actions`；面板常驻挂载，不依赖是否在投屏。
3. `src/locales/zh-CN.json` / `en-US.json`：新增 `home.remote`（「手机遥控」/“Phone remote”），两份各 400 键。
4. `hancast-backend/hancast_sidecar/remote/server.py`：`RemoteControlServer.__init__` 增加 `token` 参数，由调用方注入；没注入时才现生成。
5. `hancast-backend/hancast_sidecar/commands.py`：新增 `_remember_remote_token()`，把首次生成的 token 写进配置 `remote_control_token` 并落盘（幂等，未变不写盘）；构造遥控器服务时读回来注入。`stop_remote_control` **不删**这个键。
6. 新增 `tools/verify-remote-entry.cjs`：真 SFC 编译 `HomeView.vue` + `RemoteControlPanel.vue`，3 条断言钉住「首页有两个常驻按钮」「已在跑时不重复 start」「没跑时自动 start」。
7. 新增 `hancast-backend/tests/test_remote_token_persistence.py`：8 条用例覆盖注入 / 落盘 / 复用 / 幂等 / 空值不写。
8. `tools/verify-app-lifecycle.cjs`：叶子白名单补 `RemoteControlPanel`。

### 给用户的答案
手机与电脑连**同一个局域网**，打开首页「手机遥控」弹窗里那个地址（形如 `192.168.1.5:8899/r/x7Kd2pQ1a/`）即可；地址长期有效，可加书签。连不上的判据顺序写在 [docs/故障排查.md](docs/故障排查.md) §5.8。

### 验证
- `node tools/verify-remote-entry.cjs` → **3/3 PASS**；删掉首页按钮与面板挂载后用例 1 变红（判据抓得住）。
- `cd hancast-backend && .venv/bin/python -m pytest tests/test_remote_token_persistence.py` → **8 passed**；`git stash` 掉后端两处改动后 → **8 failed**（证明测的是真行为）。
- `node tools/verify-cast-ui.cjs` → 30/30；`node tools/verify-device-list-empty.cjs` → 4/4；`node tools/verify-app-lifecycle.cjs` → 2/2。
- `npx vue-tsc --noEmit` exit 0；`npm run build` ✓。
- 口径变化：components 21→22、`tools/` 顶层脚本 58→59、`test_*.py` 38→39、locale 各 399→400 键。

### 发布
- 提交 `f91cdfd`，tag `v2.4.10`；CI run **41621247311** 三平台全绿（linux-x64 / macos-arm64 / windows-x64 + Upload to draft Release）。
- 产物 `HanCast_2.4.10_aarch64.dmg` 85,661,674 字节，sha256 `c1269129284de9e30213214612e87c958b1d945f483f016fc695ee01f783efe8`。
- 装端验收：`tools/install-macos-artifact.sh 2.4.10 <dmg>` 装上（旧版备份 `/tmp/HanCast_pre_249_190657.app`），`tools/accept-macos-artifact.sh 2.4.10` → **ALL PASS**（含 ffmpeg 探测 source=system `/opt/homebrew/bin/ffmpeg` 9.0.2、下载那份 6.0 也能执行、手动指定优先）。
- **真机复核「令牌跨重启稳定」**（这是本轮的核心承诺，脚本测不到进程重启这条线）：装好的 2.4.10 首次启动后 `hancast_setting.json` 里出现 `remote_control_token`；`curl http://127.0.0.1:8899/r/<token>/` → **200**；`osascript quit` 后重开，读回**同一个 token**，同一地址仍 **200**。
- 未做：首页按钮的**像素级截图复核**（本机 HanCast 窗口启动即隐藏到菜单栏，用户当时在通话中，不便抢焦点）。该入口由 `tools/verify-remote-entry.cjs`（真 SFC 编译 + 3 条断言 + 负向验证）与 `npm run build` 类型检查覆盖。


---

## v2.4.9 — 2026-11-03

修三处「验收脚本静默失效」+ 一处用户可见的界面错配。产品行为只动一处：**设备列表不再在有设备时又显示空状态块**。

### 为什么需要
用户贴截图：设备列表里明明已经列出两台局域网设备（小度添添闺蜜机 Pro 4K Max、cl32，都是 192.168.175.227），下面却又叠着「还没有发现设备 / 没发现局域网设备？组播可能被防火墙或安全软件拦截，可按 IP 手动添加 / 手动添加设备」。一眼就该看出来的矛盾，v2.4.4 引入后一直没人发现——因为**没有任何一条验收脚本会渲染这个组件**。

顺着这条线查出三个同类问题，都是「脚本本身坏了，于是坏了也没人知道」：

| 问题 | 症状 | 引入版本 |
|------|------|----------|
| `DeviceList.vue` 的 `v-else` 配错对 | 空状态挂在**隐藏设备按钮**的 `v-if` 上，渲染条件是「没有隐藏设备」，与有没有设备无关 → 有设备 + 无隐藏设备时两者同现 | v2.4.4 |
| `tools/verify-app-lifecycle.cjs` 叶子组件白名单没跟 | `App.vue` 新挂了 `HiddenDevicesModal`，白名单里没有 → 整脚本以 `Unexpected import @/components/HiddenDevicesModal.vue` 直接加载失败 | v2.4.4 |
| `tools/verify-app-lifecycle.cjs` 少了 `getHiddenDevices` 桩 | `device.ts` 在 `onMounted` 里拉隐藏设备，触发「Unplanned API call」守卫 | v2.4.4 |
| `tools/verify-cast-ui.cjs` 缺 `remoteUpdateUi` / `playableItems` 桩 | `setupRemoteUiSync` 去抖回调抛 `TypeError`，**30 个用例从 30/30 集体掉到 0/30** | v2.4.8 |

### 改动
1. `src/components/DeviceList.vue`：把空状态 `v-else` 块移回 `device-list__items` 的 `v-if` 之后，隐藏设备按钮移到空状态**之后**并改成独立 `v-if`。现结构：items(v-if) → empty(v-else) → hidden button(v-if)。
2. `src/stores/cast.ts`：`setupRemoteUiSync()` 的 300ms 去抖 timer 原来是函数局部变量，`onUnmounted` 只置 `disposed = true`、从不 `clearTimeout`，卸载后仍会发一次 `remote_update_ui`。提到 store 作用域 `remoteUiTimer`，`onUnmounted` 里清掉，回调开头再挡一次 `disposed`。
3. `tools/verify-app-lifecycle.cjs`：白名单补 `HiddenDevicesModal`，API 桩补 `getHiddenDevices`。
4. `tools/verify-cast-ui.cjs`：桩补 `remoteUpdateUi` 与 `playlist.playableItems`；`unmount cleans …` 那条用例先 `tick(300)` 让根 store 的镜像去抖烧掉再断言组件定时器（它断言的是**组件**定时器，store 的常驻去抖不是泄漏）。
5. 新增 `tools/verify-device-list-empty.cjs`：真 SFC 编译 + 真 Vue renderer，4 条断言钉住「列表与空状态互斥」——有设备绝不出现空状态、没设备才出现、隐藏按钮与空状态允许并存。

### 验证
- `node tools/verify-device-list-empty.cjs` → **ALL PASS (4/4)**；把 `DeviceList.vue` 还原成旧结构复查 → 4/4 变红（判据确实抓得住），恢复后回绿。
- `node tools/verify-cast-ui.cjs` → **30/30**（修复前 0/30）。
- `node tools/verify-app-lifecycle.cjs` → **2/2 pass**（修复前加载即失败）。
- `npx vue-tsc --noEmit` 退出码 0；`npm run build` 通过（主包 `dist/assets/index-Bqehleyx.js` 371.40 kB）。
- `tools/verify-playlist-advance.cjs` 10/10、`tools/verify-media-theme.cjs` 正常。

### 行号与硬数字
`tools/` 顶层脚本 57 → **58 个**（口径：顶层 `.py/.sh/.cmd/.ps1/.mjs/.cjs`，见 `tools/README.md` §1，闸门逐行点名核对）。

### 发布
- 两道文档闸门绿：`audit-doc-refs.py` 合计 3994 处可疑 0；`check-doc-freshness.py` FAIL 0 / WARN 0，数字校验 11 处一致。顺手修掉 5 处既有漂移（`docs/HanCast-Frontend-Spec.md` 的 `cast.ts:843`→`:847`、`:794`→`:798`，本节 v2.2.18 那条 `cast.ts:531`→`:535`，v2.4.4 节里对当时脚本总数的写法补上时点）。
- 后端全量 `pytest` **604 passed**（含 3 subtests）。
- 发布提交 `0e7571f`、tag `v2.4.9`、CI run `41610373164` 三平台全绿。
- **装端验收**（macOS aarch64，dmg sha256 `80d2679cc5b15f7c69b2bb648d9e7c93b14184d14e947937f0b5c378241a9099`）：`tools/install-macos-artifact.sh 2.4.9` 装上后 `tools/accept-macos-artifact.sh 2.4.9` → **ALL PASS**，sidecar 自报 2.4.9。
- **真机像素复核**（这条 bug 只能看画面）：装好的 2.4.9 启动后局域网确实列出那两台设备（小度添添闺蜜机 Pro 4K Max、cl32），列表下方**只有卡片、没有空状态块**——与用户截图同一条件（有设备 + 无隐藏设备），确认已消除。
- **环境性失败（非回归，不计入判据）**：`verify-params-ui.mjs` / `verify-error-wrap-ui.mjs` / `verify-watch-page-live.mjs` / `verify-watch-page-sound.mjs` 因本机 `~/.cache/puppeteer/chrome-headless-shell` 不存在而 ENOENT；装上 Chrome headless shell 即可复跑。

---

## v2.4.8 — 2026-11-03

手机遥控器页升级：随应用常驻、加媒体选择（相册上传 / 粘链接 / 选目录）、队列 / 历史 / 多设备 / 进度条 / 防息屏 / 横屏。

### 为什么需要
v2.4.6 的遥控器页要「先投屏」才有用（`start_remote_control` 手动启动），而且只有播放/暂停/音量/进度几个按钮，选片还得回到电脑上操作。本轮把它变成真正能当遥控器用的一页：应用一启动就常驻（手机浏览器打开即用，无需先投屏），手机上能直接选视频（相册上传）、粘链接、选目录投出去，还能管理播放队列、看/重投历史、在已投屏的多台设备间切换。

### 改了什么
- **后端 `remote/server.py` 重写**（343 → 713 行）：`RemoteControlServer(get_state, action, local_ip)` + `set_content_hooks(on_upload, on_paste, on_resolve_poll)`；`start(port=8899)` 占用自动回退 0；新增路由 `POST /api/paste`、`GET /api/resolve`、`POST /api/upload`（multipart，≤4GB，落临时文件保留扩展名）；页面内联暗色 UI 全面升级（封面卡片、可拖动进度条、快进快退 ±5/±10、队列面板、历史面板、多设备 `select`、Wake Lock 防息屏、横屏媒体查询）。
- **后端 `commands.py`**（1519 → 1652 行）：新增 `remote_update_ui` 注册项（前端把队列/历史/播放模式/播完即停同步进 `_remote_ui` 镜像）；`_remote_sessions_state()` 返回扩展了 queue/history/play_mode/stop_after_current；`_remote_action` 扩展 next/prev/mode/stop_after/cast_history/load_folder 走 `remote_command` 事件委派前端，play/pause/stop/seek/volume/mute 原地处理；新增 `_remote_upload`（按 focus 设备投屏）/`_remote_paste`（转后台解析）/`_remote_resolve_poll`（done 时投给 focus）。`_start_services()` 末尾随应用常驻启动遥控器页。
- **`_start_cast` 接受可选 `title`**：手机上传的哈希文件名投屏时用原标题拼 DIDL，界面不再显示乱码文件名。
- **前端**：`src-tauri/src/lib.rs` 新增 `remote_update_ui` 命令（81 条 `#[tauri::command]`）；`src/api/commands.ts` 导出 `remoteUpdateUi` + `RemoteUiSnapshot`（导出 80 个）；`src/stores/cast.ts` 监听 `remote_command` 事件（切集/模式/播完即停/历史重投）、新增 `setupRemoteUiSync()` 去抖推送 UI 快照；`CastController.vue` 遥控器弹窗改为常驻地址展示；locale 各补 2 键（`cast.remoteAlwaysOn` / `cast.remoteNotRunning`，399 键）。

### 验证
- 后端全量 pytest **604 passed / 0 failed**（新增 `test_remote_control.py` 4→10 项、`test_remote_commands.py` 8 项）。
- 前端 `npx vue-tsc --noEmit` 0 错、`npm run build` 通过。
- 端到端真起 `RemoteControlServer`（stub handler）验 `/api/state` 带队列/历史/模式、`/api/paste` 返 task_id、`/api/resolve` 返 done+uri 均正确。
- 两道文档闸门绿：`audit-doc-refs.py` 3949 处可疑 0、`check-doc-freshness.py` FAIL 0 / WARN 0。

### 数字与文档
命令总数 80→81、Sidecar 注册表 73→74、前端封装 79→80；`remote/server.py` 343→713 行、`commands.py` 1519→1652 行；tests 37→38 个 `test_*.py`（41 文件 10127 行）。文档同轮修订：`AGENTS.md`、`docs/架构总览.md`（行数表/命令归属）、`docs/HanCast-Frontend-API.md`（§0 统计表/§7 +1 行）、`docs/HanCast-Frontend-Spec.md`（locale 399）、`docs/故障排查.md`（§5.7 遥控器日志补常驻/上传/粘贴）、`docs/开发指南.md`（测试地图）。全仓 59 处因代码行号漂移的文档引用按 `check-doc-freshness.py` 报的「实际在 [N]」逐条重锚。

### 装端验收（macOS arm64）
- CI run 41598558501 三平台全绿（linux 17m36s / macos 11m29s / windows 21m3s）。dmg sha256 `5acff30272236fa11b6ad610d17106cb47ada79e66c53435989f5f6aeb9fb889`，`hdiutil verify` VALID。
- `tools/install-macos-artifact.sh 2.4.8` 装好（原 2.4.7 移到 /tmp），CFBundleShortVersionString=2.4.8，adhoc 签名。
- `tools/accept-macos-artifact.sh 2.4.8` → **90 PASS / 0 FAIL / ALL PASS**。
- 产物内 `hancast_sidecar/remote/server.py`、`commands.py` sha256 与仓库逐字节一致。
- 装好的产物上真验遥控器页：应用启动后 `[Remote] 遥控器页随应用启动: http://<ip>:8899/r/<token>/` 自动出现在日志（无需先投屏）；`/r/<token>/` 页面 200（18KB）、`/api/state` 返回完整 session/queue/history/play_mode、错误 token 404、`/api/cmd` play 正确返回。

### 未闭合口子
- 真机未验（手机浏览器真开、相册真上传、多设备真投）；判据是源码级 + 端到端自起 server。
- 相册上传依赖手机浏览器支持 `<input type=file accept=video/*>` 走系统相册；iOS Safari 部分版本对超大文件会限流，未做分片。

## v2.4.7 — 2026-11-03

支持「添加本机」——把本机自己也加进设备列表，用于自己投自己（投到本机全屏看，或用另一台手机遥控）。

### 为什么需要
HanCast 本身既是控制端也能当接收端（DLNA 渲染端），但设备列表只认局域网里被 SSDP 发现的机器：本机把自己广播出去的那台常被当成「另一台设备」，多数情况下还被隐藏/忽略。想让「本机 → 本机」可投，得按地址把自己显式登记进来。

### 改动
- **Sidecar**：新增 `add_local_device` 命令（`hancast-backend/hancast_sidecar/commands.py:451 _add_local_device`）——地址由本机 LAN IP + 自己的 DLNA 端口算出（不让用户填），顺手把自己写进 Device Guard 信任列表（自己投自己再弹「未知设备请求投屏」纯属自己吓自己），**不写** `manual_devices`（本机地址每次启动按当前网卡重算，存下来会随 IP 变化变成死记录）。
- **DeviceGuard**：新增 `trust_device(ip, device_info, friendly_name)`（`security/guard.py`），直接放进信任列表、不弹窗；`friendly_name` 可由调用方覆盖，让本机显示成好认的名字。
- **Rust**：新增 `#[tauri::command] add_local_device`（`src-tauri/src/lib.rs:260`），转发 Sidecar。
- **前端**：`AddDeviceModal.vue` 加「添加本机（自己投自己）」按钮（成功 900ms 后自动关弹窗）；`src/api/commands.ts` 导出 `addLocalDevice`（含 mock）；`src/stores/device.ts` 的 `addLocalDevice()` 去重后并入列表；locale 新增 `devices.addSelf` / `devices.addSelfHint`（zh/en 各 +2 键）。

### 数字
- `#[tauri::command]` 79→**80**（`lib.rs:1668-1752`）、Sidecar 注册 72→**73**（`commands.py:144-264`）、`src/api/commands.ts` 导出 78→**79**、locale 键 395→**397**（zh/en 各 397）。
- 后端 37 个 pytest 相关用例全绿（本版未新增测试文件；`add_local_device` 行为依赖真实 SSDP/网卡，判据留真机）。

### 文档同轮修订
- 按 `wc -l` 实测校准：`commands.py` 1519 行、`lib.rs` 1687 行、`commands.ts` 1643 行、`guard.py` 714 行、`device.ts` 248 行、`AddDeviceModal.vue` 273 行。
- 全仓 `文件:行号` 引用按 diff 映射重校（本轮两遍 difflib remap + freshness 报「实际在 [N]」逐条人工修），顺带批量修复了 remap 造成的 85 处**反向行号范围**（`a>b`，例如把起点写大了的反向区间实际是把两端换了个方向）。
- 两道闸门全绿：`tools/audit-doc-refs.py` 合计 3925 处可疑 0；`tools/check-doc-freshness.py` FAIL 0 / WARN 0（22 份文档，硬数字 13 处一致）。

### 装端验收（macOS arm64）
- CI run 41585153134 全绿（macos/linux/windows 三平台）；dmg sha256 `2c8cbb7fd83cdd88466e36a2524a3410769831736b732bd729255e9bc1af08b2` 与 GitHub 声明逐字节一致，`hdiutil verify` VALID。
- `tools/install-macos-artifact.sh 2.4.7` 装好（原 2.4.6 备份到 /tmp）；`tools/accept-macos-artifact.sh 2.4.7` → **89 PASS / 0 FAIL / ALL PASS**。
- 在装好的产物上直接喂 `add_local_device` 给 sidecar：返回本机设备（uuid、LAN IP、自己的 DLNA 端口、`location=http://<lan-ip>:<port>/description.xml`），随后 `get_devices` 能查到它——「添加本机」端到端真跑通。

### 未闭合口子
- 「自己投自己」的**真投**（在本机渲染端真放一集、另一台手机遥控）尚未手动点一遍；本机渲染验证留待日常使用。
- 依赖本机网卡探测出对的 LAN IP（多网卡/VPN 场景下 `_get_local_ip` 选哪张卡可能有分歧，本轮未加选择入口）。

## v2.4.6 — 2026-10-31

用户说「你先把所有开发任务做完，后面再统一测吧」——于是把优化清单剩下的三批（原计划 v2.4.6/2.4.7/2.4.8）一次做完，以一个补丁版发布。四块新能力：投屏队列、播完即停/睡眠定时、手机遥控器页、外挂字幕内封。

### 投屏队列（追加 + 跨重启持久化）
- `src/stores/playlist.ts` 重写（390 行）：新增 `appendItems` / `appendFolder`（追加到现有队列而不是替换）、`setPlayingId`、`stopAfterCurrent` / `setStopAfterCurrent`；每次变更写 `localStorage['hancast.playlist.queue']`，重启后恢复队列与「播完即停」开关。
- `MediaInput.vue`（1926 行）队列面板加「追加文件夹」入口（原来只能整批替换）。

### 播完即停 / 睡眠定时
- `src/stores/cast.ts`：`cast_state_changed` 收到 `stopped` 且进度到结尾时，若 `stopAfterCurrent` 为真则停掉队列（不自动下一集）。
- `CastController.vue`（1103 行）加「播完即停」开关与睡眠定时下拉（15/30/60/90 分钟、取消）；定时到点调 `stopCast`，持久化 deadline，重启后仍生效。

### 手机遥控器页
- 新增 `hancast-backend/hancast_sidecar/remote/server.py`（343 行）：局域网 HTTP 服务，路径带**每会话一次性 token** `/r/<token>/`（`remote/server.py:258` 打印地址），提供页面、`api/state`、`api/cmd`；token 不匹配一律 404。aiohttp 起不来/端口全忙有明确日志。
- 命令 `start_remote_control` / `stop_remote_control` / `remote_status`（`commands.py:268-378` 注册表）；前端 `CastController.vue` 加「📱 遥控器」按钮，显示二维码可选地址。

### 外挂字幕内封
- 新增 `media/subtitles.py`（173 行）：`ffmpeg -i 视频 -i 字幕 -map 0:v -map 0:a -map 1:0 -c copy -c:s mov_text|srt`，mp4 容器用 mov_text、其它用 mkv+srt；**视频不重编码**（-c copy），临时文件保留真实扩展名（`.part.mp4`，否则 ffmpeg 选不到封装器）。产物按「视频+字幕」内容哈希缓存在 `<配置目录>/subtitle_cache/`，同一对文件复用。
- 命令 `subtitle_apply` / `subtitle_status`；`CastController.vue` 加「💬 字幕」按钮，选文件→后台 remux（带进度）→**重投同一台电视并从原进度继续**。

### 数字与测试
- `#[tauri::command]` 74→79（lib.rs:1668-1740）、Sidecar 注册 67→72（`commands.py:144-263`）、`src/api/commands.ts` 导出 73→78、locale 键 375→395。
- 新增 `tests/test_remote_control.py`（68 行，起真的 HTTP 服务打 token/状态/指令）与 `tests/test_subtitles.py`（76 行，命令拼装/容器选择/产物复用，有 ffmpeg 时跑真 remux）；后端全量 **586 passed**。
- `tools/verify-cast-ui.cjs` **30/30**：队列桩补齐新 store API（`setPlayingId`/`setStopAfterCurrent`/`setPlayMode`/`appendFolder`），`CastController` 的秒级 tick 用 `setInterval` 且随卸载清理（原来写成 `window.setInterval`，桩环境没有 `window`，会抛 `window.setInterval is not a function` 并泄漏计时器）。

### 装端验收（2026-10-31，macOS arm64）
- dmg `HanCast_2.4.6_aarch64.dmg` 85,600,687 字节，sha256 `a1fe8f71cb4292fff0bfdbefe359d46279c0a4896090ccc7a86adb710caa55b8` 与 GitHub 声明一致，`hdiutil verify` VALID。
- `tools/install-macos-artifact.sh 2.4.6` 装好（adhoc，`Identifier=com.han.hancast`，原 2.4.5 移到 `/tmp/HanCast_pre_245_112758.app`）；`tools/accept-macos-artifact.sh 2.4.6` → **89 PASS / 0 FAIL / 0 SKIP**。
- 新能力在装好的产物上实测：`remote_status` 返回 `{running:false}`；`start_remote_control` 起页并给 `http://<ip>:8899/r/<token>/`，页面 200、`api/state` 200、`stop_remote_control` success；`subtitle_status` 返回 `idle`；`cast_failure_list` 落在临时 HOME 的 `cast_failures.json`。
- **未做**：真机投屏与外挂字幕真机内封（TCL `192.168.1.13`、Windows `192.168.1.68` 均离线）、Linux/Windows 装端（主机离线）；按用户「后面再统一测」暂留 draft。

### 发布
- 版本 `npm run version:set -- 2.4.6`；发布提交见 tag `v2.4.6` 及其后一次 `docs:` 提交（装端验收记录）。

---

## v2.4.5 — 2026-10-31

承接用户「你觉得还有哪里可以优化和场景增强」清单的第二批（第一批 = v2.4.4）：把「投屏失败」从无痕变成可回看、可预检。动因就是 COMP-005（无后缀直链电视不拉流）——出站整条链路过去只有 DEBUG，出问题只能手搓 SOAP 矩阵。

### 出站动作可观测（面板默认 INFO 就能看到）
- `protocol/dlna.py` 的 `_send_action` 成功分支把响应收成 **INFO 一行**：`SOAP OUT ← <status> | <action> | <device> | <ms>ms`（`dlna.py:1256-1258`）；请求侧仍是 DEBUG（`dlna.py:1184`）。过去只有 DEBUG，面板默认 INFO 一个字看不到。

### 投屏失败台账（与解析失败台账对称）
- 新增 `media/cast_failures.py`（132 行）：「解出来了、也发出去了，但没成功」时记一条——设备 / 阶段 / 错误原文 / 目标地址 / 时间；阶段 `STAGES` = connect / set_uri / play / stop / media_ready / cast。只写本机配置目录 `cast_failures.json`，**不外发、不进日志**（里面是用户投过的地址）；上限 100 条、保留 14 天。
- 新增 Sidecar 命令 `cast_failure_list` / `cast_failure_clear`；后台日志面板新增「投屏失败台账」区（`components/LogsPanel.vue`，中英文案 `logs.castFailures*`）。

### 直链有效性预检 + 历史自动重解
- 新增 Sidecar 命令 `probe_url`（commands.py:1255）：探直链是否还在（过期 / 被 CDN 判废提前暴露）。前端 `MediaInput.vue:601` 在历史条目重投前调用；历史里的 url 条目重投时自动回来源页重解（提示文案 `media.historyDead` / `media.historyDeadHint`）。

### 行号与硬数字
- 命令总数 71 → **74**（lib.rs:1612-1680），Sidecar 注册表 64 → **67**（`commands.py:132-232`），`src/api/commands.ts` 导出 70 → **73**，locale 369 → **375** 键。
- 模块行数（`wc -l`）：`commands.py` 1257 → **1320**、`protocol/dlna.py` 1280 → **1310**、`lib.rs` 1584 → **1617**、`src/api/commands.ts` 1514 → **1591**、`LogsPanel.vue` **489**、`MediaInput.vue` **1901**、新增 `media/cast_failures.py` **132**。

### 验证
- 后端全量 `pytest` **577 passed**（新增 `test_cast_failures.py` 214 行，覆盖台账读写 / 上限 / 保留期 + `probe_url`）；`npm run build` 通过；两道文档闸门绿（`audit-doc-refs.py` 可疑 0、`check-doc-freshness.py` FAIL 0/WARN 0）。

### 装端验收（2026-10-31，macOS arm64）
- dmg `HanCast_2.4.5_aarch64.dmg` 85,669,428 字节，sha256 `fc123f3a644b8bb7bb5bd56c3ba37ef12793351dc9335e71bb32e4c641007030` 与 GitHub 声明一致，`hdiutil verify` VALID。
- `tools/install-macos-artifact.sh 2.4.5` 装好（adhoc，`Identifier=com.han.hancast`）；`tools/accept-macos-artifact.sh 2.4.5` → **88 PASS / 1 FAIL / 0 SKIP**。唯一 FAIL 是 `SSDP 心跳通道: 窗口内一次 multicast 都没有（1 通道 broadcast）`——采样窗口恰好落在本机网卡组播暂时不可用后的广播兜底期（`hancast.log` 10:36:23 `[Errno 65] No route to host（该接口组播不可用，本次运行不再重试）`），20 秒后日志即恢复 `SSDP multicast memberships: 4`、`通道 multicast`；v2.4.5 未触碰 SSDP，属环境/采样时序，非回归。
- 新命令在装好的产物上实测：`probe_url` 返回 `ok=false` + 连接错误（符合预期）、`cast_failure_list` / `cast_failure_clear` 均 success 且落在临时 HOME 的 `cast_failures.json`；产物内 `media/cast_failures.py` 的 sha256 与仓库一致。
- **未做**：真机投屏（TCL `192.168.1.13`、Windows `192.168.1.68` 均离线）、Linux/Windows 装端（主机离线）。

### 发布
- 见 tag `v2.4.5` 指向的提交。

---

## v2.4.4 — 2026-10-30

补齐上一轮记下的两条「单向门」，外加一批卫生类修复与一条真 bug。用户原话：「你觉得还有哪里可以优化和场景增强的功能?」→「可以 很好 按照你的建议全部做下,顺序你自己决定.」

### 两条单向门（此前只能手改配置文件）
- **隐藏设备可恢复**：新增 `HiddenDevicesModal.vue`（组件 21 个），设备列表底部在存在隐藏项时出现「已隐藏 N 台 · 管理」，逐台「恢复」。壳层新增 `unhide_device` / `get_hidden_devices`（`get_hidden_devices` 返回**富化**的 `{udn,name,ip,device_type,online,is_self}`，不是裸 UDN 列表），Sidecar 侧回查 SSDP 并比对 `self_usn` 标出「本机」。
- **手动添加的地址可删**：`AddDeviceModal` 每行加删除按钮，壳层 + Sidecar 新增 `remove_manual_device`（幂等：地址不存在只记 debug、不落盘）。命令总数 68 → **71**，Sidecar 注册表 63 → **64**。

### 测试污染用户真实配置（比清单里任何一条都严重）
- 旧 `tests/test_commands.py` 的 `setUp` 直接 `CommandHandler()`、`tearDown` 调 `cleanup()` → `config.save()`，**每跑一次测试就把用户真实的 `hancast_setting.json` 覆盖一遍**（本机被污染几十轮：`default_device` 变 `"test-id"`、多出 `test_key:"test_value"`）。
- 修法：`tests/conftest.py` 在 **import 任何 `hancast_sidecar` 模块之前**把 `HOME`/`USERPROFILE`/`APPDATA`/`LOCALAPPDATA` 全指到一次性临时目录（`utils/config.py` 的 `SETTING_DIR`、`identity.py`、`logger.py` 都是 import 时定值，只 patch `config.SETTING_DIR` 救不了），三道启动自检兜底；新增 `test_config_isolation.py` 把这件事钉死。现场已把本机被污染的 `default_device` / `test_key` 清掉（备份在 `/tmp`）。

### 卫生类
- **SSDP**：某块网卡组播不可用（`Errno 65 No route to host`）后一次性禁用该 `Sock`，不再每 30s 撞一次、不再刷「同类失败不再重复告警」；顺带跳过点对点隧道（netmask `255.255.255.255`）与链路本地 `169.254.*` 网卡。
- **MPV**：每次退出时 `quit` 命令不可用只记 debug（原来记 ERROR 假红，两天实测 10 条）。
- **检查更新**：`_fetch_github_release` 改用统一 HTTP 客户端（`utils/httpclient.make_session()`），配了代理的用户不再永远查不到更新。

### 一条真 bug
- `media/server.py` 的 `player_safe_suffix` 里 `_looks_like_playlist("", url)` 丢了 mime 参数 ⇒「mpegurl 类型 + 无后缀路径」被兜底成 `.ts`，代理出去是假 TS 播放列表。改为 `_looks_like_playlist(mime, url)`；新工具矩阵抓出来的。

### 验收脚本
- `tools/verify-params-ui.mjs` 的 `spawn` 补 `--no-sandbox --disable-gpu`（受限环境不加会 `sandbox initialization failed` → `GPU process isn't usable` 假崩，此前一直靠临时副本绕过）。
- 新增 `tools/verify-tv-url-suffix.py`（当时是第 57 个 `tools/` 顶层脚本，现 58 个）：投屏直链**后缀门**的纯函数矩阵，钉死白名单/黑名单与 `player_safe_suffix` 回填；`test_tv_url_suffix.py` 补「按 mime 而非仅按路径判 m3u8」用例。

### 验证
- 后端全量 `pytest` **563 passed**（含新增 `test_config_isolation.py` 5 项、`test_device_doors.py` 8 项）；`npx vue-tsc --noEmit` 0 错、`npm run build` 通过；`node tools/verify-cast-ui.cjs` 30/30；`node tools/verify-playlist-advance.cjs` 10/10；`python3 tools/verify-tv-url-suffix.py` ALL PASS。
- 两道文档闸门绿（`audit-doc-refs.py` 可疑 0；`check-doc-freshness.py` FAIL 0/WARN 0）。

### 行号与硬数字
- `commands.py` 1257 行（当时注册表 64 条）、`ssdp.py` 1343 行、`renderer/mpv.py` 662 行、`media/server.py` 706 行、`lib.rs` 1584 行（71 条 `#[tauri::command]`，`generate_handler!` lib.rs:1612-1679）、`src/api/commands.ts` 70 个导出、`stores/device.ts` 228 行、`DeviceList.vue` 257 行、`App.vue` 58 行、locale 369 键。
- 全仓文档的 `文件:行号` 引用按 `git diff` 的 equal 段精确重映射（不机械加偏移），`protocol/*.py`、`commands.py`、`ssdp.py`、`renderer/mpv.py`、`media/server.py`、`lib.rs`、`commands.ts`、`device.ts`、`DeviceList.vue`、`App.vue`、`verify-params-ui.mjs` 全覆盖；locale 引用 `zh-CN.json:348→357` 同批修正。顺带校准两条早于本轮就漂了的模块行数（`media/parser.py` 163→214、`media/rules/jsruntime.py` 761→845）。

### 装端验收（tag 之后补记）
- CI run `41052359324`：linux-x64 / windows-x64 一次通过，macos-arm64 首轮在 `hdiutil: create failed - Resource busy`（runner 资源占用，非代码）失败，`gh run rerun --failed` 后全绿。draft Release 10 项资产齐。
- dmg 用 API asset id 分块下载（12 段）拼接，**sha256 `3d178a1f08d8bc084434bd6f27c4155ea60a342a1a9b4ffff9a0c83649a11920`** 与 GitHub 声明逐字节一致，`hdiutil verify` CRC32 `FDEEECC7` VALID。
- `tools/install-macos-artifact.sh 2.4.4` 装好（`CFBundleShortVersionString=2.4.4`，`Signature=adhoc`、`Identifier=com.han.hancast`，非 linker-signed），`tools/accept-macos-artifact.sh 2.4.4` → **88 PASS / 0 FAIL / 1 SKIP**（SKIP = FFmpeg 下载源需代理，本机直连超时，属环境限制）。
- 产物内 4 份本轮改动的 sidecar 源码 sha256 与仓库逐字节一致（`commands.py`/`media/server.py`/`ssdp.py`/`renderer/mpv.py`）；启动实装 App 后 `description.xml` 200，另起临时 HOME 的 sidecar 探针实测 `get_hidden_devices` / `remove_manual_device` / `unhide_device` 三条新命令均 `success: true`。

### 发布决定与未闭合
- **用户决定（2026-10-31）**：不等 Linux / Windows 主机，直接发布 v2.4.4（`gh release edit v2.4.4 --draft=false`）。原定「真机投一次再 publish」的 DEC-006 边界③由用户本人在此版明确豁免——局域网当时扫不到任何渲染端（TCL/Linux 都离线），无法实投。
- **Linux（192.168.1.68）与 Windows（`Host win`）仍未装端**（ssh 22/10086 与 ping 全超时，多轮复查一致）；用户已表示不再等待，后续两台机器上线时按需补装即可。
- `player_safe_suffix` 的修复由纯函数矩阵 + 装端侧代理链路证明，电视端真实播放仍建议用户下次投 TCL 时留意确认。

---

## v2.4.3 — 2026-10-29

投屏历史从「只能看的记录列表」补成能干活的入口。用户原话：「刚才那个'历史'功能有点废啊，只是个记录列表，能不能给加上更丰富的功能，比如支持点击对应的历史条目然后重新回到投屏流程」。

### 点条目 = 回到投屏流程（不再是点了就投）
- 主区域点击改为 `reuseFromHistory()`：本地文件按**原始路径**重新解析、链接回到**解析来源页**重新解、文件夹重新读出队列并摊开队列面板；之后由用户自己挑设备、改画质，再点「投屏」。
- 行内新增 `▶` 按钮（`castFromHistory()`）= 跳过输入区直接投回当初那台设备。两种意图分开，因为「再投一次」和「拿它当起点换个设备」混成一个按钮必然有一半人不顺手。
- 离线设备的历史照旧保留（历史是账本不是在线列表），只是 `▶` 禁用；主区域点击仍然可用。

### 顺带修掉记账口径里的两个坑
- **本地文件改成记原始路径**：此前只记 media server 那条临时 URL（`http://<本机>:<端口>/media/<hash>.mp4`），程序重启后注册表没了，条目就是条死链。现在 `MediaInfo` 带 `file_path`（`src/types/media.ts`，由 `mediaStore.parseFile()` 补上，后端不回这个字段），历史里存路径，重投时重新解析。
- **链接类记录来源页**：分享链解析出来的直链带签名、几小时过期，所以 `HistoryEntry` 增加 `sourceUrl`，重投优先回来源页重新解；没有来源页才退回当初那条地址。

### 其余
- 同一设备同一内容再投不再产生重复行，改为 `castCount` +1（界面上显示「投过 N 次」）。
- 面板底部新增「清空全部历史」（`clear()` 不带参数），分组头部原有的「清空」只清那一台。
- 回归用例 5 条（`tools/verify-cast-ui.cjs`，25→30）：三条钉入账口径（本地文件记路径、链接记来源页、文件夹记 folder/count），两条直接测真 `history.ts`（次数累加不重复行、单设备 20 条上限与按设备清空）。同时给测试夹具加了 `evaluate(..., globals)` 覆盖点，真 store 才能拿到可控的 `localStorage`。

### 验证
- `npx vue-tsc --noEmit` 退出码 0、`npm run build` 通过；`node tools/verify-cast-ui.cjs` **30/30 通过**；后端全量 `pytest` **549 passed / 0 failed**（本轮未改后端，跑它是为了确认前端契约改动没有越界）。
- 文档：`docs/HanCast-Frontend-Spec.md` §6.6 按实测重写（旧稿把 `entries` 写成按设备分组的 Record、字段名写成 `playedAt`、API 写成 `entriesFor/remove`，都与代码不符），store 表 `history.ts` 行改 126 行；两语言 key 各 353→358。
- **未做真机复核**：这一段全是前端状态机 + localStorage，判据是上面那 30 条；电视侧行为没有变化（投出去的动作与 v2.4.2 一致）。

### v2.4.3 装端落账（2026-10-29，装完才发布）

- **CI**：run `40794894598`，`linux-x64` / `windows-x64` 首轮就绿；`macos-arm64` 第一轮被 GitHub **抢不到 macOS 托管机**直接 cancelled（0 个 step 跑起来，`gh run rerun --failed` 才补上——v2.4.1 同一毛病，第 4 次才成功）。重跑后 draft Release 10 项资产齐。
- **产物校验**：macOS dmg 85,204,121 字节、sha256 `1f25a558a10020384b63076ba3824ef44a22d9fe17b046d4c4eda80f7cf26c20`；Arch pkg 52,439,333 字节、sha256 `68664886c87d4f039ada14e9acfb30504850ee9b7b5d8aa82838d530b5c0f33d`——两者都与 GitHub 声明逐字节一致，`hdiutil verify` CRC VALID。
- **下载**：`release-assets` 对每个连接限速且某些字节区间**反复 stall**（本轮 dmg 的 c06、pkg 的 c01/c08 三段卡在 1.7–3.7 MB 不动）。整段重试无效，最后把卡住的那段再切成 4–6 个子区间单独拉才补齐——这是继 v2.4.1 「追加式续传污染字节」之后的第二个坑，记在这里：**按段覆盖式重下 + 对停滞段二次切分**，不要试图在已有文件上续写。
- **macOS**：`/Applications` 2.4.2 → **2.4.3**（adhoc），`tools/accept-macos-artifact.sh 2.4.3` → **89 PASS / 0 FAIL / ALL PASS**；GUI 起得来、sidecar 在听 8080（`/description.xml` 200）。
- **Linux（cachyos 192.168.1.68）**：`pacman -U` 2.4.2-1 → **2.4.3-1**；装完喂两条命令给 `/usr/lib/HanCast/hancast-sidecar`：`get_settings` 回 `success=true` 且 `version=2.4.3`，`list_screen_sources` 也回得来（`hancast-wlgrab` 与 sidecar 同级且带执行位）。
- **生产发布**：v2.4.3 是当前两机在跑的版本，装端判据齐了就 publish；**v2.4.1 / v2.4.2 的 draft 不再单独发布**（已被 v2.4.3 覆盖，用户装最新的即可）。
- **仍未真机复核**：本轮改动全在前端状态机 + localStorage，电视侧投出去的动作与 v2.4.2 完全一致，所以没有新增电视端判据；历史面板的交互（点条目回到投屏流程、`▶` 直接重投、次数徽标、清空全部）判据是那 30 条 harness 用例，**真机点一遍仍待用户**。

---

---

## v2.4.2 — 2026-10-29（发布提交，队列停止语义修正 + 投屏历史）

**范围**：修 v2.4.1 引入的两个「停止投屏」缺陷，并新增按设备的投屏历史。纯前端改动（`src/stores/cast.ts`、`src/components/MediaInput.vue`、新增 `src/stores/history.ts`、两份 locale），后端与 Sidecar 命令不变。版本 2.4.1 → **2.4.2**（patch）。用户原话：「投屏文件夹后,手动点击停止投屏后又会自动投屏,需要点多次停止投屏才能结束,结束后再选择本地其他文件或者文件夹进行投屏,此时投屏还是之前的投屏文件夹列表.另外,需要添加一个对应设备的投屏历史.」

**修 1：点一次「停止投屏」停不掉，下一集又被投上来**

- **根因**：DLNA 事件流里「一集播完了」和「用户按了停止」都是设备自报 `STOPPED`，`advancePlaylistIfActive()` 一律当成自然播完 → 立刻续投下一集。更糟的是设备回 `STOPPED` 常常**早于** `stop_cast` 的响应，那时本地会话还在，事件照常进续播分支。用户看到的就是「点了停止，电视又自己放起来」，得连点好几次。
- **改动**：`stopCast` 在**发 Stop 之前**给所有目标设备打 `userStoppedDevices` 标记（同时清 `queueAdvancing` 与 `playlist.playingId`）；`advancePlaylistIfActive()` 与 `castQueueItem()` 进来先看标记，命中即放弃；标记在**下一次成功起播**时撤掉（`cast.ts:380`），所以停完再投不受影响。续播前还会再核一遍「设备当前 URI 仍是本队列某一项」，陈旧事件拉不起已停的会话。

**修 2：停止后投别的东西，投的还是上一个文件夹的队列**

- **根因**：`playlist` 是全局单例，停止只清会话不清队列——界面还挂着上个文件夹的列表，再点投屏就照着旧队列又投一遍。
- **改动**：`startCast` 里只要这次起播**不是队列自己发起的**（`opts.fromQueue` 为假）而 `playlist.hasQueue` 为真，先 `playlist.reset()`（`cast.ts:384`）清掉旧队列。

**新功能：投屏历史（按设备记账）**

- 媒体输入区新增「🕘 投屏历史」入口，列出**当前选中设备**投过的条目：本地文件、分享链接/直链、文件夹队列三类（`kind: file / url / queue`）；同一 `device + uri` 再投只提前并刷新时间，不产生重复行；每设备上限 20 条。
- 存 `localStorage 'hancast.cast.history'`（不落 AppData、不经壳层），读回时逐条校验结构，坏数据直接丢弃；只在**投屏成功之后**入账，失败不记账（否则历史里会堆一堆点不动的死条目）。
- 点历史条目即重投：`file` 用存档路径重新解析，`url` 直接投，`queue` 先 `playlist.loadFolder()` 复原队列再投第一项。
- store 数 10 → 11（`history.ts`），两语言各 **353** 个 key（新增 7 个 `media.history*`）。

**验证**：`tools/verify-cast-ui.cjs` **25/25**（新增两条回归用例：`manual stop suppresses the queue auto-advance`、`casting a new item drops the stale folder queue`）。两条都做过**变异验证**——把守卫/清理代码去掉后它们立刻红，说明钉的是真缺陷；第一条按真实时序构造，让设备在 `stop_cast` 响应回来之前发出 `STOPPED`。`npx vue-tsc --noEmit` 0 错、`npm run build` 通过、后端全量 `pytest` 见下。

**未闭合**：真机端到端仍需用户在 TCL 上实投确认（点一次停止即停、停止后改投新媒体、历史面板点击重投）；Windows 那台（`Host win`）当时离线，仍停在 2.3.15。

---

## v2.4.1 — 2026-10-28（发布提交，文件夹投屏两处 bug 修复）

**范围**：修 v2.4.0 文件夹投屏 / 播放队列的两处用户可见 bug，产品逻辑改动仅前端（`src/components/MediaInput.vue`、`src/stores/cast.ts`）。版本 2.4.0 → **2.4.1**（patch）。

**修 1：选了文件夹点「投屏」，不弹「选哪个设备」**（用户原话：「选择文件夹投屏后，点投屏，并不会出现选择要投放到那个设备选项」）

- **根因两个叠加**：① 队列投屏走了 `pickTargetDevice()`——只要存在选中设备或默认在线设备就**静默用默认设备**，不弹选择框；② 就算弹了，队列面板与设备选择弹窗**同为 `z-index:100`**（`Modal.vue:120`，都 Teleport 到 body），DOM 里队列面板渲染在后 → 盖住设备选择弹窗，用户根本看不见可选设备。
- **改动**：`castQueueToTarget()` 改成文件夹/队列投屏**总是弹设备选择框**（多设备场景本就该让用户挑），并在弹框前先 `showQueuePanel=false`，绕开同层 z-index 遮挡；新增 `pendingQueueCast` 标记，`onSelectDevice` 据此决定「选定后投队列还是投单个文件」；取消/点遮罩（`onCloseDeviceModal`）把队列面板还回去，别让用户丢掉已排好的列表。单文件投屏路径不变。

**修 2：播完一集就停，不按设定的模式（顺序/随机/单曲循环）自动续投下一集**（用户原话：「播放一集后就自动停止了，不会按照之前设置的模式…继续自动投屏」）

- **根因**：`cast.ts` 的 `cast_state_changed` 监听里，`stopped/idle` 分支**先**有一条「`prevStatus` 是 connecting/playing/paused 就直接 return」的保护（本意是忽略 DLNA 起播时的瞬态 STOPPED），而自动续播 `advancePlaylistIfActive()` 被放在了这条 return **之后**——自然播完时 `prevStatus` 恰恰是 `playing`，于是永远走不到续播逻辑，队列第一集放完即止。
- **改动**：把「队列续播」判定提到那条保护**之前**——`prevStatus !== 'connecting'` 时先 `advancePlaylistIfActive()`；`nextItem()` 按 `playMode` 返回下一项（sequential 顺序 / shuffle 随机非当前 / repeat-one 重播当前），到队列尾返回 null 交回常规清会话。**connect 阶段的瞬态 STOPPED 仍不接管**（`prevStatus === 'connecting'` 时不续播），避免刚起播就被打断。

**验证**：新增 `tools/verify-playlist-advance.cjs`（把真实 `playlist.ts` + `cast.ts` 转译进隔离 vm、挂组件实例让 `onMounted` 真注册事件监听，断言真实队列推进逻辑，无浏览器无真机）。**6 项全 PASS**；并已用「回退到旧写法」的反证跑过——旧代码该项 **FAIL**（`startCast 次数 1→1`，不续播），新代码 PASS，证明判据确实抓得住这个 bug。`npx vue-tsc --noEmit` 0 错、`npm run build` 通过、`tools/verify-cast-ui.cjs` **23/23**。真机（TCL）投文件夹续播待用户确认。

**未闭合**：真机端到端（选设备弹窗 + TCL 连续续播）需用户在电视端实投确认；本版未改后端，Sidecar 命令与 v2.4.0 一致。

## v2.4.0 — 2026-10-28（发布提交，文件夹投屏 + 播放队列 / TCL 后缀门）

**范围**：本版合并两笔此前未发布的改动 —— ① 投 TCL「投不上」的后缀门修复；② 本地文件投「整个文件夹」+ 播放队列（新功能）。版本 2.3.24 → **2.4.0**（minor），`npm run version:set -- 2.4.0` 刷 7 处契约点。

**修：本机解析成功、投 TCL 电视「点了没反应」，投另一台 Linux 的 HanCast 正常**（现场：抖音分享文案 `https://v.douyin.com/cAS0o-smMyw/`）。

- **根因**：这台 **TCL 85T8G Max** 完全无视 DIDL 的 `protocolInfo`，**只按 URL 路径末尾的扩展名决定要不要发起拉流**——无后缀就连一次 GET 都不发，界面表现为「投不上」。抖音 CDN 直链正是 `…/video/tos/cn/tos-cn-ve-15/<hash>/`（末尾斜杠、无后缀）。B 站直链带 `.mp4` 所以一直正常，Linux 那台用 mpv 不看后缀所以也能播。
- **真机矩阵锤定**（判据 = 服务端有没有出现电视的 GET，用本机可控信源同字节 MP4 对比）：`/ext/test.mp4`、`/ext/test.mp4?vid=1`、`/proxy/a1b2c3.mp4`、甚至 MP4 字节挂 `/proxy/a1b2c3.ts` 都能拉；同在 `/noext/stream?vid=1`（带满 DIDL）**零连接**。排错中被证伪并排除：**不是 IPv6**（本机起 IPv6-only 服务，电视用 GUA 正常拉）、**不是空 DIDL**（带/不带都能播）。⚠️ 同一条抖音签名地址反复投喂约 10 次后会被 CDN 判废，之后读数全部作废——排障必须换可控信源、一次只动一个变量。
- **改动**（`media/server.py`、`media/share_resolver.py`、`models/session.py`）：① `player_ext_ok()` 后缀白名单扩为「HLS 分片 + 交付直链」同一把尺子（无后缀算不合格）；② `player_safe_suffix(url, mime="")` 按 MIME 给代理路径补合规后缀（未知类型兜 `.ts`，字节仍上游原样）；③ `_tv_can_fetch()` 末尾加**后缀门**——不合格的改走本机代理（例外：正文是播放列表却没被 `_playlist_mime` 认出的脏 MIME 维持直链，避免把列表骗成视频文件）；④ 顺带修 `models/session.py` 的 `play()` 丢掉 `mime_type` 的老问题（媒体投屏的 `CurrentURIMetaData` 此前恒为空串）。
- **验证**：新增 `tests/test_tv_url_suffix.py`；`pytest tests/test_tv_url_suffix.py tests/test_share_resolver.py` **81 passed**，后端全量 **543 passed / 0 failed**。真机端到端：真起 `MediaServer` + 真 `ShareResolver` 解析现场文案 → 交付 `http://192.168.1.5:55819/proxy/…mp4`（日志 `直链路径没有播放器可识别的后缀…改走本机代理`）→ 裸 SOAP 投 TCL → `Proxy response: status=206`、`Proxy done: 29646593 bytes forwarded`、电视 `Dur=00:04:55` 且 `AbsTime` 1→13 秒前进 ⇒ **投得动了**。
- **文档**：[故障排查](docs/故障排查.md) 新增 §5.5（含被证伪假设与判据）+ §11 关键字两行；[分享解析规则](docs/分享解析规则.md) §1 补后缀门一句；[架构总览](docs/架构总览.md) 行数表 3 行 + 全仓 `media/server.py|share_resolver.py|session.py:行号` 引用按 diff 映射重校 15 处；两道文档闸门绿（audit 3735 处可疑 0、freshness FAIL 0/WARN 0）。
- **发布**：`npm run version:set -- 2.4.0` 刷 7 处契约点；提交 `64a815c`；tag `v2.4.0`；CI run **40650382734**（macos-arm64 首次因 GitHub 托管 runner 容量排队超时被取消，重跑 `--job` 后成功；windows-x64 / linux-x64 均绿）。
- **装端验收（CI 产物本身，已做，三平台）**：
  - **macOS**：`dmg` 取回后 sha256 与 GitHub 声明 `e5ac4c1d…` 逐字节一致（85,202,584 字节；draft 资产必须走 API + token 取签名 URL，`gh release download` 对 draft 会静默给坏文件）。`tools/install-macos-artifact.sh 2.4.0` 装进 `/Applications`（旧 2.4.0 之外的 2.3.24 移到 `/tmp` 作回滚）。`tools/accept-macos-artifact.sh 2.4.0` → **85 PASS / 0 真 FAIL**；唯一 FAIL 是「旧 sidecar 未退出，跳过 FFmpeg 依赖实测」——沙箱里 `osascript` 被 -10004 拦、退不掉 GUI，属环境限制非产品问题，该缺口用自写临时 HOME 探针手补：`ffmpeg_status{refresh}` 回 `ok=True source=system path=/opt/homebrew/bin/ffmpeg version=ffmpeg 9.0.2`、托管目录落在临时 HOME 内。产物内 `media/server.py` sha256 = `be41bb3c7d9d…` 与仓库逐字节一致，`player_safe_suffix`/`player_ext_ok` 4 处关键字俱在（TCL 后缀门修复确已进包）。
  - **Linux（CachyOS 192.168.1.68）**：Arch 包 `hancast-2.4.0-1-x86_64.pkg.tar.zst` sha256 `96cafdef…` 两端一致；`sudo pacman -U` 装机后 `pacman -Q hancast` = **2.4.0-1**，`hancast_sidecar/utils/config.py` 的 `self.version = "2.4.0"`。
  - **功能实测（装好的 macOS 产物）**：`list_folder_media`（后端命令名 `path` 参数）对含 `第1集/第2集/第10集/花絮.mkv/readme.txt` 的目录返回自然序 **第1集→第2集→第10集→花絮.mkv**、跳过 `readme.txt`、mime 分别 `video/mp4`/`video/x-matroska` ⇒ 文件夹投屏 + 队列排序链路通。
- **未闭合**：Windows（192.168.1.68 之外的 Windows 那台 `Host win`，现 2.3.15）待机器上线再装；现场那个「投不上」的 TCL 仍需用户在电视端真投一次确认可播（本轮只验到代码级 + 后端命令级）。

---

**别人往本机投屏投不上，日志里只有一句 lxml 报错。** 这版把入站 SOAP 信封的容错补上，并让失败自己交代来源；顺带修好一个坏了三个用例的测试桩。

- **现场取证**：`hancast.log` 当天 14:09–14:14 六次 `hancast.dlna.server ERROR: SOAP error: XML declaration allowed only at the start of the document, line 1, column 22`，时间点正对投屏那一刻。**报错的列号能反推报文形态**：libxml 报的列 = 声明真实起始列 + 5，所以 `column 22` = 前面正好 16 个字符。用打包同款 lxml 逐个试出来：**16 个前导空格 + `<?xml version="1.0"?>`** 精确复现；BOM 前缀根本不报错、重复声明报 `column 27`、DIDL 内嵌声明报 `line 2`——据此排除其它形态。
- **旧行为为什么致命**：`DLNAProtocol.call()` 的 `etree.fromstring` 当时**没有 try**，异常冒到 `server.py` 兜底 catch 回一个裸 HTTP 500。动作分发根本没走到，`AVTransport_SetAVTransportURI` 里的 Device Guard 也就没机会弹确认框——用户端「投不上」，本机界面上什么都没发生。
- **改动一 · 容错放行**（`protocol/dlna.py:44-76,628-632`）：新增 `strip_soap_leading_junk()`，只剔**字节级前导**空白与 UTF-8 BOM（循环处理 `BOM→空白→BOM` 交替），正文一字节不动；剔过就打一条 WARNING 点名对端 IP 与被剔字节数。前导空白对根元素解析毫无影响，为它拒掉一次正常投屏是我们自己的事。
- **改动二 · 畸形报文回 SOAP Fault**（`protocol/dlna.py:647-655`）：剔完仍解析不了的回 **Fault 402**（HTTP 仍 200，body 带 `errorCode`/`errorDescription`），控制端至少读得到原因，不再是个裸 500。402 是**最贴近的既有码**——UPnP 没为「信封本身不合法」单独定义错误码。`[0][0]` 也在 try 内，所以「能解析但缺 Body」这类 `IndexError` 一并收进 Fault。
- **改动三 · 兜底日志自带取证**（`protocol/server.py:143,178-192`）：`caller_ip` 提到 `try` **之前**（原先它在 try 内部赋值，早期抛异常就是未定义）；兜底 ERROR 现在带上 **IP + `SOAPAction` + path + 字节数 + body 前 200 字符**。动机就是这一轮：Action/Body 当时只落在 debug，而面板默认 INFO（`logs.tail_mb`），事后既不知道是哪个控制点发的、也不知道它发了什么，只能拿列号反推。正文只截断打印、不整段落盘——DIDL 里可能带 URL 与标题。
- **测试桩的一处坏**（`tests/test_ghmirror.py:134-146`）：`test_ghmirror.py` 三条用例（`test_index_taken_from_mirror` / `test_mirror_failure_falls_back_to_direct` / `test_off_means_no_mirror_request_at_all`）**自 v2.3.20 起就一直是红的**，与本轮投屏改动无关（stash 回基线复跑同样三条）。根因在桩不在产品：`FakeNet` 对 dict 路由只喂 `resp.json()`，而规则包索引那条路 v2.3.20 改经 `_download()` 逐块取字节再 `json.loads`（`jsplugins.py:63-92`）——桩给的是**空 body**，`ValueError` 被当成「镜像这条路走不通」而多退一次直连，`net.calls` 遂与预期不符。修法是 dict 路由同时带 `doc=`（更新检查那条路仍用 `.json()`，commands.py:1192）与真实 JSON 字节。
- **验证**：`pytest` 全量 **522 passed / 0 failed**（新增 `tests/test_dlna_soap_envelope_leniency.py` 12 项，含现场那一例；**tag 之后又补 2 项**——空 Body／非信封的 `IndexError` 路径、以及 Fault 自身必须可解析（`errorDescription` 带 lxml 原文的 `<` `&` `"`），见 `14 项` 的当前状态与本节末尾的「发布后补测」）；真起一台 DLNA server 端到端——现场报文 → HTTP 200 且 `CurrentURI` 落到动作处理器，废文 → 200 + Fault `402`，信封外意外 → 500 且日志带完整取证；`npx vue-tsc --noEmit` 与 `npm run build` 通过；`tools/verify-cast-ui.cjs` **23/23**；`tools/verify-params-ui.mjs`（先起 vite:5199）**ALL PASS**；`tools/build-rule-packs.py --check` 4 个包同步；`tools/audit-doc-refs.py` 3649 处引用可疑 0；`tools/check-doc-freshness.py` FAIL 0 / WARN 0。
- **行号与硬数字**：`dlna.py` +51 行、`server.py` +17 行，全仓 **52 处**（44 个不同引用）`dlna.py|server.py:行号` 引用按 diff 映射换算重校（逐条回读内容自证，不是机械加偏移），其中含 3 处 `caller_ip` 因变量上移而手改。文档同轮补齐：[故障排查](docs/故障排查.md) **新增 §5.4** + 症状索引一行 + §11 关键字表三行；[架构总览](docs/架构总览.md) §5.3 补 Fault 出口一句；[投屏确认](docs/投屏确认.md) §2.2 图示与步骤 1。顺带校准此前**就已**过期的数字（非本轮引入）：架构总览模块行数表 6 行（params 338→402、ssdp 1264→1322、parser 159→163、share_resolver 830→805、rules/base 253→272、rules/declarative 281→289）、AGENTS.md 的 test 数 23→29 与 ffmpeg_manager 1156→1243、ffmpeg_deps 524→541、开发指南 `test_jsplugins` 747→746（既有 off-by-one）。
- **版本**：`npm run version:set -- 2.3.24` 刷 7 处契约点；全仓 19 处校对戳同轮盖到 v2.3.24。
- **装端验收（CI 产物本身，已做）**：`dmg` 从 draft Release 取回后先比对 **sha256 与 GitHub 声明的 `ca192f85…` 逐字节一致**、`hdiutil verify` CRC VALID（85,272,728 字节），再 `tools/install-macos-artifact.sh 2.3.24` 装进 `/Applications`（旧 2.3.23 自动移到 `/tmp/HanCast_pre_2323_*.app` 作回滚），最后 `tools/accept-macos-artifact.sh 2.3.24`：**85 PASS / 0 真 FAIL**。其中产物内 20 份 sidecar 源码的 sha256 逐个与仓库比对全中，含本轮两份——`protocol/dlna.py` `dfcd668ab262…`、`protocol/server.py` `6d3869cdadfe…`。
- **入站容错在装好的产物上真验过**（不是只跑单测）：对 `127.0.0.1:8080` 发那条现场报文（**16 个前导空格** + `<?xml version="1.0"?>` + `GetTransportInfo`），回 **HTTP 200 且是 `GetTransportInfoResponse`、不含 Fault**，动作正常分发；日志同时落 `WARNING SOAP body from 127.0.0.1 带 16 字节前导空白/BOM，已剔除后继续处理`。对照组发纯废文 `not xml at all` → **HTTP 200 + `<s:Fault>` `errorCode=402`**（不再裸 500）+ `WARNING Unparseable SOAP envelope from 127.0.0.1: Start tag expected, '<' not found, line 1, column 1`。
- **没闭合的口子**：① **真机（客厅电视 / 真实手机客户端）未复验**——上面验的是本机对打包产物打报文，TCL 与手机那端仍需实地投一次。② 现场那个控制点**是谁**仍未确认：Action/Body 的取证是这版才有的，旧日志里没有，所以只能确认「16 个前导空格」这一形态、不能点名设备。③ `tools/verify-params-ui.mjs` 的启动参数里没有 `--disable-gpu`/`--no-sandbox`，在受限环境（macOS 沙箱、CI 无显示）里 Chrome 会 `GPU process isn't usable. Goodbye.` 直接崩——本轮是用临时副本补这两个参数才跑通的，**没有改脚本本体**（改验收工具的启动条件属于放宽判据，该由人定）。④ 上一版遗留的「手动添加的设备在界面上没有移除入口」仍未修。

### v2.3.24 发布后补测（同一轮，不改产品代码）

- **补了什么**：`tests/test_dlna_soap_envelope_leniency.py` 由 12 项增至 **14 项**、132 行增至 165 行。两条都是对本轮新代码的边界验证：
  ① `etree.fromstring(body)[0][0]` 的两个 `[0]` 已并入同一个 try——空 Body 或压根不是信封时抛的是 `IndexError` 而非 lxml 语法错，
  漏掉它就等于把「500」换成另一种哑失败；② `errorDescription` 里塞的是 libxml 原文（含 `<`、`"`、`&`），
  **不转义就会产出一个解析不了的 Fault**，控制端连 errorCode 都读不到。四种畸形 body 实测 Fault 自身可解析、`errorCode=402`。
- **重跑全量**：`pytest` **524 passed / 0 failed**（tag 时刻是 522，差的就是新增那 2 项）。两道文档闸门复跑同样绿。
- **为什么 tag 不动**：这两项只加测试，**产品代码一行未改**，所以 tag `v2.3.24` 的 CI 产物内容一致，无需重打 tag 烧版本号。
  因此本节的「12 项」指的是 tag 时刻的提交，当前 main 上是 14 项——这个数字差是刻意的，别把它抹平。
- **同步校准**：开发指南 §5.1 测试表该文件行数 132→165，全目录合计 8893→**8931 行**（32 个文件不变）。
- **跳过没跑的两条判据（不是漏跑）**：`tools/verify-dlna-stop-chain.py` 要求**整体退出 HanCast** 且局域网里有一台在跑的 Windows renderer，
  会在用户使用中抢 8080；`tools/verify-ssdp-cast-gate.py` 会往局域网广播两台假设备、插进正在使用的设备列表。
  本轮没碰停止链路与 SSDP 准入，故不跑；两者都要在用户不在用时做。

### v2.3.24 装端脚本的两处坑（本轮实测，已修）

- **`install-macos-artifact.sh:64` 在 UTF-8 locale 下必崩**：原句 `echo "已安装: $OUT（原 …"` 里 `$OUT` 直接跟全角左括号，
  bash 在 `zh_CN.UTF-8` / `en_US.UTF-8` 下会把 `（` 的字节吞进变量名，`set -u` 当场报 `OUT�: unbound variable`。
  实测复现：`LANG=en_US.UTF-8 bash -c 'set -u; OUT=2.3.24; echo "…$OUT（…"'` → 该报错；`LC_ALL=C` 下反而不报（`LANG=""` 时 C locale 把多字节当独立字符）。
  **危害不在崩本身**——它崩在 `mv`/`ditto` **之后**，包已经装好，只是尾部的 `codesign` 自检没跑到，容易被误读成「安装失败」。
  修法：`$OUT` → `${OUT}`。同类隐患一并扫了 `tools/*.sh` + `scripts/*.sh`，共 **15 处**（`accept-macos-artifact.sh` 3、
  `verify-linux-window-opacity.sh` 8、`verify-windows-artifact.sh` 4），全部改成 `${VAR}`。这些恰好都在**报 FAIL 的那一行**
  上（`say "FAIL … $cmd（…"`），也就是说验收脚本会在最该出声的时候哑掉——与本轮那 15 处相比，`$OUT` 只是第一个被抓到的。
- **`/Applications/HanCast.app` 的「不可写」是误报**：脚本 `[ ! -w "$APP" ]` 分支打
  `FAIL … 当前用户不可写（root:wheel 遗留）… sudo chown -R`，但实测归属一直是 `pavia:staff drwxr-xr-x`，系统权限没问题——
  是 agent 沙箱拦了工作区外写入（连 `sudo` 本身都 `Operation not permitted`）。**别照着那行提示去 `sudo chown`**，那会把归属改坏、
  且下轮装包会重新变成需要提权。对策是以完整权限重跑脚本，而不是改归属。

---

**新功能：本地文件支持投「整个文件夹」+ 播放队列（2026-10-28，同一轮未发布改动）。**

- **入口**：媒体输入区拖放区多一个「📁 选文件夹」按钮（`src/components/MediaInput.vue`）。选中目录 → 弹出队列编辑面板。
- **后端**：新增命令 `list_folder_media`（壳层 src-tauri/src/lib.rs:292，Sidecar hancast_sidecar/commands.py:941，实现 `hancast_sidecar/media/parser.py:27` 的 `MediaParser.list_folder`）。**自然序**（`第2集` 在 `第10集` 前）、只列当前层、跳过子目录/隐藏文件/`._` 资源叉/不支持扩展名、**不探时长**（避免上百集串行 ffprobe 卡死界面）。命令总数 67→68（壳层）/ 62→63（Sidecar 注册表）。
- **前端**：新增 `src/stores/playlist.ts`（Pinia store 第 10 个成员，当时（v2.4.2）共 11 个 store；**v2.4.12 起再加手机镜像 `mirror.ts`，现共 12 个**），管队列状态、勾选子集、拖拽/上下移排序、顺序记忆（localStorage `hancast.playlist.order`，同一文件夹下次复原）、播放模式（顺序/随机/单曲循环）。
- **续播**：`cast.ts` 监听 `cast_state_changed`，设备报 STOPPED 且当前 URI 是本队列项时 `advancePlaylistIfActive` 自动投下一项；换集期间用 `queueAdvancing` Set + 1.5s 窗口吞掉 `Stop` 造成的 STOPPED 抖动，防重复起播。控制器（`CastController.vue`）在队列投屏时显示上一集/第 i/n 集/下一集按钮。
- **i18n**：中英各加一组 `media.*` 队列文案，清掉几个脚手架期写下的未引用 key，两语言各 346 键（原 324）。
- **测试**：新增 `hancast-backend/tests/test_folder_playlist.py` 6 项（自然序/跳过规则/不探时长/空目录/非目录抛错）；`tools/verify-cast-ui.cjs` 给测试隔离环境补了 `@/stores/playlist` 空队列桩，23/23 仍全绿。后端全量 549 passed。
- **仅为本地文件场景**：分享链接解析结果不进队列；单文件投屏仍走原链路。

---

## v2.3.23 — 2026-10-24（本轮发布提交）

**v2.3.22 的 macOS 通知仍然不弹横幅。** 这版做三件事：把 UN 的调用挪到主线程、把授权状态与投递错误落进日志、让每条通知有唯一 identifier。装完必须复验，判据写在下面。

- **对照实验先做，排掉了整条系统链路的问题**：同一时刻 `osascript -e 'display notification …'` 的横幅**正常弹出**（截图取证），所以不是勿扰、不是通知通道坏了；系统设置里 HanCast 是「允许通知 on + 桌面/通知中心/锁屏全勾 + 提醒样式=临时」；把焦点交给 Finder、让 HanCast 不在前台时再触发，仍然 `presented=0`；Info.plist 里也没有 `LSUIElement`。剩下的嫌疑集中在**调用线程与授权状态**这两处。
- **改动一 · 排到主线程**：`notify_os` 现在收 `AppHandle` 并 `run_on_main_thread` 之后再调 UN（src-tauri/src/lib.rs:1120）。UN 的授权弹窗要挂在主的 run loop 上，从 Tauri 命令的工作线程直接调，系统会当成「这个 App 不允许通知」。
- **改动二 · 让它自己说话**：`src-tauri/src/macos_notify.rs` 新增 `log()`，把 `requestAuthorization` 的 `granted`/错误、`getNotificationSettings` 的 `authorizationStatus`/`alertSetting`/`notificationCenterSetting`、以及 `addNotificationRequest` 的 completion 错误，写成与 Python 侧**同一份 `hancast.log`、同一行格式**（`[时间] hancast.notify INFO: …`），所以后台日志面板直接读得到。上一版把 add 的 handler 传成 `None`，等于把唯一的直接证据丢掉了——这轮不再猜。
- **改动三 · 唯一 identifier**：`req.iden` 原本固定成 `hancast-cast`，实测**后一条会顶掉前一条**（通知中心里只剩最新一条，取证时也看到记录数不增反减）。改成 `hancast-cast-<毫秒时间戳>`。
- **判据（真机，别靠眼睛）**：`~/Library/Group Containers/group.com.apple.usernoted/db2/db` 里按 `identifier='com.han.hancast'` 查 `record`，看 `presented` 是否为 1；`delivered_date` 是 Mac 绝对时间，要 `+978307200` 才是 unix 秒；正对照是同机走新 API 的 App（`presented=1` 共 21 条）。触发方式：本机起一个假渲染端（描述文件给最小 UPnP + **AVTransport**，`POST /control` 一律回 500 并 sleep 3s 留时序窗口），手动添加后点投屏。
- **验证**：`cargo check` 通过（objc2 绑定的真实签名一并确认：`getNotificationSettingsWithCompletionHandler` 收 `NonNull<UNNotificationSettings>`，`UNNotificationSettings` **没有** `allowsNotifications`，要用 `alertSetting()`/`notificationCenterSetting()`）；`vue-tsc` + `vite build` 通过；`tools/verify-cast-ui.cjs` 23 条全绿。**本轮改动全是壳层 macOS 分支，前端与 Sidecar 一行没动**；真机是否弹横幅要等装完复验。
- **顺带记下的两个真问题**：① **手动添加的设备在界面上没有移除入口**——`removeDevice` 只挂在投屏确认名单（`guard.ts`），「手动添加设备」弹窗只列「已记住的地址」不给删除，设备卡片的「管理」菜单只有 设为默认/重命名/隐藏；② 上一版漏判的原因是 harness 把 `notify()` 整个 stub 掉，它证明得了「五条失败出口都会调用」，**证明不了 OS 呈现**——这条写进 AGENTS.md 的判据口径。
- **版本**：`npm run version:set -- 2.3.23` 刷 7 处；`generate_handler!` 因命令体变长移到 lib.rs:1612-1679，AGENTS.md 三处计数引用同步重锚。
- **没闭合的口子**：① ~~本轮仍是「未证明能弹」的一版~~ → **装端复验已通过，见下面「装端落账」**；② Linux/Windows 两条路径仍未实测；③ 上面那个「手动设备无法从界面移除」本轮只记录未修。

### v2.3.23 装端落账（2026-10-24 真机，macOS）

- **产物与安装**：`HanCast_2.3.23_aarch64.dmg` 85,189,747 字节、sha256 `6248090a8d888a9e7295e8816985cbb15802c780dc1acfbe89cedccf189a2304`（tag run `40097544475` 的 macOS 产物，`hdiutil verify` 通过）；`tools/install-macos-artifact.sh` 从 **2.3.22 → 2.3.23**（旧包移到 `/tmp/HanCast_pre_2322_213833.app`，`Identifier=com.han.hancast`）。
- **通知真的弹出来了——主线程那一改就是关键**。触发方式：本机起假渲染端（`127.0.0.1:18080`，描述文件给最小 UPnP + AVTransport，`POST /control` 一律 500 且 `sleep 3`），手动添加后点「投屏」，同时把焦点交给 Finder 让 HanCast 处于非前台。连拍 8 帧（每 0.7s 一张）里**第 3 帧（22:06:28）右上角横幅**标题「投屏失败」、正文 `HC-FakeTV-probe：HC-FakeTV-probe 的 DLNA 控制服务返回 HTTP 500：电视端的投屏服务可能已退出，请在电视上打开「多屏互动/无线投屏/DLNA」应用或重启电视后重试`。日志三行同时给出原因链：`requestAuthorization granted=true err=无错误对象` → `通知设置 authorizationStatus=authorized alert=开启 通知中心=开启` → `addNotificationRequest 已接受（id=hancast-cast-…）`。**identifier 唯一化也生效**（每轮 id 不同，不再互相顶掉）。
- **判据更正（重要）**：`usernoted` 的 `record.presented` **不能当判据**——横幅明明弹了，那一列 7 条记录仍全是 0，而对照用的 `osascript display notification` 压根不在 `record` 表里。以后这条一律以**截图连拍**为准，别拿 sqlite 那列说事。
- **窗口前置兜底单独验过**：22:02 那轮先点「关闭」把窗口收进托盘、再触发失败，5 秒后截图里窗口带着红条回到前台。两条路（通知横幅 / 窗口带回前台）各自独立可用；同时发生时（窗口收起 → 我们主动 `setFocus`）macOS 会因 App 变前台而不弹横幅，但用户照样看见原因。
- **装端验收**：`tools/accept-macos-artifact.sh 2.3.23` → **86 PASS / 1 FAIL / 1 SKIP**。那条 FAIL 是**判据自身的问题**不是产品：它取窗口内 `tail -1` 的「通道 X」行并要求是 multicast，而本机 5 块网卡（Tailscale、虚拟机网桥）上 NOTIFY 每轮按网卡轮换，等于抛硬币——已改成「窗口内出现过 multicast 即通过，并打印 multicast/broadcast 分布」。SKIP 是 FFmpeg 下载源 900s 没跑完（线路太慢，非产品问题，需代理时导出 `HC_FFMPEG_PROXY`）。
- **客厅那台电视**中途回到设备列表（之前是睡了，ICMP 也不通），本轮没有拿它做触发，用假设备保证确定性。取证用的假服务、探针设备（`manual_devices` 里那一条，已确认只动这一个键）与临时截图全部清理完毕。

---

## v2.3.22 — 2026-10-24（其 macOS 通知路径由 v2.3.23 继续修）

**v2.3.21 的 macOS 系统通知在真机上根本不弹。** 这版修它，并加一条不依赖系统通知的兜底。

- **实测证据（不是推测）**：装好 2.3.21 后往那台 TCL 投被拒，重复五次，`usernoted` 库里躺着五条 `com.han.hancast` 记录——标题 `投屏失败`、正文 `unknown tcl_mt5879_cn：…HTTP 500…请在电视上打开「多屏互动/无线投屏/DLNA」…`（内容完全对，说明链路走到了最后一米），但 **`presented` 全为 0**，屏幕上也没有横幅。同机正对照：走新 API 的 App 是 21 条 `presented=1`，而这段时间系统自己的横幅（屏幕访问提示）正常弹出——**不是勿扰、不是样式设置**（HanCast 在系统设置里是「允许通知 on + 桌面/通知中心/锁屏全勾 + 提醒样式=临时」）。
- **根因**：`tauri-plugin-notification` 在 macOS 上落到 `notify-rust 4.18` → `mac-notification-sys 0.6.15`，用的是 **`NSUserNotificationCenter`**（macOS 11 起废弃；当前 macOS 只把它存进通知中心，不再呈现）。载荷里那句 `scat.id = "LEGACY"` 就是这条路的签名。**升级插件没用**——已查 2.7.0 的依赖仍是 `notify-rust ^4.18`。
- **修法一 · 壳层直发**：新增 `#[tauri::command] notify_os`（src-tauri/src/lib.rs:1120），macOS 走 `UNUserNotificationCenter`（新模块 `src-tauri/src/macos_notify.rs`：授权只在第一次真要发时问一次、被拒不重试不报错；`RcBlock` 传空 completion handler）。依赖 `objc2 0.6` / `objc2-foundation 0.3` / `objc2-user-notifications 0.3` / `block2 0.6`，**与 tauri 自己在用的同一套版本**（锁里 objc2 就是 0.6.4），不引第二份运行时。**非 macOS 一律回 `Err`**，前端 catch 之后退回插件那条路——Linux 的 DBus（他那台由 quickshell 接收）与 Windows 的 Toast 保留原样。
- **修法二 · 不依赖系统通知的兜底**：`raiseIfHidden()`（src/api/commands.ts:2026）在窗口不可见时 `show()+setFocus()`，把那条红字直接摆到用户眼前；**只在真不可见时做**，避免用户正在别的程序里打字被抢焦点。为此加 capability `core:window:allow-is-visible`。这条同时也是「投屏失败必须让用户看见」这条约束里唯一与 OS 通知实现无关的保证。
- **契约变化**：`#[tauri::command]` **66 → 67**（`generate_handler!` 现读 lib.rs:1606-1673）；壳层就地执行的命令 **9 → 10**（新增 `notify_os`）；转发 Sidecar 的仍是 57 条。
- **验证**：`cargo check` 通过（同时证明 `core:window:allow-is-visible` 是合法 capability 标识、objc2 绑定签名可用：`requestWithIdentifier_content_trigger` 参数顺序是 id→content→trigger，`requestAuthorization…` 的 handler 非空所以必须给 block）；`vue-tsc` + `vite build` 通过；`tools/verify-cast-ui.cjs` 23 条仍全绿（该 harness 把 `notify()` 整个 stub 掉，所以它证明的是「五条失败出口都会调用它」，不涉及 OS 呈现）。**真机端到端复验在装完 2.3.22 之后做**：同一台电视重投被拒 + 窗口收进托盘，看横幅弹不弹、窗口带不带得回来。
- **文档同轮修订**：AGENTS.md（**安全约束第 5 条**改写：macOS 不得用插件发通知 + 窗口兜底 + 实测数字、Rust 依赖块加 objc2 家族、命令计数与 `generate_handler!` 行号重锚、版本行）；docs/架构总览.md（进程图 66 → 67、命令归属 9 → 10）；docs/HanCast-Frontend-API.md（§2 新增 `notify_os` 一行、快速参考表 66 → 67 条并加第 67 行、壳层本地执行计数、头部校对标明「本轮只补这一条链路，其余沿用 2.3.13 取证」）；docs/HanCast-Frontend-Spec.md（capability 清单加 `allow-is-visible`、cast.ts 失败出口补窗口前置、版本行）。
- **版本**：`npm run version:set -- 2.3.22` 刷 7 处。
- **没闭合的口子**：① **macOS 的 UN 授权对 ad-hoc/linker-signed 包是否稳定未判**——我用一个临时 scratch 包（自己的 bundle id）试同一段代码，系统连授权弹窗都没给（`granted=false, "Notifications are not allowed for this application"`），说明那种包不是有效试验载体，只有真机装端能定论；② **Linux / Windows 两条路径仍未实测**；③ `presented` 这套判据没入库成脚本（本轮是手查 `usernoted` 的 sqlite）；④ 未做「点通知唤回窗口」；⑤ 连点多次仍会连弹多条（屏幕投屏那侧按文本去重，媒体投屏这侧没有）。

---

## v2.3.21 — 2026-10-24（已被 v2.3.22 取代其 macOS 通知路径）

一轮只补一件事：**投屏失败的原因要送到用户眼前，而不是只留在看不见的那块屏上**。用户可感知面——窗口收进托盘后往电视投被拒，桌面会弹一条系统通知「投屏失败 / 设备名：电视返回的原文」。没有新能力、没有视觉改动。覆盖的是**五条失败出口**（媒体投屏两条 + 屏幕投屏三条），不是只修用户撞到的那一条。

- **现象与真因**：2026-10-24 用户报「投 TCL 怎么没反应」，实际电视回的是 `HTTP 500 …请在电视上打开「多屏互动/无线投屏/DLNA」`。这条原因 v2.3.20 已经放进首页红条（`src/stores/cast.ts` 的 `lastError`），**但 HanCast 平时收在托盘里**——窗口不在前台时那条红字没人看得见，于是错误「产生了、没送达」。修的是投递，不是采集。
- **五条失败出口进系统通知**：媒体投屏 ① `startCast` 抛错 → `notify.castFailed`（`src/stores/cast.ts:541`）；② 停止未送达（`stop_cast` 的 `control_failed`）→ `notify.stopNotDelivered`（`:478-479`）。屏幕投屏 ③ `start` 被拒或抛错、④ `stop` 未送达、⑤ **会话中途自己死了**（状态事件带 `error`）——三者统一经 `alertScreen()`（`src/stores/screencast.ts:197-203`）发出，调用点在 `:189-211`、`:212-249`、`:285-300`。正文原样带 Sidecar 给的失败原因，前端不改写、不翻译。
  ②与④是同一类坑的另一半：「本机停了、电视还在播」原本也只有红条说得出；⑤ 覆盖「投着投着采集进程退出」这种用户已经走开的场景。同一条 `error` 会被终止与停止各递一次，**按文本去重只弹第一条**（`:45` 的 `lastAlertedError`）；只投给浏览器（没有电视）时正文就是原因本身，不硬凑设备名。
- **接线四处**：npm `@tauri-apps/plugin-notification@~2.4.0`（`package.json:20`）/ Rust `tauri-plugin-notification = "2.4"`，锁到 **2.4.0**（`src-tauri/Cargo.toml:26`）/ `.plugin(tauri_plugin_notification::init())`（src-tauri/src/lib.rs:1320，紧挨着插件链、带一句「窗口收进托盘时红条没人看得见」的为什么）/ capability `notification:default`（`src-tauri/capabilities/default.json:22`）。三平台后端由 `notify-rust 4.18.2` 分派，`Cargo.lock:2259-2268` 可见 `mac-notification-sys`（macOS）+ `zbus`（Linux DBus）+ `tauri-winrt-notification`（Windows Toast）。
  **版本配对是这轮唯一的返工**：第一次打的 tag 在三平台 `Tauri bundle` 步骤全部失败——`Found version mismatched Tauri packages … tauri (v2.11.5) : @tauri-apps/api (v2.12.4)` 与 `tauri-plugin-notification (v2.4.0) : @tauri-apps/plugin-notification (v2.7.0)`。根因是 npm 侧插件会拽着 `@tauri-apps/api` 往上涨（`plugin-notification@2.7.0` 要求 `api ^2.12.0`），而 `package.json` 里 `"@tauri-apps/api": "^2.0.0"` 这种宽范围让它在装依赖时飘到 2.12.4，`Cargo.lock` 的 `tauri` 却仍是 2.11.5。`cargo check`、`vue-tsc`、`vite build` **没有一个会报这件事**，只有 `tauri build` 在 bundle 阶段拒。所以把 `@tauri-apps/api` 收成 `~2.11.1`、通知插件收成 `~2.4.0`（Rust 侧 `2.4`）——**成对改**才对，单改一边照样失败；这条铁律写进 AGENTS.md 的 Rust 依赖块下面。
- **src/api/commands.ts:1658-1660 的三条设计约束**：**权限惰性申请**（只在真要发通知时 `requestPermission()`，投屏路径绝不因申请权限而等待或失败）；**被拒不缓存**（`notifyGranted` 在返回 false 时清空，用户后来在系统设置里放开后，下一次失败还能再问一次）；**动态 `import()`**（浏览器 dev 与没装该插件的旧壳层直接 no-op，界面里那条红条作为兜底仍然存在）。
- **i18n 从 `main.ts` 拆出**（新增 `src/i18n.ts`，19 行；`main.ts` 改成 `import { i18n } from './i18n'`）：store 层也要取文案，反向 import `main.ts` 会把 `main → App → store → main` 绕成循环依赖；`tt()` 是非组件环境的取文案出口。**这不只是通知这一处用到**——以后任何 store 里的用户可读错误都得走它。
- **设备名从哪来**：`deviceLabel()`（`cast.ts:166-170`）先查本机会话、再查设备表、最后退回 device id——首次投屏失败时本地还没有会话，只有设备表里有名字。
- **文案**：zh/en 各 **+3 条 key**（321 → **324**，两侧键集零差异）。
- **测试**：`tools/verify-cast-ui.cjs` 21 → **23**，fixture 现在**同时装配真实的 `cast.ts` 与真实的 `screencast.ts`**（此前只装前者）。新增两条：媒体侧断言「投屏失败发 `notify.castFailed`」「停止未送达发 `notify.stopNotDelivered`」「成功一条都不发」；屏幕侧断言被拒 / 抛错 / 未送达 / 终止事件各发一条、**重复 error 只弹一次**、面板里那句话仍留着。标题、正文里的原因原文、设备名前缀与「浏览器目标不硬凑设备名」都 checked。**变异验过**：删掉 `start()` 里那行 `alertScreen` 后该用例转红（还原用 md5 比过，防的是「测试看着绿但其实什么也没依赖」）。本轮裁剪跑：`vue-tsc` + `vite build` 通过、`cargo check` 通过——后者顺带证明 `notification:default` 是合法 capability 标识（Tauri 构建期校验 capability，写错直接 fail），并且 `sendNotification` 在 `dist/assets/` 里独立成 chunk（动态导入被 Vite 正确切开）。**没跑全量，按既定口径。**
- **文档同轮修订**：AGENTS.md（前端与 Rust 两张依赖表各一行、结构树补 `src/i18n.ts`、**安全约束新增第 5 条**：投屏失败必须进系统通知、权限只能惰性申请且不得阻断投屏、macOS linker-signed 每版换签名身份所以通知授权可能要重给，原第 5 条「规则包沙箱」顺延为 6、项目概述的版本号从滞后的 2.3.19 更正）；docs/HanCast-Frontend-Spec.md（依赖表两行、capability 清单、§8.1 记录 i18n 位置迁移的理由、store 间耦合从「唯一一处」更正为两处、`cast.ts` 与 `screencast.ts` 两行都补上失败出口，且两行的**全部** `:NNN-NNN` 区间按新行号重锚——`screencast.ts` 行数 327 → 现读 349、key 计数 321 → 324 与命名空间 16 → 17）；docs/README.md（索引里 Frontend-Spec 行数按现读 `wc -l` 重锚）；docs/开发指南.md（i18n 等键数从滞后的 278 更正为现读 324）。
- **版本与契约点**：`npm run version:set -- 2.3.21` 刷 7 处（`package.json` / `tauri.conf.json` / `Cargo.toml` / `Cargo.lock` / `pyproject.toml` / `config.py` / `commands.ts` / `settings.ts`）。
- **没闭合的口子（别当成已验）**：① **真机通知横幅未复验**——证据链是「前端隔离用例证明 store 会调用」+「cargo check 证明插件与 capability 成立」+ 一次**因版本配对而三平台全失败**的 tag run（它反过来证明：这道检查只在 `tauri build` 的 bundle 阶段发生，本机三条命令都看不到）。**后续（v2.3.22）**：装端复验做了，结论是**macOS 上根本不弹横幅**——插件走的 `NSUserNotificationCenter` 在当前 macOS 只入通知中心不呈现（五条记录 `presented=0`），所以通知改由壳层 `notify_os` 直发，中间那段「macOS 真弹出、首次 `requestPermission()` 那个系统弹窗长什么样」要装机后往电视投一次失败才算走完（v2.3.20 遗留的「点一次设置 → 解析插件 → 检查规则包更新」同理仍未走）。② **Linux 靠 DBus 桌面通知**：`zbus` 只负责发，**收到发不出去不算失败**——没有通知守护进程时表现是静默无花（界面上仍有红条）。CachyOS 那台已查实**有**：`org.freedesktop.Notifications` 由 quickshell（`qs`，pid 2482）持有，`GetServerInformation` 回 `("quickshell","quickshell","","1.2")`，机器上没有 mako/dunst/xfce4-notifyd，`notify-rust` 直连 DBus 不经 libnotify；**但这只证明「有人接收」，HanCast 自己发出去的那一条有没有落到他桌面仍未复验**。③ **Windows Toast 未实测**（`.68` 那台还没装这一版）。④ **没做「点通知唤回窗口」**——点击回调要 Rust 侧监听 `notification://click-notification`，本轮只在 JS 侧发。⑤ 连点多次投屏会连弹多条通知，未去重、未限流。

---

## v2.3.20 — 2026-10-24（本轮发布提交）

一轮「界面美化 + 并发缺陷清理」，没有新能力，用户可感知面是两件事：**界面换成克制精致的原生工具风**（亮暗两套统一紫色强调色、实色表面、窄窗不再挤掉内容），以及**一批原本会「静默出错」的场景现在要么正确、要么说清楚**。改动分两层，前端 24 个文件、后端 6 个文件。

- **视觉系统重做（不换框架、不引组件库）**：`src/styles/variables.css` 整套重定——亮色主色 `#7056d8`、暗色 `#a58af5`，背景从「半透明 rgba 配系统毛玻璃」改为**实色表面**（亮 `#f6f6f9` / 卡片 `#ffffff`，暗 `#19181f` / 卡片 `#23222b`），文字与状态色按对比度重排，新增 `--danger`、`--on-primary`、`--primary-rgb`。标题栏 32 → **44px**（`--titlebar-height`），圆角/阴影统一到三档。首页加标题区与设备计数徽标，设备卡片改为「图标 + 状态灯角标 + 细边卡」，设置页按分区做细边卡片并在 ≤480/≤380px 改纵排，`Modal` 去掉 `min-width: 520px` 那条超过默认窗宽的下限（历史上 wide 档在 434px 窗口里会横向溢出）。**Linux 仍走不透明窗口**（v2.3.18 的 damage 漏提交结论未动），实色表面反而与它一致。
- **顺手补的可访问性**：`Modal` 打开聚焦对话框、`Esc` 关闭、`Tab/Shift+Tab` 在栈顶弹窗内循环、关闭还焦点（`src/components/Modal.vue:28-78`）；`CustomSelect` 从「只能鼠标点」补上方向键/Home/End/Esc 与 listbox 语义；标题栏四个按钮、设备菜单、媒体输入框补 `aria-label`；全局 `prefers-reduced-motion` 兜底。
- **删掉一件假功能**：音箱卡片上那个勾选框写着「多房同步」但**没有任何后端能力**（纯装饰、`disabled`），v2.3.20 起移除。多设备各自独立播放不等于时钟同步的多房间。
- **前端四个真缺陷**（都是隔离并发用例复现后修的，不是看着像）：① **切到设置页再回来，投屏监听就永久没了**——Pinia setup store 只跑一次，`onMounted/onUnmounted` 绑在**首个调用它的组件**上，首页卸载即 unlisten、返回首页不重跑 setup；现在 device/cast/screencast 三个常驻 store 由根组件持有（`src/App.vue:20-25`），并补了「App 卸载时迟到的 `listen()` 句柄也要立刻 unlisten」这条竞态。② **旧解析结果覆盖新输入**：`media` store 加请求代次，清空/编辑/新解析都会让在途请求失效，慢 A 快 B 不再把 B 盖掉，`reset()` 也不再被迟到的成功包复活；顺带修了降级分支里 `decodeURIComponent` 遇畸形百分号**二次抛错卡在「解析中」**。③ **投屏失败只写 console**：`startCast/pause/resume/seek/切画质/音量/静音` 的失败统一落到 `lastError`，首页与控制器各有一处 `role="alert"` 显示原始原因。④ **进度条拖完就锁死**：解锁逻辑原本写在一个**没人消费的 computed** 里（惰性 getter 根本不执行），改成主动 `watch` + 请求代次 + 5s 兜底；轮询从「async setInterval 可重叠 + `Math.max` 只前进」改成**单飞扫描 + 逐设备操作代次**，向后 seek 不再被旧样本顶回去。另修：系统主题切换后 `applied` 仍缓存旧值导致首次点击主题按钮无反应（`matchMedia.matches` 改响应式 ref）。
- **后端四项并发/阻塞缺陷**（上一轮复查列出、本轮全部落地）：① **慢操作卡住整条命令通道**——规则包索引/下载在 `main.py` 的串行循环里同步跑，Rust 60s 超时只是「不再等这条响应」，后端照样会把包装完，用户看到失败、包却悄悄换了；现在三条慢操作走后台任务（新增 `media/rules/tasks.py`，280 行：单执行零队列、整任务 monotonic 总预算、取消与提交互斥、终态 TTL 600s/上限 16 条），壳层 `run_plugin_task` 轮询（lib.rs:421-465），**Tauri 命令名与前端封装一个都没改**；Sidecar 注册表 **59 → 62**（`commands.py:132-234`）。② **旧轮询误删新会话**——每代轮询一个独立取消令牌兼作代次，回调签名改 `callback(session, event_type, generation)`，处理器在共享注册表锁 `_cast_lock` 下同时校验「映射对象 is 该会话」与「代次仍有效」，自行终止（STOPPED / 连续失败）仍允许递送最后一个事件。③ **媒体与屏幕互相误停**——会话带 `owner`，屏幕通道只登记也只释放自己那份实例；媒体投屏开播前调 `stop_for_device` 让屏幕通道让位并回收 FFmpeg/HLS（不发 SOAP Stop，紧接着的 Play 会替换内容），反向由 `release_session` 回调收尾。④ **启动期间采集失败被吞**——错误回调原本在 `running=False` 时直接 return，首片就绪后、Play 未返回期间 FFmpeg 退出就会「返回成功却没画面」；现在记进 `_pending_error` 由启动路径统一判失败并回滚，回调按会话 id 认人，旧看门狗迟到的报错拆不到新会话。
- **顺手补严的两处数据完整性**：规则包安装改为**暂存目录 → rename 换代**，失败退回旧包（旧实现先 `rmtree` 目标目录再逐个写文件，中途报错就把用户原来能用的包删成半包）；`refresh()` 不再先清空 `_plugins` 再逐个装——那段时间并发解析会看到「一个包都没有」，把正在投的链接判成「没有规则」。指纹与列表读取都忽略 `_` 前缀的内部目录（暂存/备份/缓存）。
- **测试**：新增 `hancast-backend/tests/test_plugin_tasks.py`（10 条：准入互斥、取消在提交前旧包不变、预算跨镜像+直连、close 后不许迟到提交、换代失败回滚、提交后取消不得谎报撤销、重建期间读侧看不到空快照）与 `test_session_poll_generation.py`（代次/取消/终止事件递送）；`test_stop_cast_delivery.py` 补 12 条归属与让位契约；前端新增 `tools/verify-media-theme.cjs`（73）、`tools/verify-cast-ui.cjs`（21）、`tools/verify-app-lifecycle.cjs`（2，编译真实 App/Home 而非用测试自建根组件冒充）。本轮裁剪跑：后端受影响 7 个文件 **234 passed**、前端三脚本 **96 用例**、`vue-tsc` + `vite build` 通过、`cargo check` 通过（未跑全量，按既定口径）。
- **验收判据（打 tag 之前做完的）**：真实浏览器（Vite dev + 项目内建 mock 设备）逐档量过 **346×472 / 434×634 / 800×900** 无横向溢出，中英文设置页与后台参数展开态、下拉键盘选择、日志弹窗边界与焦点回收、屏幕投屏面板、解析 → 投屏控制 → 暂停 → 停止 → 清空全链路；亮暗两张截图入库 `docs/images/ui-native-{light,dark}.png`。装端验收在 tag 之后的落账提交里补。**浏览器验证用的是 mock，不是真机投屏。**
- **文档同轮修订**：AGENTS.md（Sidecar 注册表 59 → 62 与行号重锚、三处数字口径）；`hancast-backend/README.md`（命令数、长任务铁律补规则包任务出口）；docs/架构总览.md（进程图与模块表计数、`commands.py`/`jsplugins.py`/`screencast/*` 行数按现读更正、新增 **§11** 记四项修复状态与验证边界、并更正第 10 条不变量里「版本真源是 `tauri.conf.json`」这句与实现相反的历史描述）；docs/HanCast-Frontend-API.md（三条慢操作改走任务轮询、新增 `plugin_task_start/result/cancel` 三行、错误串与行号重锚）；docs/HanCast-Frontend-Spec.md（生命周期归属、设备卡无装饰勾选、Modal 视口与焦点、主题响应式、样式变量全清单、§10.5/10.6/10.8 重写、i18n 计数 278 → 321）；docs/README.md、docs/开发指南.md、tools/README.md（计数与索引）。本轮又踩到并当场纠正的一件事：新写的文档引用里有 **16 处行号是凭印象写的**，`audit-doc-refs.py` 只验「文件存在 + 行号在范围内」，这类引用会**静默通过**——已用脚本逐条比对「窗口内是否含所述符号」，30/30 指向正确后才提交。
- **Linux 装端（CachyOS，真机）**：`pacman -U` 从 2.3.19-1 → **2.3.20-1**，`-Qkk` **119 全部文件 / 0 变化的文件**，事务锁装前装后都 FREE（没碰他的 yay）；`/usr/bin` 无 sidecar、`hancast-sidecar`(38,653,353 B) 与 `hancast-wlgrab`(568,008 B, mode 755) 同 `libpython3.12.so.1.0` 一层；沙箱 `HOME` 下冻结 sidecar 自报 **2.3.20**、`list_screen_sources` 返回 `capture.wayland=true` + **2 块屏 `wl:DP-2`/`wl:DP-3`** + 麦克风 3 / monitor 3 + `ffmpeg.ok`；随包 helper 在他真 Wayland 会话里 `list` **退出码 0**；GUI `mapped=True` 并 grim 截图成功。当场两条端到端：屏幕投屏推到另一台 HanCast 且对端 `pulling (2 requests from 192.168.1.5)`，以及往一台 TCL 投被拒时 `HTTP 500 …请在电视上打开「多屏互动/无线投屏/DLNA」` **原样出现在首页红条**（本轮新加的失败可见性在真设备生效）。判据细节与 `hyprctl clients -j` 用 `at`/`size` 而非 `geometry` 这个坑记在 [docs/构建与发布.md](构建与发布.md) §6.10。
- **tag CI 与装机**：tag run `40083263351` 五个 job 全 `success`（Resolve version / macos-arm64 / windows-x64 / linux-x64 / Upload to draft Release），draft release `422653392` 资产 **10 项**均带 sha256。本机装的是 `HanCast_2.3.20_aarch64.dmg`（85,261,680 字节，sha256 `a3f47e87a6552734d306266afe9a20212fcae06a020af38b45f49e06978442b4`，与 release `digest` 逐字一致），`tools/install-macos-artifact.sh` 从 **2.3.15 → 2.3.20**（旧包移到 `/tmp/HanCast_pre_2315_181128.app`，归属 `pavia:staff`，`Identifier=com.han.hancast` linker-signed）。装后 `tools/accept-macos-artifact.sh 2.3.20` → **53 PASS / 0 FAIL / 0 SKIP**，含「参数登记表与 v2.3.20 源码逐键一致」「sidecar 自报版本 2.3.20」「`plugin_check_updates` / `plugin_pull` 在打包 sidecar 里已注册」「产物内无 ffmpeg/ffprobe、`ffmpeg_status` 三条已注册」「无 locale 环境下中文登记表原样回来」。运行实例日志尾部 MPV IPC 正常，无 traceback。
- **新链路的首条真机证据（冻结产物）**：直接喂装好的 `hancast-sidecar` 走新任务命令（一次性 `HOME`/`XDG_*` 沙箱，不写用户真实配置）——`plugin_task_start{operation:"plugin_check_updates"}` 回 `task_id`+`pending`，**轮询 2 次落 `done`**，`result` 里 `available=4`（官方索引真拉到了）、`updates=0`（沙箱里没装包，符合预期）；`plugin_remove` 作为 op 被拒并回 `不支持的规则包任务: plugin_remove`；未知 `task_id` 回 `规则包任务不存在或已过期`。这条证明的是**打包进 Nuitka 的 `tasks.py` 与准入/预算/终态语义在冻结产物里成立**，不等于壳层轮询循环已被 GUI 触发过（见下条 ②）。
- **版本与契约点**：`npm run version:set -- 2.3.20` 刷 7 处（`package.json` / `tauri.conf.json` / `Cargo.toml` / `Cargo.lock` / `pyproject.toml` / `config.py` / `commands.ts` / `settings.ts`）。
- **没闭合的口子（别当成已验）**：① **真机投屏未复现这些失败**——四项后端修复的证据全是离线并发用例（假设备/假网络/临时插件目录），电视、手机、真实路由器都没碰过；`_cast_lock` 串行化播控后，慢 SOAP 调用会占住这条锁，理论上仍可能让「同一台电视的另一次操作」排队，只是不再拖垮整个命令通道。② **壳层 `run_plugin_task` 轮询循环本身仍未被 GUI 触发过**——它是编译期证据 + 冻结产物侧的任务命令实测（上一条），中间那段「Rust 发 start → 每 300ms 拿 result → 还原成原返回形状」要在界面点一次「检查规则包更新」才算走完。③ **取消是协作式的**：`requests` 的 socket timeout 不是总计时器，DNS 等待与 QuickJS 执行中打不断，名额要等它自己结束。④ **三平台真实 WebView 观感未测**——浏览器验证跑在 Chromium 内核的 headless shell 上，WebView2 / WKWebView / WebKitGTK 的字体与滚动条表现可能有差；`-webkit-scrollbar` 与 `aspect-ratio` 这类只按既有约定写，未逐平台实测。⑤ 纯 ALSA（无 `pactl`）机器仍拿不到音频设备列表。⑥ 随包 mpv 在 Arch/CachyOS 上仍靠 v2.3.17 的运行时让位，打包策略未决策。

---

## v2.3.19 — 2026-10-18（本轮发布提交）

Linux 装端第三轮，治用户报的两件事：**「linux 上的电脑投屏全部都是黑屏」** 与 **「麦克风、系统声音页都不可用」**（2026-10-17，CachyOS + Hyprland 0.56.2）。用户可感知面：Wayland 会话里屏幕投屏第一次投出**真实画面**、能只投某一块显示器，两个音频下拉里有得选了，选中的设备没声/没权限会**当场说清楚原因**。X11 会话仍走 `x11grab`，Windows / macOS 路径未动。

- **黑屏的根因是采集方式，而且它不报错**：Linux 的视频输入一律 `-f x11grab -i $DISPLAY`，而 Hyprland/sway 的 XWayland 以 `-rootless` 启动——**原生 Wayland 窗口不在 X 的窗口树里**，于是那颗空 root window 被抓得又稳又顺：会话 `ok`、`running` 为真、电视和浏览器都能拉流，日志一个字都不提。量化（同一台机器、同一时刻，`signalstats` 的 YAVG）：`x11grab` **16.03**（纯黑）vs `grim`（wlroots `zwlr_screencopy_manager_v1`）**44.28**（真实桌面）。FFmpeg 侧无解：n9.0.2 的 `-demuxers` 只有 `x11grab` / `kmsgrab` / `fbdev`，没有 wayland，pipewire 抓取要 portal 且官方构建没编；`kmsgrab` 要 DRM master，跟合成器抢独占，桌面会话里起不来。**所以只能自带原生 helper。**
- **修法一 · 随包 Rust helper**：新增 `linux-capture/`（`hancast-wlgrab`，`src/main.rs` 886 行，依赖只有 `wayland-client` + `wayland-protocols-wlr`，**不碰 GTK**）。screencopy 走 SHM 路径把帧按紧凑 BGRA 写 stdout，FFmpeg 以 `-f rawvideo -pixel_format bgra -video_size WxH -framerate N -i pipe:0` 接进**既有 HLS 管线**（`pixel_format` 而非 `pix_fmt`，rawvideo 只认前者）。两个坑都量过：① 帧尺寸必须取 helper 首行 `HDR`，不能取 `list` 的 mode——缩放屏上两者差 scale 倍，`-video_size` 差一点整条流读歪成斜纹，**而且也不报错**；② Linux 的 screencopy 单位是 **output**，所以给用户的可选项是「哪块屏」（`wl:DP-2` / `wl:DP-3`，`screencast/wlgrab.py:218`）而不是「哪个窗口」。
- **修法二 · 拿不到 helper 就失败，绝不退回 x11grab**（`screencast/capture.py:81-107`）：退回等于把这条原始故障再发一遍。前端同步把「开始投屏」置灰，并把 `capture.reason` 写在用户正看着的位置（`src/components/ScreenCastPanel.vue`），三种原因（不在 Wayland 会话 / helper 缺失 / `pactl` 缺失）分开说。helper 定位顺序 sidecar 同级 → `resource_dir` → 包上一级，**且必须真 exec 一次 `list`** 才算可用（`wlgrab.py:124` 逐候选聚合死因，不再只回一句「找不到」）——这是 v2.3.17「随包 mpv 谎报就绪」的同一条教训。
- **修法三 · Linux 音频补齐**：「页面不可用」的真因是 `_list_audio_devices()` 在 Linux **直接返回空表**，界面上两个下拉是空的，不是控件坏了。现在走三层拼装（新增 `screencast/pulse.py`，148 行）：`pactl --format=json list sources` 作权威清单、可读名从 **`pw-dump` 的 `node.description`** 补（PipeWire 在 pactl 的 JSON 里把 `description` 写成字符串 `"(null)"`，只信 pactl 就得到一排 `(null)`）、`pactl info` 的 Default Source/Sink 决定「（当前出声）」标在谁身上。系统声音 = `<sink>.monitor`。
- **打包接线三层，每一层都真的执行一次**：① CI 新步骤 `Build Wayland capture helper (Linux)`（`build.yml:269-290`）在 `linux` 矩阵里 `cargo build --release --locked` → 拷进 `src-tauri/hancast-wlgrab` → `ldd` → **`env -u WAYLAND_DISPLAY` 真 exec 一次 `list`**，要求退出码 **3** 且输出含「连不上 Wayland」（能干净地拒绝就证明二进制可执行、动态库齐全）；② `scripts/check-resources.cjs:223` 新增 `checkLinuxWlgrab()`：helper 必须是**带执行位的文件**且 `tauri.linux.conf.json` 的 `resources` 列出它（`:31-43`）；③ deb 装端冒烟追加 `test -x /usr/lib/HanCast/hancast-wlgrab`（`build.yml:324-325`）并**第二条协议命令 `list_screen_sources`**，要求返回含 `"capture"`（`build.yml:341-351`）——`wlgrab.py` / `pulse.py` 是函数内延迟 import，Nuitka 漏收时第一条 `get_settings` 照样绿。Arch 容器（`scripts/build-arch-pkg.cjs`）在 `pacman -U` 实装后跑同两条命令。
- **测试**：新增 `hancast-backend/tests/test_screencast_wayland.py`（507 行，**30 条**）覆盖 Wayland 门（不在会话 / helper 探不到 / 起不来 / 帧尺寸非法四种失败文案各一条）、`HDR` 优先于 mode、rawvideo 命令形状、双路 `pulse` + `amix`、monitor 与麦克风的静音与缺失判定。生产侧 `_spawn(cmd, use_stdin=…, stdin_stream=…)` 比测试桩宽，`tests/test_screencast.py:398,523` 与 `tests/test_params_commands.py:99` 的 `fake_spawn` 签名同步加宽；两处早期新用例先失败，查明是**生产代码把逐候选死因吞了**，改的是 `wlgrab.py` 而不是放松断言。本轮裁剪跑：`uv run python -m pytest tests/test_screencast_wayland.py tests/test_screencast.py tests/test_params_commands.py` → **108 passed**（未跑全量，按既定口径）。
- **验收判据（真机线，打 tag 之前做完）**：新增仓库脚本 `tools/verify-linux-wayland-cast.py`（368 行），按**产品代码路径** `FfmpegCapture.start_hls` 真起一次会话 → `PASS=14 FAIL=0 SKIP=0`（2026-10-18 00:07，CachyOS 真机）：helper 可用、`wl:DP-2`/`wl:DP-3` 在列、`desktop` 标题如实写主显示器、麦克风 3 条 + 系统声音 3 条 monitor、rawvideo 命令形状、双路 pulse + amix、**分片亮度 95.1 / 105.5（多次落在 59.6–105.5，对照修复前 16.03）**、**10/10 分片带 aac 流**、播测试音时 monitor RMS **−16.3 dB**（空闲 HDMI monitor **−91 dB**）、停止后无残留 `hancast-wlgrab` 进程、`running` 归位。两条判据坑写进脚本与文档：量亮度**不能拿 `seg000.ts`**（`delete_segments` + `hls_list_size=6` 早裁掉了，得在会话存活期间抄当下完整分片）；`astats` 的 `RMS level dB` 行带 `[Parsed_astats_0 @ 0x…] ` 前缀，`startswith` 永远匹配不到。探针 `HOME`/`XDG_*` 全指一次性沙箱，**不写用户真实的 `hancast_setting.json`**、不启停 GUI。
- **文档同轮修订**：AGENTS.md（技术栈屏幕抓取行、结构树 `linux-capture/` + `wlgrab.py` + `pulse.py`、Python 服务表新增 hancast-wlgrab 行、构建顺序 4b 步与手工准备第 3 条、Linux `bundle.resources` 清单、CI「Linux 装端冒烟」扩写 + 「CI 证明不了画面」警示、最后校对 v2.3.19）；docs/故障排查.md（§2 症状索引两行 + 新增 **§6.7**，含对照表与两条探针坑）；docs/屏幕投屏.md（§3.4 / §4.6 / §7.12–§7.14 机制与失败文案）；docs/构建与发布.md（§2.2 构建顺序加 helper 一步、§3.2 资源表加 helper 行、§3.3 Preflight 加第 7/8 条、§4.2 步骤表加 **13b** 并重锚 14–27、§4.3–§4.5 与 §7.1 逐条重锚、新增 **§6.8**）；tools/README.md（计数 49→50 / 55→56、§1.1 与 §2.1 各一行）。本轮另一件必须记账的事：`.github/workflows/build.yml` 因为插入 helper 步骤整体长了 **47 行**，`tools/audit-doc-refs.py` **只验「文件存在 + 行号在范围内」**，四十来条 `build.yml:NNN` 引用因此「行号还在、指的行已经不是那回事」而静默通过——已用 `difflib` 对 `git show HEAD:` 与工作区做逐块对齐后全部重锚。
- **版本与契约点**：`npm run version:set -- 2.3.19` 刷 7 处（`tauri.conf.json` / `Cargo.toml` / `Cargo.lock` / `pyproject.toml` / `config.py` / `commands.ts` / `settings.ts`），`hancast-backend/uv.lock` 的 editable 版本随 `uv sync` 跟到 2.3.19（非 SSOT 契约点，如实记录）。
- **tag CI 与装机（落账在 [docs/构建与发布.md](docs/构建与发布.md) §6.8）**：tag run `39051331015` 五条 job 全 `success`，四条新判据各自留下实测——helper 编译产物 568,016 字节且无 Wayland 自检 `rc=3 out=ERR 连不上 Wayland 合成器…`；Preflight 两行 `ok hancast-wlgrab`（`1 file(s)` / `helper (0.54 MiB, mode 755)`）；deb 装端两条断言未触发 `exit 1`，`List bundle output` 里 deb 与 AppImage 都含 `usr/lib/HanCast/hancast-wlgrab`；Arch 容器产出 `hancast-2.3.19-1-x86_64.pkg.tar.zst`（51,795,822 字节）后 `pacman -U` 实装再 `pacman -R` 干净。draft Release `415952268` 资产 10 项，Arch 那份 sha256 `524a8b04c159e46b47cf5c9e48473c8a350b7a3cfbc856666eb286fd4478f6c6` 与 release `digest` 逐字一致。真机 `pacman -U` 从 `2.3.18-1` → **`2.3.19-1`**、`-Qkk` **118 全部文件 / 0 变化的文件**；`/usr/lib/HanCast/` 下 sidecar 与 helper（mode 755）与 `libpython3.12.so.1.0` 同级、`/usr/bin` 无 sidecar；**在他的真 Wayland 会话（`wayland-1`）里随包 helper `list` 退出码 0** 并列出 `DP-2`/`DP-3` 两块 2560×1440；沙箱 `HOME` 下装端 sidecar 两条命令都 `"success": true`，返回含 `capture{wayland:true, helper:/usr/lib/HanCast/hancast-wlgrab}`、`wl:DP-2`/`wl:DP-3`、3 条 `<sink>.monitor`。装后**没有重跑像素线**（那组 95.1/105.5 属打 tag 前的源码路径），只验到「随包产物在他的合成器上可执行 + 装端枚举给得出屏与 monitor」；`db.lck` 装前装后都 FREE，没碰他的 `yay`/`pacman` 事务。
- **没闭合的口子（别当成已验）**：① **Linux 的窗口级抓取仍未实现**——Wayland 协议不给窗口级 screencopy，screencopy 的单位是 output；X11 会话下的单显示器选择同样未做。② CI 那三条新判据现在**有 tag run 的实测了**（见上一条），但它们仍证明不了画面——构建机没有 Wayland 会话，像素判据只有真机那条线，而装后这轮也只验到「随包 helper 在他的合成器上可执行 + 枚举给得出屏与 monitor」。③ 往客厅电视推流属打扰面，本轮验到「浏览器观看页与 HLS 有画面有声」为止。④ Rust helper 与 `main.rs` 之外的 Rust 侧改动由 CI 三平台构建代验（本机无完整 Tauri 工具链；`cargo build` 在 macOS 上因 `libc::MFD_CLOEXEC` 直接 `E0425`，只能在 Linux 构建）。⑤ 纯 ALSA（无 `pactl`）的机器仍拿不到音频设备列表——此时如实报「没有 pactl」而不是给空下拉。⑥ 随包 mpv 在 Arch/CachyOS 上仍跑不起来，靠的是 v2.3.17 起的运行时让位（装后 stderr 里 `Bundled MPV exists but cannot run, fall back to system` 照旧出现），打包策略本身仍未决策。

---

## v2.3.18 — 2026-10-17（本轮发布提交）

Linux 装端第二轮，只治一件事：**v2.3.17 让窗口活下来了，但界面会「漏桌面」**。用户可感知面：Wayland（Hyprland）下鼠标在界面上划过之后不再出现透明洞，整窗内容始终不透明；Windows / macOS 的毛玻璃观感与行为不变。

- **症状与量化判据**：窗口正常映射、能点能拖，但光标经过的条带变成透明，露出后面的桌面（Hyprland 还带模糊）。判据不靠眼睛——`grim` 抓窗口矩形 → 杀进程 → 同矩形再抓一张裸桌面 → `ffmpeg -pix_fmt rgba` 转 raw → 逐行求平均绝对差。v2.3.17 装机版实测 800×694 的窗口扫一遍光标后 **353/694 行与裸桌面一致**（含 198–287、615–680 两条整带），四次复跑落在 **25%–51%**。
- **根因是 v2.3.17 那条兜底的连带后果**：`WEBKIT_DISABLE_DMABUF_RENDERER=1` 让 WebKitGTK 从 dmabuf 退回**共享图像（SHM）路径**，透明（ARGB）窗口在这条路径上会漏提交 damage 矩形——没提交的那块 surface 保持 alpha=0，合成器直接把桌面透出来。上游 [tauri#14924](https://github.com/tauri-apps/tauri/issues/14924)（记录时仍 OPEN）是同一现象（"persistent ghost pixels from stale SHM buffer regions"）并写明「**The opaque settings window has no issues**」；同一台真机叠加 `WEBKIT_DISABLE_COMPOSITING_MODE=1` 无效，`GSK_RENDERER=cairo`/`gl`、`LIBGL_ALWAYS_SOFTWARE=1` 只治「启动即没」、不治漏提交。**结论：这条环境变量不能撤（撤了窗口起不来），那就只能让窗口不透明。**
- **修法只动窗口属性**：`src-tauri/tauri.linux.conf.json` 补一份**完整**的 `app.windows[0]`（Tauri 平台合并是 RFC 7386，数组整体替换，只写 `{transparent:false}` 等于把 `minWidth`、`dragDropEnabled` 全丢掉），`transparent:false` + 不透明 `backgroundColor` `{22,20,50,255}`。取色理由：暗色主题 `--bg-primary` 是 `rgba(22,20,50,.95)`，取它的等色，所以暗色主题像素级不变；亮色主题下 95% 白叠它是 `(243,242,247)`，与纯白差 12/13/8 个 RGB 单位。`wry` 侧走 `webkitgtk/mod.rs` 的非透明分支 `webview.set_background_color(...)`，`tauri-runtime-wry` 把 config 的 `background_color` 透下去。**Rust、Vue、Sidecar 一行没改。**
- **判据脚本入库**：这轮的一次性手搓探针封成 **`tools/verify-linux-window-opacity.sh`**（自动现读 `XDG_RUNTIME_DIR`/`WAYLAND_DISPLAY`/`HYPRLAND_INSTANCE_SIGNATURE`，按 `class` 从 `hyprctl clients -j` 取矩形，Lua 蛇形扫光标，grim 成对截图，逐行差分，最差一轮占比超 `--max-pct` 即 FAIL）。真机自跑 `--sweeps 2 --workspace auto` → 切到空 workspace 17、窗口 800×900、**两轮各 0/900 = 0%**、`PASS` 退出 0，结束把视图还回原工作区。三条现场纪律写进脚本与文档：装机前 `db.lck` 被他的 `yay -S nyaterm-bin` 占着（21:39 LOCKED → 21:46 FREE），等它自然释放、不删锁不杀事务；**启动前先杀掉已在跑的实例**（Tauri single-instance 让第二个进程只去聚焦旧窗口，不杀就会量到旧窗口所在的工作区）；**背景必须裸桌面**（同一 workspace 上有别的窗口压住矩形就 `exit 2`，不拿它当背景量出假 PASS）；**绝不用 `hl.dsp.window.move`**——它作用于「当前焦点窗口」，本轮取证时误把他正在用的 DSH 窗口挪到别的工作区，已切回原工作区把它搬回（平铺布局随窗口增删自行重排，无数据损失），正确做法是先 `hl.dsp.focus({workspace=N})` 切视图再启动。索引见 tools/README.md §1.1/§2.1/§2.2。
- **顺带排除两个假因**（都留了证据，别照着改）：① 「界面完全显示不全」不是布局裁切——346×472 与 716×472 两种尺寸截图核对过首页，`.device-list__items` 自带 `overflow-y:auto`，设备列表可滚、`解析 / 准备` 可达；② 那条「毛玻璃」不是 CSS 的 `backdrop-filter`——`.media-input__overlay` 只在真拖拽时 `v-if` 存在，`:hover` 没有任何规则把卡片调透。
- **真机装机验收（同一台 CachyOS + Hyprland 0.56.2 / webkit2gtk-4.1 2.54.1）**：`pacman -U` 从 `2.3.17-1` 升到 `2.3.18-1`，`-Qkk` → **115 全部文件 / 0 变化的文件**；同一条光标扫描探针**三次复跑都是 0/694 = 0%**（基线 353/694）；`hyprctl clients` → `class HanCast`、`mapped: 1`；日志里 `Error 71` / `断开的管道` / `Some(127)` 各 **0**，`Found sidecar: "/usr/lib/HanCast/hancast-sidecar"`、`SSDP sock_list count: 1`、抓到 `TCL 85T8G Max-21C9(192.168.1.13)` 与本机 Mac 实例、`Found system MPV: /usr/bin/mpv` → `MPV IPC connected OK`。截图核对整窗无一处露桌面。完整数字与取证方法见 [docs/构建与发布.md](docs/构建与发布.md) §6.7 的「v2.3.18 透明洞复测」。
- **CI 与产物两层各跑一遍**：分支构建 run `39030775070`（手动 dispatch）四条 job 全 `success`、`Upload to draft Release` 按设计 `skipped`，Arch 产物 51,427,440 字节（md5 `f012ac031f88bfcba9f9070dd3c5ddc3`）；**tag `v2.3.18` 构建 run `39035731337`** 五条 job（含 `Upload to draft Release`）全 `success`，draft Release `415822424` 资产 10 项，Arch 资产 `hancast-2.3.18-1-x86_64.pkg.tar.zst` **51,427,471 字节**、sha256 `40766e7fbbfd2884c8ffcfd46c64924bed3d45598101b042b82ae46125f759a0`（与 release `digest` 逐字一致）、md5 `d908727b88990cc462c7e1bb8bcfa19d`，scp 到真机后 md5 一致 → `pacman -U` → `-Qkk` **115 / 0**、`/usr/bin` 无 sidecar、`hancast-sidecar` 与 `libpython3.12.so.1.0` 同在 `/usr/lib/HanCast/`。装端复测用的是**tag 那一份**：`tools/verify-linux-window-opacity.sh --sweeps 3 --workspace auto` → **三轮各 0/900 = 0%**、`PASS`；老判据同轮 `Error 71` / `断开的管道` / `Some(127)` / `error while loading shared libraries` 各 **0**，`SSDP sock_list count: 1`、`Found system MPV: /usr/bin/mpv` → `MPV IPC connected OK`。`Tauri bundle` 步骤能过本身就是证据——`build.rs` 会解析并合并 `tauri.linux.conf.json`，字段名写错这份配置就白改。
- **文档同轮修订**：AGENTS.md（「窗口配置」表加 Linux 覆盖行 + RFC 7386 数组整体替换警告、Wayland 段加透明洞连带后果、最后校对 v2.3.18）；docs/故障排查.md（症状索引加一行 + 新增 **§8.4** + §10.6 加指向 §8.4 的警告 + `main.rs:21-28`→`main.rs:29-36` 重锚）；docs/构建与发布.md（§6.7 加 v2.3.18 复测表、`main.rs` 行号重锚）；docs/HanCast-Frontend-Spec.md（`transparent` 行标注 Linux 例外）；tools/README.md（新脚本登记进 §1.1 分类表 + §2.1 破坏性清单 + §2.2 产物层清单，计数 48→49 条目、`git ls-files tools/` 54→55、顶层脚本 49→50）；AGENTS.md（`tools/` 两处计数 49→50）。全仓 `python3 tools/audit-doc-refs.py`：引用写入后 **3175 处，可疑 0**（本轮落账前 3147）。
- **本轮没做**：① 亮色主题只在真机做了**合成计算**，没做点击核对——`wtype` 这个版本没有鼠标能力（`-m` 是 modifier），`ydotool` 未装，不为一次配色去装输入注入工具；② 随包 mpv 的打包策略（Linux 去随包 / 换静态构建）仍等决策，v2.3.17 的运行时让位照旧生效；③ 往客厅电视真推一路流属打扰面，仍未做。

---

## v2.3.17 — 2026-10-17（本轮发布提交）

Linux 真机（CachyOS + Hyprland）三连崩的修复轮：**装完点图标就没了**这件事从三个独立成因上各修一处，并把「CI 全绿但真机崩」这个盲区补死。用户可感知面：Linux/deb/rpm/AppImage/Arch 五种装端从「双击即没」变成能开窗口，且接收端播放不再对着一个跑不起来的随包 mpv 自报就绪；macOS 与 Windows 行为不变。

- **缺陷一：sidecar 与依赖被装到两个目录 → `exit 127`**。tauri 的 Linux bundler 把 `externalBin` 落 `/usr/bin`、`bundle.resources` 落 `/usr/lib/HanCast`，而 Nuitka standalone 只从**可执行文件所在目录**解析依赖（`libpython3.12.so.1.0` 走 `DT_NEEDED` + RPATH `$ORIGIN`，`lxml/etree.so` 走 Python 层按 exe 同级拼出的绝对路径）。真机取证：`/usr/bin/hancast-sidecar: error while loading shared libraries: libpython3.12.so.1.0`，主程序日志 `[SidecarManager] Process terminated with code Some(127)`。修法只动打包层：`src-tauri/tauri.linux.conf.json` 把 `externalBin` 置空、`hancast-sidecar` 作为 `resources` 首项，`flatten_dependencies(..., copy_executable=True)`（`build_sidecar.py:53,122`）在 Linux 上连 exe 一起提升到 `src-tauri/` 根，安装后 exe 与依赖同在 `/usr/lib/HanCast/`。**Rust 一行没改**：`sidecar.rs:186` 的 `search_dirs` 首选 `resource_dir`，命中即与 `$ORIGIN` 同目录；`current_dir` 那层（`:205,210`）本来就对，只是 `cwd` 救不了 `$ORIGIN`。本机把 CI 出的 2.3.17 产物 `bsdtar -x` 解出来喂 `{"id":1,"cmd":"get_settings","params":{}}` 拿到 `{"id": 1, "success": true, ... "version": "2.3.17" ...}`。
- **缺陷二：Wayland 下窗口起不来 → 协议错误秒杀客户端**。WebKitGTK 2.4x 用 `wp_linux_drm_syncobj_*` 做显式同步，Hyprland 要求 commit 前绑定 acquire timeline，没绑就判违约断连；用户侧表现为「图标点一下，闪都没闪就没」，stderr 只留 `Gdk-Message: Error 71 (协议错误) dispatching to Wayland display.`。2026-10-17 在 gtk4 4.24.1 / webkit2gtk-4.1 2.54.1 / hyprland 0.56.2 上实测 `GSK_RENDERER=cairo`、`GSK_RENDERER=gl`、`LIBGL_ALWAYS_SOFTWARE=1` **全都照崩**，只有 `WEBKIT_DISABLE_DMABUF_RENDERER=1` 稳定存活且仍是原生 Wayland 表面（不必把用户推去 XWayland）。修法：`src-tauri/src/main.rs:21-28` 在 GTK/WebKit 初始化前补该变量，仅当 `WAYLAND_DISPLAY` 存在**且用户自己没设过**时生效（保留手动调试的口子）。判据同机实测：`timeout 20 /usr/bin/HanCast` 修复前 exit **1**、带变量 exit **124**（活到超时）。
- **缺陷三：随包 mpv 在 Arch 上根本跑不起来，却被当成就绪**。`ldd /usr/lib/HanCast/mpv/mpv` 报 **13 条 not found**（`libavcodec.so.60`、`libavdevice.so.60`、`libavfilter.so.9`、`libavformat.so.60`、`libavutil.so.58`、`libbluray.so.2`、`libcdio.so.19`、`liblua5.2.so.0`、`libmujs.so.3`、`libplacebo.so.338`、`librubberband.so.2`、`libswresample.so.4`、`libswscale.so.7`；第一次只 `grep | head` 数出 10 条，`wc -l` 复核更正为 13）——那是 CI 的 **Ubuntu runner** 构建，滚动发行版早已是 ffmpeg 7.x/8.x 的 soname。而 `utils/mpv_manager.py` 第 2 层（随包）**从不验能跑**，直接把路径写成 `READY` 并 `_save_to_config`，于是第 3 层「系统 PATH」永远走不到，装了可用 mpv 的机器反而没播放器。修法取运行时兜底（与 v2.3.11 的 FFmpeg 同一思路）：`:56-63` 对随包候选先真跑一次 `--version`，失败就带 warning 让位系统 mpv。测试 `tests/test_mpv_bundled_path.py` 加三条（能跑时 bundled 仍优先 / 跑不起来落 system / 两者皆无才 NOT_FOUND），`20 passed`（含 `test_params.py`）。打包侧**没动**：既不随包静态 mpv，也不在 Linux 去掉 mpv——同一台机器 `which mpv` 是 **v0.41.0**，与 `env.MPV_TAG` 同版本，说明「让位」这条路是真能落地的。
- **CI 从此查运行时，而不查「文件在不在包里」**：v2.3.16 的四条装端判据全绿却漏掉 127，根因是它们全是存在性断言，而缺陷是**位置关系**。本轮三层补齐——① `scripts/check-resources.cjs:179` `checkLinuxSidecarLayout()`：Linux 上 sidecar exe 必须在 `resources` 里、且不允许留在 `externalBin`；② `build.yml:304-381` 新步骤「Smoke test: sidecar inside deb (Linux)」：`dpkg-deb -x` 解包 → 硬失败若 `/usr/bin/hancast-sidecar` 复现 → `test -x /usr/lib/HanCast/hancast-sidecar` + `libpython3.12.so.1.0` 在场 → **cd 进去真跑一条 `get_settings`**，要求 stdout 含 `"success": true`、stderr 不含 `error while loading shared libraries` / `ImportError` / `ModuleNotFoundError`；③ `scripts/build-arch-pkg.cjs` 的容器验收在 `pacman -U` 实装之后追加同一条协议断言。rpm/AppImage 与 deb 共用同一份 `resources`，布局相同，故解 deb 验一次。
- **`.gitignore` 补齐提升产物**（`git check-ignore` 实测证明此前**没被忽略**）：`src-tauri/*.so`、`*.so.*`、`*.dylib`、`src-tauri/curl_cffi/`（`:57-61, 66`）。`src-tauri/hancast-sidecar` 那行**去掉尾斜杠**（`:70`）——Windows/macOS 上它是 Nuitka dist 目录，Linux 上是提升出来的单体可执行文件，带斜杠只匹配目录，Linux 根产物会露在 `git status` 里。
- **上一轮的两个口子本轮闭合**：v2.3.16 的「① `-Qkk` 不含 GUI 真启动，本轮没有 Arch 实机」——现在有实机、而且是**装机的**实机（`pacman -U` 升级后窗口 `mapped: 1`，判据见下方装机验收）；「② 随包 mpv 的 soname 遗留」降级为「不再谎报就绪」（横幅同步改进 docs/构建与发布.md §6.6）。
- **文档同轮修订**：AGENTS.md（技术栈 MPV 行、MPV Renderer 行加定位顺序与验跑、`bundle.resources` 逐平台清单更正、依赖提升流程改写、运行目录树与「certifi/lxml/charset_normalizer 不在运行目录」那条**已证伪**的旧结论更正为目录形态、Wayland 兼容行与专门段落、构建顺序第 5/7 步、CI 加「Linux 装端冒烟」、最后校对 v2.3.17）；docs/构建与发布.md（§2.2 构建顺序按平台分叉、§2.3 Nuitka 参数与产物表 + 「Linux 为什么改产出目录」、§4.2 步骤表新增 15b 并重锚后续行号、§6.6 加协议判据行、新增 **§6.7 Linux 装端真机取证**九行实测、**装机验收**一节八行 + 真机取证操作纪律、§7 遗留横幅更新、`.gitignore` 表行号）；docs/故障排查.md（症状索引三行 + 新增 **§10.5 / §10.6 / §10.7** + 关键字表三行）；docs/架构总览.md（`mpv_manager.py` 行：205→214、定位顺序与让位）；docs/屏幕投屏.md、rule-packs/README.md（`build.yml` 行号因新步骤整体后移 43 行，逐条重锚）。全仓 `python3 tools/audit-doc-refs.py`：本轮 docs 落账（CI/产物层 + 装机验收两笔）引用写入后 **3142 处，可疑 0**（本轮落账前 3100）。
- **版本与契约点**：`npm run version:set -- 2.3.17` 刷 7 处（`tauri.conf.json` / `Cargo.toml` / `Cargo.lock` / `pyproject.toml` / `config.py` / `commands.ts` / `settings.ts`），`hancast-backend/uv.lock` 里的 editable 版本随 `uv sync` 跟到 2.3.17（非 SSOT 契约点，如实记录）。闸门 `npm run version:sync` 复跑七处全「已是最新」。
- **落账：CI 与真机两侧实测（打 tag 之前做完）**。run **39022840537**（手动 dispatch 到 `feat/js-rule-plugins`，2026-10-17）`Resolve version` / `windows-x64` / `macos-arm64` / `linux-x64` 四条全 `success`，`Upload to draft Release` 按设计 `skipped`。三层新防回归各自第一次执行就绿：Preflight `ok hancast-sidecar -> 1 file(s)`、`*.so -> 4`、`*.so.* -> 1`、`hancast_sidecar/**/* -> 56`、合计 **75 个文件**，布局校验 `ok hancast-sidecar -> exe (36.0 MiB, mode 755)`；deb 冒烟解包后 `/usr/bin/hancast-sidecar` 不存在、`get_settings` 回 `{"id": 1, "success": true, ... "version": "2.3.17"}` → `deb sidecar OK`；Arch 容器出包 `hancast-2.3.17-1-x86_64.pkg.tar.zst` **51,427,251 字节**（49.0 MiB），四条依赖命中、`pacman -U` 真装 **124 包 / 164.37 MiB / 861.84 MiB**、`-Qkk` **115 total files, 0 altered files**、`-Qo` 归属 `hancast 2.3.17-1`、容器内 sidecar `ready 事件已推送` + `应答成功`、三个关键文件 `root:root`、`pacman -R clean`。真机（CachyOS）侧把该产物 `bsdtar -x` 解到 `/tmp` 后**不装机直接跑**：布局三条 ok（该层 12 项），`get_settings` 应答带 `"version": "2.3.17"`、stderr 61 行里 shared-lib / ImportError / Traceback **0 次**；`WAYLAND_DISPLAY=wayland-1 timeout 30 .../usr/bin/HanCast` → **exit 124**、`Error 71` **0 次**、`断开的管道` **0 次**、`resource_dir` 与 `Found sidecar` 同层、`MPV IPC connected OK`；`check_mpv` → `{"status":"ready","path":"/usr/bin/mpv","source":"system"}`（随包那份被 `--version` 拒掉并让位）。对照：CI 的 deb 冒烟里是 `"source": "bundled"`——构建机上随包 mpv 本来就跑得起来，不构成反例。数字更正一处：随包 mpv 的缺失 soname 首轮记成 **10 条**（`grep | head` 截断），`wc -l` 复核为 **13 条**，AGENTS.md / 故障排查 §10.7 / 构建与发布 §6.7 同轮改掉。
- **装机验收（tag 之后，同一台 CachyOS 真 `pacman -U`）**：包从 tag run 39025264710 的 artifact 拉取（**51,427,252 字节**，md5 `38a093f00b970bd0ae4618b03bd59f9b`；与分支 run 的 51,427,251 差 1 字节，仍是 `zstd -T0` 非确定性），scp 后 md5 一致。`sudo pacman -U --noconfirm` 从 `hancast 2.3.16-1` 升级成功（`全部安装大小 147.52 MiB / 净更新 0.01 MiB`，依赖早在场；snapper 钩子快照 173→174）；`pacman -Q hancast` → `2.3.17-1`，`-Qkk` → **115 全部文件，0 变化的文件**；**旧的半份产物 `/usr/bin/hancast-sidecar`（38M）随升级消失**，`/usr/lib/HanCast/` 12 项与 exe 同级。装端真跑：`timeout 30/40/45 /usr/bin/HanCast` 三次全 **exit 124**，`Error 71` / `断开的管道` / `Process terminated with code Some(127)` **各 0 次**；`hyprctl clients` 里 `Window … -> HanCast: mapped: 1 / hidden: 0`（日志 `窗口尺寸: 630x472 px`，读的是他的 `window_config.json`）——「点图标什么都没发生」在装机路径上确实是没了。mpv 与发现同机成立：`Bundled MPV exists but cannot run, fall back to system` → `Found system MPV: /usr/bin/mpv` → `MPV IPC connected OK`；`SSDP started … sock_list count: 1` 并 `Found device via M-SEARCH: TCL 85T8G Max-21C9(192.168.1.13:16418)`。**tag 那一次 CI 逐条复现**（四条 success + `Upload to draft Release` 执行），draft `v2.3.17` 资产实测 **10 项**、第一行就是这个 Arch 包，`build.yml:757` 的 tag-gated glob 连续两版命中。过程插曲：第一次想装时被 `/var/lib/pacman/db.lck` 挡住（他自己的 `yay -Syyu` 跑了 55 分钟正在升级系统），**没删锁也没杀他的事务**，改用解包直跑先拿产物层证据；他升级完机器 18:28 重启（`/tmp` 是 tmpfs，解包目录随之消失，两段测量互相独立），锁自然释放后才装机。**装机后重启复查（19:19）**：在同一个 Hyprland 会话里重跑 `/usr/bin/HanCast` → `mapped: 1` / `hidden: 0`、`SSDP bound to port 1900` + `sock_list count: 1`（先前那次 `Errno 98` 的 AppImage 已在场外）、`Found system MPV: /usr/bin/mpv` → `MPV IPC connected OK`（`ps -C mpv` 证实跑的就是系统那份）、三条崩溃特征各 **0**。同一次复查顺手清掉一处**我自己留下的污染**：重启前那次裸 sidecar 探针把 `/tmp/hancast-v2317-layout-probe/mpv/mpv`（`source="bundled"`）写进了他的 `~/.config/hancast/hancast_setting.json`，而 Sidecar 命令表里没有清除该键的入口，只能备份后手改 JSON——操作纪律写进 docs/构建与发布.md 的装机验收节。
- **没闭合的口子（别当成已验）**：① **真实投屏播放没在 Linux 装端跑**——往客厅电视推流属打扰面，本轮只验到「装端能抓到那台电视」（§6.3 的完整链路留给下一次或他自己点）。② 那次解包运行里 `SSDP bind error: [Errno 98]`（1900 被本机另一个 HanCast AppImage 占用）是环境冲突，装机运行已 `sock_list count: 1`。③ Rust 侧只改 `main.rs`，本机无完整 Tauri 工具链，编译由 CI 三平台构建代验（两轮全绿）。④ Arch 用户若系统里也没有 mpv，接收端仍不可用——只是从「谎报就绪」变成如实 `NOT_FOUND`。⑤ 随包 mpv 的打包层未动（静态 mpv / Linux 去捆绑两条更重的路留给决策）。⑥ 产品未变的两台 Windows 测试机按惯例豁免。

---

## v2.3.16 — 2026-10-16（本轮发布提交）

GitHub CI 现在能打出 Arch 装得上的包：Linux 矩阵项在 tauri bundle 之后补一步，产出 `hancast-<版本>-1-x86_64.pkg.tar.zst` 并在同一次容器调用里真装真验。产品行为零变化（非文档 diff 只有 `scripts/build-arch-pkg.cjs`、`.github/workflows/build.yml` 与 8 处契约点的版本串）。

- **为什么必须后处理**：tauri-bundler 根本没有 Arch 后端——上游 crate 的 `src/bundle/linux/` 下只有 `appimage/`、`debian.rs`、`rpm.rs`（不在本仓，`build.yml:538-540` 注释记录了这个事实），所以 `--bundles deb,rpm,appimage` 里**加不出** pacman 认的格式。补的步骤排在 `Tauri bundle` 之后（`build.yml:544-546`，`if: matrix.runner-os == 'Linux'`），**故意不加 `continue-on-error`**：这一步静默失败等于 Linux 少一个格式，用户只能去翻 AUR，宁可让 CI 红。
- **输入直接复用 deb**：不重拼安装树，解 `bundle/deb/HanCast_<ver>_amd64.deb` 里的 `data.tar.gz`（那就是 tauri `debian::generate_data` 的产物）进 `$pkgdir`（`build-arch-pkg.cjs:162-163`）。自己按 `bundle.resources` 的 glob 重排等于复刻那份布局逻辑，以后改了 glob 不会同步报错，只会打出一个缺文件的包——**deb 对了包就对了**。License 单独 `install -Dm644` 到 `/usr/share/licenses/$pkgname/COPYING`（`arch-pkg` 硬要求，`:168`）。
- **元数据交给 makepkg，不手写**：容器内 `makepkg -f --nodeps --skipchecksums --noextract`（`:217`），`.PKGINFO`/`.MTREE`/`.BUILDINFO` 由 Arch 自己的工具链生成。手写最坏的后果不是装不上（装不上看得见），而是 `pacman -Qkk` 永远报「missing MTREE data」这类**静默劣化**。两个 flag 坑：`--nodeps` 是给构建期依赖检查用的（本包 `package()` 只搬运，gtk/webkit 不在场也正常），装端验不验依赖另有判据；`--noextract` **不会把 source 拷进 `$srcdir`**，所以 `package()` 里显式在 `$srcdir`/`$startdir`/`$SRCDEST` 三处定位 deb（`:151-157`），否则 `bsdtar: Failed to open '/work/src/HanCast.deb'`。
- **依赖名逐条映射，名字靠查不靠猜**：`libgtk-3-0→gtk3`、`libwebkit2gtk-4.1-0→webkit2gtk-4.1`、`libayatana-appindicator3-1→libayatana-appindicator`，再加 Arch 侧要显式写的 `hicolor-icon-theme`（deb 靠 dpkg trigger 隐式满足）（`:69-75`）。照抄 deb 包名是最常见的翻车方式——`libwebkit2gtk-4.1-0` 在 Arch 仓库里不存在，装的那一刻才炸；verify 阶段用 `pacman -Si` 逐条真查（`:232-237`）。
- **非特权构建**：makepkg 拒绝以 root 跑，容器里 `id build || useradd -m -u 1000 build`（`:197`）再 `su - build`；`.PKGINFO` 里的 `packager` 靠 `~/.makepkg.conf` 的 `PACKAGER`，不设就是 `Unknown Packager`；压缩档 `COMPRESSZSTD=(zstd -T0 -19)`（`:210`，与官方包同级，`ARCH_ZSTD_LEVEL=12` 可降做本地冒烟）。
- **验收内建在同一条命令**（`--no-verify` 才跳；本地与 CI 同一入口，判据表见 [docs/构建与发布.md](docs/构建与发布.md) §6.6）。**CI run 38923996592 / linux-x64 全绿实测**：出包 `hancast-2.3.16-1-x86_64.pkg.tar.zst` **51,418,890 字节（49.0 MiB）**，`.PKGINFO` 记 `pkgver = 2.3.16-1`、`size = 154,682,352`、`license = GPL-3.0-or-later`、`depend` 四条、`packager = HanCast CI <lanzeweie@foxmail.com>`、makepkg 7.1.0 + fakeroot 1.37.2；`pacman -Si` 四条依赖全命中（gtk3 `1:3.24.52-2`、webkit2gtk-4.1 `2.54.1-1`、libayatana-appindicator `0.6.1-1`、hicolor-icon-theme `0.18-1`）；`pacman -U` **真装**：**124 个包、下载 164.36 MiB、装完 861.84 MiB、约 11 秒**；`pacman -Qkk hancast` → **115 total files, 0 altered files**（`.MTREE` 与落盘字节一致）；`/usr/bin/HanCast`、`/usr/bin/hancast-sidecar`、`/usr/lib/HanCast/mpv/mpv` 属主都是 `root:root`（`:259` 断言）；四条存在性 ok（sidecar 可执行、捆绑 mpv、`.desktop`、license）；`pacman -Rn hancast` → `ok pacman -R clean`。产物落 `bundle/arch/`，随 `dist/` 进合一 artifact `bundle-HanCast-2.3.16-linux-x64`（354,334,288 字节）与拆分 artifact `HanCast-2.3.16-linux-x64.pkg.tar.zst`（zip 51,369,933 字节），release 上传 glob `artifacts/**/*.pkg.tar.zst`（`build.yml:757`）。
- **`pacman -U --nodeps` 是个假开关（实测更正）**：本以为能跳过依赖解析，pacman 7.1 的 `-U` 照旧 resolve 并安装 124 个包。既然跳不过就去掉 flag，把这件事**当证据用**——Depends 不但名字存在，还真的能被解析并装进系统（`:27-30,240-241`）。此前所有「不会拉依赖」的注释与文档措辞同轮改掉。
- **第一次 CI 失败是清理 bug，不是包**：run 38919966019 出包与装端四条全绿，红的在最后一行——宿主侧 `EACCES: scandir '/tmp/hancast-arch-2.3.16-XXXXXX'`。容器里为了跑 makepkg 把 bind mount 的暂存目录 chown 给了 uid 1000，而 runner 上的宿主 uid 不是 1000，**脚本删不掉自己造的目录**。修法：`docker run` 传 `-e HOST_UID/-e HOST_GID`（`:325`），容器内 `trap restore EXIT` 把属主还原并放开读权限（`:198-202`）；挂 EXIT trap 而不是只放在成功路径，是因为构建失败时同样得把目录还给宿主，否则连失败诊断都读不到。本地按同一路径复现：失败退出后暂存目录是 `drwxr-xr-x pavia wheel`，可读可删；复跑即绿。
- **本地能验到哪一步（Rosetta 天花板，别把本机绿色当成装过）**：Apple Silicon 上这是 x86_64 容器走模拟，pacman 7 的下载沙箱固定报 `error restricting syscalls via seccomp: 22` → `switching to sandbox user 'alpm' failed`，`pacman -Sy` 第一步就失败；`--security-opt seccomp=unconfined`（`:321-322`）解不开——模拟层不允许在已有过滤器上再收窄，不是 Docker profile 的限制，而 `archlinux/archlinux` 也没有 arm64 变体可绕。所以本机只验到出包与归档层：v2.3.15 的 deb 出包 51,420,759 字节、`.PKGINFO`/`.MTREE`/`.BUILDINFO` 齐、归档内 118 个条目记录的属主全是 `root:root`、`.MTREE` 83 个带摘要条目抽检 5 个（HanCast / hancast-sidecar / mpv / `.desktop` / COPYING）SHA-256 全中，包内清单减 MTREE 清单为空。**同一版本本机与 CI 的字节数差在 KB 级**（本机 51,420,790 vs CI 51,418,890）：`zstd -T0` 的多线程分块随核数变，不是内容差异。
- **镜像选型两处实测**：默认 `ghcr.io/archlinux/archlinux:base-devel`（`:40-48`）。① ghcr 而非 docker.io：同名 tag 内容逐字节相同（config digest `sha256:689ecdd6…`，层 `db96cd089ee2` + `db0a66162ecf`，2026-10-16 核对 manifest），但 docker.io 对匿名拉取有配额，共享 runner 出口 IP 撞上限会**连带整条 Linux 构建失败**；② base-devel 而非 `:latest`：makepkg 要 fakeroot，fakeroot 在 base-devel 里，纯 latest 进来先得 `pacman -Sy base-devel`（多一次联网、多一个失败面），脚本仍保留缺 fakeroot 时现补的兜底（`:180-183`），所以 `--image …:latest` 也能跑。换源走 `ARCH_PKG_IMAGE`（环境变量优先，CI 一处改全局）或 `--image`。
- **临时落点守 v2.3.15 政策**：即抛的暂存目录走**显式** `/tmp` 路径（Windows 才落 `os.tmpdir()`）并由脚本自清（`:288-293,347-348`），不留 `--keep-stage` 之外的第三处落点。本轮另清掉上一轮尺寸调查留下的临时物：`/tmp/hc-arch/` 的三个镜像 tarball（721 MB → 151 MB）与 brew 装的 `squashfs` 4.7.5（`unsquashfs` 只为读那个 AppImage 而装，无其他 formula 依赖）。
- **文档同轮修订**：AGENTS.md（`scripts/` 清单加 `build-arch-pkg`、完整构建顺序多出 Linux 专属第 7 步、CI 矩阵 Linux 产物加 `.pkg.tar.zst`、最后校对 v2.3.16）；README.md / README_en.md（badge 加 `pkg.tar.zst`，下载段点名 Arch 产物名与 `sudo pacman -U <包文件>` 装法）；docs/构建与发布.md（§4.1「无 Arch 后端」事实 + 镜像选型、§4.2 步骤 19 行、§4.3 产物名与 artifact 表、§6.6 四条判据表 + 本机/CI 两段实测）；docs/README.md（索引行加「含 Arch 后处理」，全表行数按实测重刷）。
- **tag 那一次跑复现了全部验收，release glob 也闭合了**：run 38927743540（push tag `v2.3.16`，三平台 + `Upload to draft Release` 全绿）步骤 20 与分支上那次逐条一致——出包 51,418,873 字节（与 run 38923996592 的 51,418,890 差 17 字节，正是 `zstd -T0` 非确定性的量级）、四条 `pacman -Si` 命中、124 包 / 164.36 MiB / 861.84 MiB、`-Qkk` **115 total files, 0 altered files**、`-Qo` 归属本包、三个关键文件 `root:root`、四条存在性 ok、`-Rn` 干净。**draft Release v2.3.16 的资产清单实测 10 项**，第一行就是 `hancast-2.3.16-1-x86_64.pkg.tar.zst` 49.0 MiB（其余：dmg 80.9 / exe 65.3 / deb 51.9 / rpm 51.9 / AppImage 186.8 MiB + 4 个规则包 zip）——tag-gated 的 `artifacts/**/*.pkg.tar.zst` glob（`build.yml:757`）不再是未执行过的假设。
- **没闭合的口子（别当成已验）**：① `-Qkk` 验的是文件字节与属主，**不含 GUI 真启动**：装完在 Arch 真机上开起来、托盘与 WebKit 渲染是否正常，本轮没有 Arch 实机。② 捆绑的 `usr/lib/HanCast/mpv/mpv` 是把构建机 apt 那份**二进制单拷**进包的（`build.yml:201-217` 不拷它动态依赖的 `libav*`），soname 不同的发行版上可能起不来——deb/rpm 同病，不是 Arch 引入的回归，§6.6 有横幅。③ 产品二进制本轮未变，`.68` Windows 装机复测按惯例豁免。

---

## v2.3.15 — 2026-10-16（本轮发布提交）

纯工具与文档轮：产品行为零变化（非 `tools/`／文档面的 diff 只有 8 处契约点的版本串，`npm run version:set 2.3.15` 刷入）。主题是把临时文件落点全仓收成二选一（`/tmp` 或仓库根 `.tmp-win/`），另修一处文档体检的存量误报。

- **落点政策（用户定死，不许第三处）**：要留给人复看的证据（截图、探针 dump、失败样本、测试媒体）写 `.tmp-win/`（`.gitignore:106` 忽略；可见、每轮清）；只活在本次运行里的即抛件（chrome profile、测试 HLS 素材、备份目录、scp 中转文件）走 `/tmp` **显式路径**，且必须由脚本自己清（bash `trap`／python `finally`+`atexit`／node 退出前删）。此前一批脚本用裸 `mktemp`（默认落 per-user `$TMPDIR`）或 `tempfile.gettempdir()`，落点随环境变量漂移——`$TMPDIR` 是 `/var/folders/…` 随机路径，用户找不到、系统也不回收，本轮清零。
- **「系统会清」是错误假设（有实测）**：macOS 的 `/tmp` 清扫只吃「>3 天的普通文件 + 空目录」——`.app` 这类目录包要分多轮才啃得动、socket 永不回收，等于不回收（2026-10-15：`install-macos-artifact.sh` 的 184M 回滚包在「系统会自行清扫」的错注释下躺满一天原样；同轮清掉的存量还有 81 个孤儿 mpv（ppid=1、全 idle、约 1.1GB RSS）与 426 个 socket 死文件，`/private/tmp` 306M → 24K）。`install-macos-artifact.sh:44-51` 因此加**装包前自清历轮回滚包、只留本次一份**（`[ "$old" = "$ASIDE" ] && continue` 跳过本次），`:63` 的错注释同轮改掉；三场景实测（无匹配不误杀／多份全清／只剩本次原样）。
- **`tools/` 25 个脚本逐个改**（7 `.sh` + 14 `.py` + 4 `.mjs`；语法校验全过）：
  - **bash**：`mktemp` 显式化——`accept-macos-artifact.sh:116,446-447`（tag 目录与探针文件，用完即删）、`verify-win-screencast-tone-content.sh:38`（trap 自清）、`verify-windows-artifact.sh:51,55,90`（scp 中转列表与两份 ps1，用完即删）；证据件改落 `.tmp-win/`——`probe-dyrs-headers.sh:12-14`、`probe-dyrs-skin.sh:8-10`（每个先 `rm -rf` 再建）；`run-macos-tap-probe.sh:20-22,67` 日志留 `.tmp-win/hancast-tap-probe.log`、临时 `.app` 固定 `/tmp/HanCast Tap Probe.app` 且结尾自清。
  - **python**：`tempfile.gettempdir()` → 字面 `/tmp`（「写完读进内存即删」的即抛件）——`probe-macos-audio-pitch.py:95,179`、`probe-macos-systap.py:207,433`、`verify-proxy-live.py:67`；`mkdtemp()` 补 `dir="/tmp"` 与自清——`share_resolve_probe.py:188`、`verify-github-mirror-live.py:131-132`（配 `atexit`）、`verify-proxy-segment-decodable.py:218,256`、`verify-rule-pack-live.py:86`、`verify-rule-packs-live.py:121`、`verify-browser-segment-live.py:131,215`（setting 备份目录，还原后 rmtree）；证据件改落 `.tmp-win/`——`probe-tls-ja3.py:31,204-205`（TLS 失败样本）、`probe-ts-skin-offset.py:64-66`（剥皮对照 ts）、`probe-window-picker.py:98-101`（`--capture` 抽帧证据，先 rmtree 再 makedirs）、`verify-dlna-stop-chain.py:25`（测试媒体，docstring 同步）。
  - **node/mjs**：`mkdtempSync(path.join(tmpdir(), …))` → `mkdtempSync('/tmp/…-')`（profile 与测试 HLS 即抛件；`verify-error-wrap-ui.mjs:46`、`verify-params-ui.mjs:42`、`verify-watch-page-live.mjs:146`、`verify-watch-page-sound.mjs:174,249`）；截图 5 张改落 `.tmp-win/`（error-wrap `:164-166`、params-ui `:234`、watch-live `:239-241`、watch-sound `:235-237`——落点从脚本自身位置推仓库根，不依赖 cwd）。`tmpdir()` 保留给 puppeteer 缓存目录的兜底读（`process.env.HOME ?? tmpdir()`），不是写点。
- **`tools/audit-doc-refs.py` 修存量误报**：`D:/Temp/x.cmd` 这类盘符路径会被 REF_RE 误捕成仓库相对路径（`:` 不在字符类里，捕获从盘符后的 `/` 开始；`tools/README.md:75-76` 两处，该文件不在默认扫描范围、只在显式指定时才露头，`:73` 那位靠行内历史词侥幸放行）。新增 `WINPATH_RE`（`:62`）先按整段盘符路径划 span，落进 span 的命中放行并计入「运行时」类（`:153,156`；docstring `:8-9` 同步）。修后：显式扫 `tools/README.md` **235 处 0 可疑**（此前 2 处误报），全仓 **3025 处 0 可疑**（3026 → 3025：1 处盘符路径命中转入放行类）。
- **文档同轮修订**：`tools/README.md` 按新落点逐行改 10 处登记行（§1.2 一行、§1.3 四行、§1.5 一行、§1.6 两行、§2 安全表两行），§3.3 新增政策两条（「临时落点二选一」+「别指望系统清扫」）；`.gitignore:106` 注释改为「本地临时工作区（探针脚本、验收截图与产物；不入库）」；`docs/构建与发布.md:650` 表格行同步。
- **验收（本轮真实输出，打 tag 之前做完）**：25 个脚本语法校验全过（7 `bash -n`／14 `py_compile`／4 `node --check`）；`python3 tools/audit-doc-refs.py` → 合计引用 **3025 处、可疑 0 处**（本节落账前的口径；写入本节 33 处 `file:line` 引用后复跑为 **3058 处、可疑 0 处**）；`npm run version:sync` → **2.3.15，更新了 0 个文件**；`node node_modules/vue-tsc/bin/vue-tsc.js --noEmit` **rc=0**（附带发现：本机 `node_modules/.bin/vue-tsc` 无执行权限，`npx vue-tsc` 会「Permission denied」静默没跑成，改用 node 直调）。产品代码零改动，无产物行为变化。
- **没闭合的口子（别当成已验）**：① 25 个脚本没有逐个真跑一遍（多数要真机/网络/特定环境），判据来自逐文件 diff 复核 + 语法校验；运行时取证只覆盖 `install-macos-artifact.sh` 的三场景回滚清理。② `.68` 上跑的 Windows 批处理（`verify-screencast-audio-order.cmd` 等）落 `D:\Temp` 本轮不动——落点政策管的是**本机 macOS** 脚本。③ `$TMPDIR` 的否决理由按本机实测（`/var/folders/…` 随机路径）立论，不追求跨平台严格性。

---

## v2.3.14 — 2026-10-15（本轮发布提交）

两条投诉各修一处：浏览器观看页不再钉死静音（带声起播失败才要用户点一下），Windows 窗口投屏不再走黑帧路径（改按 hwnd 换算矩形抓屏）。

- **观看页声音**（`www/index.html`，214 行）：旧 `<video>` 标签硬编码 `autoplay playsinline muted`——`muted` 是给「自动播放策略只放过免手势静音起播」当保险的，代价是**任何浏览器里都永远没声音**，且脚本里两处 `video.play().catch(function(){})` 把失败吞得无迹可循。现在去掉硬编码，起播统一走 `tryStart()`（`:117-140`）：先试带声 `play()`，被自动播放策略拒绝才 `fallbackToMuted()`（`:110-115`）静音兜底，并亮出悬浮的「点击开启声音」按钮（`:59` 定义、`showVideo()` `:155` 亮出）；按钮点击（`:102-108`）或原生控件解除静音都算手势，`volumechange`（`:95-100`）收到 `!muted` 就收起按钮。两条边角：个别引擎的 `play()` 被拦下时既不 resolve 也不 reject，1.2 秒保险丝（`:132-139`）盯住「已定性/已出画面」两个标志，别让用户干等；已知本浏览器拦带声起播时（重连路径 `:118-121`）直接静音起播，不重复挨拒。`startNative`（`:164`）与 `MANIFEST_PARSED`（`:179-180`）两条起播路径都改走 `tryStart()`。
- **Windows 窗口投屏**（`ffmpeg_manager.py`，1156 行）：窗口源 id 从 `window:<标题>` 改为 `window:0x<hwnd>`（`_list_windows` `:770`），抓取从 gdigrab 的 `-i title=` 窗口模式改为**按 hwnd 换算矩形、抓 desktop 区域**（`build_video_input` 窗口分支 `:1010-1030`）。矩形由 `_window_capture_rect(hwnd)`（`:87-157`）给出：`IsWindow` 验活 → `DWMWA_CLOAKED` 挡掉其它虚拟桌面/隐藏窗口 → 最小化先 `SW_RESTORE` 再等 0.15s → `DWMWA_EXTENDED_FRAME_BOUNDS`(9) 优先、`GetWindowRect` 兜底 → clamp 到虚拟桌面 → 宽高 <80 拒 → 偶数化。窗口没了（已关闭/最小化/异虚拟桌面）抛 `ValueError` 点名「选中的窗口已关闭或不可见（最小化/其它虚拟桌面），请刷新窗口列表重选」（`:1015-1017`）；旧客户端回传的 `window:<标题>` 仍保留 `title=` 兜底（`:1024-1030`，注释里写明正常不会走到）。转换函数 `_parse_window_hwnd`（`:72-84`）对 `desktop`、无 hwnd 的旧格式、`0x0`、带尾巴等 7 种坏格式一律判 `None`。
- **为什么必须换**（.68 真机取证，`tools/verify-win-capture-sources.ps1` 逐变体抓 PNG）：gdigrab 的窗口模式走 `GetDC(hwnd)` + BitBlt，在 DWM/DComp 下对 GPU 合成窗口取不到帧——抖音窗口 `hwnd` 抓 20,864 B（纯白+鼠标指针）vs `region` 抓 1,462,990 B（完整界面）；Vivaldi 13,640 vs 204,463 B；连 Program Manager 都是 46,213 vs 1,780,819 B。区域模式读的是 DWM 合成后的屏幕内容，天然拿到真实画面。抓取参数排在 `-i` 之前（`:1019-1023` 注释：`-framerate` 是 gdigrab 选项，不给就退 1fps 幻灯片）。
- **`-i title=` 还附带一个真 bug**：`FindWindowW` 精确匹配窗口标题，标题一变（浏览器换标签、播放器换曲）就 I/O error 断流——hwnd 形态没有这个问题，标题仅供展示（`:768` 注释）。
- **测试**（`tests/test_screencast.py`，1045 行，+4 条）：`test_parse_window_hwnd`（`:215-221`，含 7 个坏格式判 `None`）、`test_window_hwnd_reaches_region_grab`（`:223-243`，patch 矩形 `(100,50,996,1288)` 后断言 `-offset_x/-offset_y/-video_size/-framerate` 全部到达且排在 `-i` 前、不再出现 `title=`）、`test_window_hwnd_gone_raises`（`:245-256`，窗口没了抛 `ValueError`）、`test_build_video_input_window_legacy_title`（`:208-213`，旧格式在 nt 下保留 `title=记事本` 兜底）。
- **验收（本轮真实输出）**：`uv run python -m pytest tests/test_screencast.py -q` → **72 passed in 5.08s**；`node tools/verify-watch-page-sound.mjs`（真实 Chromium，双 pass）→ **RESULT: ALL PASS**——pass A 最严策略 `document-user-activation-required` 下 11 条断言全 PASS（静音兜底起播 → 按钮亮出 → CDP 合成点击后 `muted=false` → 按钮收起 → 画面持续推进），pass B `no-user-gesture-required` 下 7 条全 PASS（直接带声起播、按钮不出现）；`.68` 抓图四变体对照见上（desktop 1,634,198 B / 副屏区域 1,417,366 B / 三窗口 hwnd vs region 对照）。
- **产物级复测（.68 装机后；闭合原③「Windows 窗口投屏生产链路」）**：`.tmp-win/hc_recheck_214.py`（一次性探针，不入库）走 **stdin/stdout 协议驱动装好的 2.3.14**、不手写 ffmpeg 行，四阶段 **14 PASS / 1 FAIL**，数字全部来自存档输出（会话均为 `target=browser` 经观看页拉流取证；DLNA 与它共用同一条抓取/切片管线，`manager.py:5,86-97`，黑帧的病灶层就是这一层）：
  - 真实 cmd 窗口投屏有画面（产品分片 1920x1006 `YAVG=27.8`，判据 ≥20，窗口抓取在产物里走通）；单屏 desktop 投屏有画面（1680x1080 `YAVG=59.1`），①的「单屏黑屏」未复现；已关闭窗口起流即败、报错正文就是「选中的窗口已关闭或不可见（最小化/其它虚拟桌面），请刷新窗口列表重选」（`ffmpeg_manager.py:1015-1017` 的新文案在产物里跑通）。
  - 三个会话的 HLS 另由 Mac 侧拉流复检有画面（`YAVG` 27.6894 / 133.71 / 59.1，判据=非黑）。
  - 同时刻实锤换算链与多屏：白窗 `GetWindowRect`(40,40)-(940,660) → DWM 扩展边界 (47,40)-(933,653) → 产物 HLS 行 `-offset_x 47 -offset_y 40 -video_size 886x612 -i desktop` 完全一致；.68 主屏 2560x1440 + 右竖屏 1440x2560 → 虚拟桌面 4000x2571（与 [docs/屏幕投屏.md](docs/屏幕投屏.md) §3.3 吻合）。
- **唯一 FAIL 定性「窗口遮挡，非缺陷」**（`.tmp-win/hc_p2_repro.py` 系统级复现，带 z-order 与 `DWMWA_CLOAKED` 取证）：探针白窗（分片 1564x1080 `YAVG=133.7`，阈 ≥150）不是抓取缺陷——投屏前该区域抓屏是干净纯白（`YAVG=233.3`，6,185 B）；随后全屏游戏窗（街霸 6，2560x1440，`cloaked=0` 系真实合成窗）升到白窗之上（z07→z05），三轮抓屏 158.4 / 161.8 / 134.9 随帧变化，产品同时刻分片 `YAVG=120.0` 与同轮屏幕抓屏内容同源（同款游戏 HUD）。gdigrab 区域抓的永远是**屏幕上的那块**（§3.3 本就如此文档化，前端提示文案还写着「压着它」）；run #1 的 133.7 未拍 z-order，事后用产品 p1 会话日志自己算出的 cmd 区域 (267,260,978x512) 估遮挡 ≈48%、合成 130–134 与实测自洽（旁证）。投诉的黑屏（全黑）与此本质不同。另记探针自身边界：`SetWindowPos(HWND_TOPMOST)` 两轮恒失败（ret=0、`WS_EX_TOPMOST` 不置位），「置顶」从未生效——环境行为，与产品无关（探针与取证归档在 `.tmp-win/`，不入库）。
- **没闭合的口子（别当成已验）**：①「单屏（区域）投屏浏览器黑屏」的坐标错位假说**被排除**——三方坐标系实测一致（PowerShell awareness=unaware / ffmpeg desktop=4000x2571 / sidecar 屏幕参数 dpi 96 无缩放）、副屏区域抓取 1.42 MB 有画面；用户那次会话黑屏的最终解释没锁定，本轮对单屏路径无修复动作，复现时按 `tools/verify-win-capture-sources.ps1` 抓图定位（.68 产物级复测单屏投屏全程有画面，仍未复现）。②观看页声音验的是**源码 `www/index.html`**（替换占位符）跑真实 Chromium；产物层判据是 `accept-macos-artifact.sh` 的逐文件 sha256 比对（`screencast/www/index.html` 在清单里），不是直接播放打包版 HLS。
- **文档同轮修订**：docs/屏幕投屏.md（§3.3 窗口抓取机制、§5.1 报错文案、§8.3 判据表新增两行、§8.4 测试类表与行数）、docs/故障排查.md（§2 症状索引两行、§6.1 Windows 窗口源行、§6.2 第 5 条观看页声音）、AGENTS.md、tools/README.md（两个新工具登记 + 计数）。
- **新入库工具**：`tools/verify-watch-page-sound.mjs`（268 行，真实 Chromium 双 pass 验起播出声，需有头运行——headless 没有自动播放豁免）；`tools/verify-win-capture-sources.ps1`（227 行，.68 交互会话逐变体抓 PNG：`desktop` / 显示器区域 / 旧 gdigrab 窗口模式 / 窗口矩形区域 + manifest，exit code = 失败抓取数）；`tools/probe-win-window-picker.py` 随之更新（hwnd 列表与区域换算合约）。

---

## v2.3.13 — 2026-10-15（本轮发布提交）

设备列表里不再躺着路由器：投屏目标改成**按服务识别**，不提供 AVTransport 的 UPnP 设备一律不登记。

- **准入门槛**（`ssdp.py:1095` 常量、`ssdp.py:1097-1111` 判定、`ssdp.py:1190-1196` 落在 `_parse_device_description` 里）：整份描述 XML（含内嵌设备）必须出现 `urn:schemas-upnp-org:service:AVTransport:`。判定是**命名空间无关**的（`tag.rpartition('}')[2]` 取 local-name）且**大小写不敏感**——URN 规范写法是 `AVTransport`，但山寨描述里 a/v 混乱，宁可放宽匹配也别把真能投屏的设备挡在门外。`deviceType` 降级为展示标签，不再参与准入：控制端能做的所有事（SetAVTransportURI / Play / Pause / Stop / Position）都走 AVTransport 这一个服务，标签写 `MediaServer` 的盒子只要带这个服务就照样收进来，写 `MediaRenderer` 但没有服务的设备照样挡掉。
- **手动添加走同一条门槛**（`ssdp.py:1252-1256`）：报错文案从「该地址不是有效的 DLNA 设备描述」改成点名准入条件——用户手输的往往正是路由器后台地址，那些机器**确实有**合法的 UPnP 描述，旧文案会让人反复检查自己填的格式对不对。`_MANUAL_PORTS`（`ssdp.py:1247`）仍是手输裸 IP 时的猜端口候选，**不是端口扫描**；发现链路自始至终只被动收 NOTIFY / M-SEARCH 响应。
- **顺带抓出一个真 bug**：lxml 的注释与处理指令节点 `.tag` 是**可调用对象**而非字符串，服务遍历在其上抛 `AttributeError`，被外层宽 `except` 吞成「描述 XML 解析失败」——**表现是「带 XML 注释的合格电视从列表消失」而不是报错**。守卫是 `isinstance(tag, str)`（`ssdp.py:1102-1105`），回归锁为 `test_ssdp_cast_service_gate.py::test_xml_comments_do_not_break_the_service_scan`。这条只有真机替身（描述里带注释）才会暴露，纯桩数据容易漏。
- **拒绝理由按 location 去重**（`ssdp.py:1113-1124`、计数表 `ssdp.py:192`）：同一地址首次打 INFO/WARNING、之后降 DEBUG。路由器这类设备每 30s 重播一轮 NOTIFY（抓取去重窗口 `fetch_dedup_window`，`ssdp.py:185`），不去重就是每天上万行噪音；无 device 元素 / 缺 UDN / XML 解析失败三种「数据本身有问题」的理由仍按 WARNING 露首行，正常「不是投屏目标」按 INFO。两个发现调用点（NOTIFY 与 M-SEARCH）不再各自打笼统 WARNING，理由由解析侧统一给。
- **数字口径**：`ssdp.py` 1264 → **1322** 行；测试新增 `tests/test_ssdp_cast_service_gate.py` **13 条**（电视/路由器/IGW 三份描述 fixture + 大小写 + 命名空间 + 内嵌设备 + 注释回归 + 日志去重 + 手动添加文案），`tests/test_ssdp_discovery_retry.py` 的 `RENDERER_DESC` 随之补上 `<serviceList>`（它原本没有服务，正是新门槛要挡的形状）。命令面、事件面、后台参数本轮**未动**（Rust 66 条 / Sidecar 59 条 / `commands.ts` 65 个 / `PARAM_SPECS` 32 项）。
- **新入库探针** `tools/verify-ssdp-cast-gate.py`（登记在 [tools/README.md](tools/README.md) §1.2）：一次起**两台**替身——带 AVTransport 的「电视」必须进列表，不提供的「路由器」（MediaServer 描述 + XML 注释）必须被挡下并留下理由。`--source` 就地跑仓库源码（打 tag 前用，需要 1900 空闲），默认模式读**已装产物**的 sidecar 日志（证明修复到了打包版）。两台替身的 LOCATION 都写 `127.0.0.1`，否则会撞上 `_is_own_location` 自通告回环过滤而「看起来脚本没生效」（§3.3 那条老坑）。
- **验收（本轮真实输出，打 tag 之前做完）**：`.venv/bin/python -m pytest tests/test_ssdp_cast_service_gate.py tests/test_ssdp_discovery_retry.py -q` → **30 passed in 1.25s**；`hancast-backend/.venv/bin/python tools/verify-ssdp-cast-gate.py --source --timeout 90` → **PASS（源码）：渲染端进列表、路由器挡在门外并留理由**，替身列表只认到 `HanCastCastGateTV-49311`，拒的那行是 `不列入投屏目标：HanCastCastGateRouter-49312 不提供 AVTransport 投屏服务（deviceType=urn:schemas-upnp-org:device:MediaServer:1） — http://127.0.0.1:49312/description.xml`；**同一台替身在 v2.3.12 产物上是 FAIL 的**（`python3 tools/verify-ssdp-cast-gate.py` → `[FAIL] 没有 AVTransport 的替身仍被登记为投屏目标：Found device via NOTIFY: HanCastCastGateRouter-49312`），即缺陷在打包版上复现、修复只可能在源码里自证的区分做完了；`python3 tools/audit-doc-refs.py` → 合计引用 **2963 处、可疑 0 处**（本轮 ssdp.py 插入代码使 179 行之后的行号整体位移，故障排查/架构总览/Frontend-API/AGENTS 里 19 处引用按**被引原文逐条重导**，不是统一加偏移）。装包后还要在 Mac 与 .68 各跑一次非 `--source` 模式作为产物级判据。
- **文档同轮修订**：AGENTS.md（SSDP 服务行加准入与判据、`ssdp.py` 行数、tools 计数口径、最后校对）、docs/故障排查.md（新增 §3.5 与本条症状索引行，含「不做端口扫描」的澄清）、docs/架构总览.md（§2 网络面新增发现准入段）、docs/HanCast-Frontend-API.md（`device_found` 触发时机 + `add_device` 错误清单与新行号）、hancast-backend/README.md（目录树 ssdp.py 一行）、tools/README.md（新脚本登记 + 计数 46/52 项）。

---

## v2.3.12 — 2026-10-15（本轮发布提交）

采集站那批失败页现在有包可装了；GitHub 连不通时有镜像开关；报错文案不再被界面砍掉后半句；老程序随包的 FFmpeg 残留从两台机器上清干净。

- **新官方规则包 `hancast-cms` 1.0.0**（通用兜底，不认域名），来源就是 `.68` 解析失败台账里的地址。JS 包 `rule-packs/hancast-cms/main.js`（128 行）两条规则，都是 `hosts: ['*']`、`stage: 'page'`、`priority: 8`：苹果CMS/maccms 的 `player_aaaa` 编码地址（`:50-53`）、myui 模板 share 播放器页的相对地址（`:103-106`）。索引 `rule-packs/index.json` 加在第 2 条，产物 `rule-packs/dist/hancast-cms-1.0.0.zip`（sha256 `7d3caa03…`）走 main 分支 raw 路径——程序里点「检查规则包更新」就能下载装上。
- **`hosts: ["*"]` 的语义是「兜底作用域」，靠排序让位而不是 priority**（`media/rules/base.py:35,129-133,160-170`、`declarative.py:80-91`）：`matching(url, stage)` 把命中的规则切成「站点专属在前、通用兜底在后」两段返回，两组内部各自保持 `(priority, name)`。装了 B 站/抖音精确规则的站永远先试精确的，只有全都拿不下才轮到通用规则，两边不会互相遮挡。声明式规则的通配只免掉域名判定，`path_re` 依然生效。**没有新增 manifest 字段、没有新增用户开关**，解不出来时的报错与台账记录路径一字未改——「通用规则还是不行再报错和记录」就是这个次序。
- **GitHub 国内镜像开关**（新文件 `utils/ghmirror.py`，83 行；`rewrite()` `:65`、`candidates()` `:73`）：
  - 两个新后台参数（`params.py:245-264`，section 键 `network`，设置页分组标题「GitHub 加速」/ "GitHub acceleration"）：`github.mirror_enabled`（bool，**默认关**）与 `github.mirror_prefix`（text，默认 `https://gh-proxy.com/`，`params.py:28`）。前缀做成参数而不是常量是有实测依据的：gh-proxy 对 raw 索引 / dist zip / releases/download / `api.github.com` 四种形态全通，而 ghfast.top 前三样通、`api` 回 403——我们不能替用户钉死一个镜像。
  - **改写只发生在一个入口**：`candidates(url)` 返回 `[("镜像", 前缀+原地址), ("直连", 原地址)]`，开关关掉就只剩直连；只有 GitHub 那 5 个主机会被改写，Gitee 等自建源原样通过。四个触点各自循环它：规则包索引 `jsplugins.py:352`、包 zip 下载 `jsplugins.py:562`、检查新版本 commands.py:1060、FFmpeg 按需下载 `ffmpeg_deps.py:334`。
  - **失败自动回退，两条原因都留**：`索引拉取失败: 镜像 …；直连 …`，用户分得清「镜像挂了」和「根本没网」。走镜像时若 sha256 对不上也换下一条路（`import_url` 的 docstring `:548-556` 写明了为什么退回直连不构成放宽）。
  - **镜像是加速器，不是新的信任边界**：sha256 始终只认官方索引里那一份，镜像换包会被当场拦下——所以改前缀不需要重新签名任何东西；但把 `rules.index_url` 换成自建源就必须连 sha256 一起照抄（对照表在 [rule-packs/README.md](rule-packs/README.md) §2.3）。
  - 附带调整：`check_update` 直连的单次预算仍是 1 秒（GitHub 不通时不该拖住界面），**走镜像放宽到 3 秒**（commands.py:1063）——国内往返本身 1~2 秒，照抄 1 秒等于开关白开。
- **报错信息不再被界面截断**：`.media-input__error` 从 `overflow:hidden + text-overflow:ellipsis + white-space:nowrap` 改成 `white-space:normal + overflow-wrap:anywhere + line-height:1.45`（`MediaInput.vue:1067-1077`）。失败原因是一整句话（站点 + 状态码 + 下一步动作），截断等于把最有用的后半句丢掉；而长 URL 里没有可断点，光 `normal` 折不下来，必须配 `overflow-wrap`。
- **旧程序内置 FFmpeg 的残留清理**：macOS 删掉 `src-tauri/target/debug/ffmpeg/`（0 字节桩，gitignore 的构建目录里的遗留，其它搜到的 ffmpeg 都属于第三方软件，没动）；Windows 测试机 `.68` 删掉 `C:\Users\Administrator\AppData\Local\HanCast\ffmpeg\`（≤v2.3.10 随包那份 `ffmpeg.exe`，82,797,568 字节），删后全目录复扫再无 HanCast 的 ffmpeg 文件。系统 ffmpeg 确认还在两处（`WinGet\Links` 与 yt-dlp.FFmpeg 包），删除后检测报 `ok=True source=system path=…\WinGet\Links\ffmpeg.exe`、版本 `8.1.2-full_build`，ffprobe 同目录一并认成 `source=system`。
  - 这正是 v2.3.11「升级遗留」预告的场景落地：那台机器 `hancast_setting.json` 里 `screencast.ffmpeg_path` 仍指向刚被删掉的路径，而 `set_ffmpeg_path` 只能设不能清（[docs/屏幕投屏.md](docs/屏幕投屏.md) §5.1），值会一直留着。留着的代价只有每次检测多一次失败的 `-version` 子进程和一条 `Configured FFmpeg path no longer valid` 告警——`ffmpeg_manager._configured()`（`:416-427`）先校验再把结果交给 `status()`，死路径按设计降级到「系统已装 / 本程序下载」两层，功能没有锁死。
- **数字口径**：`PARAM_SPECS` 30 → **32**（`params.py:41-265`；分组 screencast 9 / discovery 4 / player 3 / http 3 / browser 3 / failures 3 / media 2 / rules 2 / **network 2** / logs 1）；官方规则包 3 → **4** 个。命令面本轮未动（Rust `#[tauri::command]` 66 条 lib.rs:1528-1587 / Sidecar 注册 59 条 `commands.py:111-204` / `commands.ts` 导出 65 个）。
- **新入库探针**（登记在 [tools/README.md](tools/README.md) §1.5/§1.6）：`tools/verify-rule-pack-live.py`（联网跑真实失败站点——采集站换皮就是静默失效，每次发版前重跑；已知失败站以 SKIP 记着，不许悄悄删判据）、`tools/verify-github-mirror-live.py`（四条契约：镜像可用 / 字节逐位一致 / 镜像死了能回退 / 关掉开关不走镜像。**只读**：开关用 `params` 的内存覆盖位演，落盘的 `hancast_setting.json` 一个字节都不动）、`tools/verify-error-wrap-ui.mjs`（按几何判据量折行与溢出，不比对文案）。`verify-params-ui.mjs` 随之扩到四类控件（新增 text）。
- **验收（本轮真实输出，打 tag 之前做完）**：定向 `pytest tests/test_params.py tests/test_jsplugins.py tests/test_share_resolver.py tests/test_ghmirror.py` → **139 passed**；`node tools/verify-error-wrap-ui.mjs` **ALL PASS**（报错行折成 4 行 / 宽 336px，面板内宽 388px，左右边界都不溢出，截图 `/tmp/hancast-error-wrap.png`）；`node tools/verify-params-ui.mjs` **ALL PASS**（分组标题按 section 出现「屏幕投屏 / 浏览器播放器 / 解析规则 / GitHub 加速」，text 控件带上镜像前缀）；`tools/verify-github-mirror-live.py` **ALL PASS** 共 17 条（镜像索引与直连逐字节一致 `1352 vs 1352`、镜像 zip 对得上官方 sha256 `70e223a6ef25` 且能正常解包、`import_url` 经镜像装包成功、镜像与直连给出同一个最新版本 `v2.2.20`、把镜像地址改死之后仍能取到索引与装包并留下回退日志、关掉开关不走镜像）；`tools/verify-rule-pack-live.py` 装入 `hancast-cms-1.0.0.zip` 认出 2 条规则，并把 `.68` 台账里两条失败页解出可播直链——`66dpw.vip` → `https://vv.jisuzyv.com/play/ZdPgAx4b/index.m3u8`、`lvsc168.com` → `https://cdn.ryplay11.com/20240930/1543_e77c4196/2000k/hls/index.m3u8`，第三条 `qiakon.com` 按 SKIP 记（XCDN PoW + 源站 502，不是规则缺项）。`vue-tsc --noEmit` rc=0；`python3 tools/audit-doc-refs.py` 合计引用 **2883 处、可疑 0 处**。
- **文档同轮修订**：AGENTS.md、README.md（32 项后台参数 + 解析规则包两条新说明）、docs/分享解析规则.md、docs/解析插件开发指南.md、rule-packs/README.md、docs/故障排查.md（§7.2 加「先开镜像开关」为第 0 步与新判据，§8.3 新增报错截断的修法）、docs/README.md、docs/HanCast-Frontend-API.md、docs/开发指南.md、docs/构建与发布.md、docs/架构总览.md、docs/屏幕投屏.md、docs/投屏确认.md、hancast-backend/README.md、tools/README.md。参数表插了 2 条导致行号整体后移，`discovery.guard_mx`、UA 默认值、`rules.index_timeout_s` 等引用按**被引原文逐条重导**后修，不是统一加偏移。
- **本轮没闭合的口子（别当成已验）**：① `verify-github-mirror-live.py` 与 `verify-rule-pack-live.py` 跑的是**当时线上的 3 包索引**，`hancast-cms` 要等本轮 push 到 main 才在线上——程序内拿到 4 包的判据留到 tag 之后复跑。② 镜像开关只验到源码层与联网层，**产物层还没跑**：本轮把新增的 `utils/ghmirror.py` 补进了 `accept-macos-artifact.sh:35-44` 的逐文件 sha256 清单（29 → **30 项**，同步改了 [docs/构建与发布.md](docs/构建与发布.md) §6.5 与 [tools/README.md](tools/README.md) §2.2 的计数口径），但这一判据要等 CI 出包后跑 `accept-macos-artifact.sh 2.3.12` 才闭合。③ 公共镜像自己会抽风：本轮第一次跑就撞上 `ProxyError: gh-proxy.com … RemoteDisconnected`（本机 9565 间歇），ALL PASS 是重试那一次——默认值不等于 SLA。④ 通配兜底只覆盖「一套程序换域名再开一家」的采集站，带 PoW/签名风控的站仍需专属规则（`qiakon.com` 是现例）。⑤ 前端截断的判据来自 Vite dev server + mock 的浏览器实测，产物内前端 `strings` 拿不到（同 v2.3.10 那条限制）。

## v2.3.11 — 2026-10-15（本轮发布提交）

**彻底不再随包 FFmpeg**：安装包里的 `ffmpeg/` 整个删掉，改为检测本机已装的 FFmpeg；确实没有时弹「需要下载运行依赖」，用户自己装、或者让程序下载一份。屏幕投屏是 FFmpeg 的唯一用途，所以这是它唯一的闸门入口。

- **删掉的东西**：仓库根 `ffmpeg/README.txt`、四个平台 `bundle.resources` 里的 `ffmpeg/*` glob、CI 的「Download & unpack FFmpeg」步骤（曾从 `eugeneware/ffmpeg-static` 的 `b6.1.1` 取静态单文件、Windows 改名 `ffmpeg.exe`），以及 `ffmpeg_manager.py` 里夹在中间的「随包目录」那两层（`_get_base_path()` / `_find_in_program_dir()`）。
- **检测链**（新增 `hancast-backend/hancast_sidecar/utils/ffmpeg_deps.py`，524 行；`status()` 在 `:189-252`）：**手动指定 → 系统已装 → 本程序下载的那份**。② 是 `PATH` + 平台常见目录（`search_dirs()` `:104-117`），Windows 额外往 winget 包目录里下钻一层 `bin/`（`_walk_dirs()` `:120-139`）；③ 落在 `<SETTING_DIR>/bin/`（`managed_dir()` `:51-53`，命中则 `source="downloaded"`）。三层共同的判据是**真的跑一次 `-version`**（`read_version()` `:142-162`）——「文件在」不等于「能用」，装坏的 exe、平台不匹配的构建都会被跳过继续往下找，配置里失效的手填路径同样降级（`ffmpeg_manager.py:425-427`），不会把功能锁死。
- **ffprobe 是可选依赖**（`REQUIRED=("ffmpeg",)`、`OPTIONAL=("ffprobe",)` `:43-44`）：macOS 那条 ffmpeg-static 产物本来就只有一个二进制，缺 ffprobe 只影响本地文件的时长探测（`media/parser.py` 用 `probe_path() or "ffprobe"`）。手动指定 ffmpeg 而系统里没有 ffprobe 时，会自动取**同目录**那份当搭档（`:219-225`）——gyan/BtbN 这类包就是两个二进制同目录分发。
- **命令面**：Rust `#[tauri::command]` 62 → **66**（lib.rs:1528-1587）、Sidecar 注册 55 → **59**（`commands.py:111-204`）、`commands.ts` 导出 **65**。新增 `ffmpeg_status`（检测报告，同时是弹窗的数据源）、`ffmpeg_download_start`、`ffmpeg_download_status`、`open_ffmpeg_dir`。最后一条是「就地执行但要先问 Sidecar」：它下发 `ffmpeg_status` 拿 `managed_dir` 再调系统文件管理器（lib.rs:907-926），**路径不接受前端传入**——否则等于开放「用资源管理器打开任意路径」；它只 spawn 不 wait，因为 `xdg-open` 会活到文件管理器被关闭为止，等它等于把一个按钮按死在命令循环里，而 `explorer` 常返回非 0 却照样开窗，退出码本来就不是判据。
- **下载走后台任务表 + 前端 1s 轮询**（`screencast.ts:202-216`、`:143-157`），理由与解析异步化同一条：归档几百 MB，而 Rust 侧 `COMMAND_TIMEOUT = 60s`（`src-tauri/src/sidecar.rs:18`）等不起。阶段 ∈ `connecting / downloading / extracting / verifying / done / failed`，进度带 `received/total/percent/speed/elapsed`；源按 `(sys_platform, machine)` 选（`_SOURCES` `:264-296`：win32/amd64 → gyan `ffmpeg-release-essentials.zip`，win32/arm64 → BtbN，darwin → ffmpeg-static `.gz`，linux → johnvansickle `tar.xz`）；`MAX_ARCHIVE_BYTES = 512MB`（`:32`）拦 Content-Length 撒谎的响应；解压只按 **basename** 匹配想要的名、不照归档里的路径落盘、`chmod 0o755`，归档无论如何用完即删；收尾必须 `verifying` 再跑一次 `-version`，跑不起来报的是「下载并解包成功，但这个 ffmpeg 跑不起来……多半是当前平台用不了这份构建」而不是假成功。
- **失败给用户看底层异常原文**：`format_error()`（`:308-324`）沿 `__cause__`/`__context__` 逐层收集、去重、用 ` ← ` 连接（最多 3 段），所以弹窗里是 `连接下载源失败（https://…）— ConnectionError: …` 这种能据以判断的句子，不是一句「下载失败」。
- **UI（截图里的功能全部落地）**：当时新增的第 20 个组件 `src/components/FfmpegDepsModal.vue`（418 行）——缺失清单、按平台的**可复制**安装命令（Windows `winget install --id Gyan.FFmpeg -e` / `choco install ffmpeg -y`，macOS `brew install ffmpeg` / `port install ffmpeg`，Linux `apt install ffmpeg` / `dnf install ffmpeg`，`install_commands()` `:178-188`）、手动指定路径、重新检测、打开安装目录、「下载并继续」+ 进度条与实时速度、失败原文。两个入口：`ScreenCastPanel.vue:43-50`（面板加载后 `ffmpeg.ok=false` 自动弹一次，`depsPrompted` 保证关掉不追着弹）与 `:198-201`（错误条里的「打开依赖」按钮）。下载 `done` → 弹窗自动关 → 投屏闸门随即放开；旧的「手填 ffmpeg 路径」输入框由弹窗接管（手填本身还在，`onSetManual` 走 `set_ffmpeg_path`）。
- **dev mock 补上缺失态**：`src/api/commands.ts:324-335` 新增 `?mockFfmpeg=missing|fail` 两条开关。此前 mock 无条件报「本机已装」，浏览器模式下永远走不到报错分支——这类功能根本没法在 dev 里验收。
- **脚本与打包入口不再假设随包 ffmpeg**：`windows-build.ps1`（删掉「Step 4.6 同步 FFmpeg」与绿色版的 ffmpeg 复制）、`tools/gen-win-screencast-live-req.py`、`verify-screencast-audio-order.{cmd,ps1}`、`verify-win-loopback-feed.cmd`、`verify-win-screencast-tone-content.sh`、`verify-dlna-stop-chain.py`、`verify-proxy-segment-decodable.py`、`tools/rust-check.sh`（本地资源桩删掉 `ffmpeg/ffmpeg`，只剩 mpv + sidecar）共 9 处改为现读本机 ffmpeg。
- **顺带修掉一条测试隔离 bug**：`tests/test_ffmpeg_deps.py` 的 `StatusContractTest.setUp` 把 `managed_dir` patch 起来却没 `addCleanup(...stop)`，mock 泄漏到后续用例——`tests/test_ffmpeg_download_e2e.py::test_gz_download_end_to_end` **只有两个文件同跑时**才失败（它的托管目录被指进了一个已删除的临时目录）。逐类 bisect 定位后补上 cleanup，产品代码无辜（曾怀疑的下载任务表跨线程竞争在生产路径上不成立：`start_download()` 在 `pending` 期间直接早退）。
- **数字口径更正**（本轮没动参数表，是补文档滞后）：`PARAM_SPECS` 27 → **30**（`params.py:35-236`）。
- **验收（代码层）**：定向 `pytest tests/test_screencast.py tests/test_commands.py tests/test_imports.py tests/test_ffmpeg_deps.py tests/test_ffmpeg_download_e2e.py` → **117 passed**。其中 e2e 那组是**真跑下载管线**：本地 HTTP 源 → 流式下载 → gz / zip / tar.xz 三种解包 → 落盘后真执行 `-version` → `status(refresh=True)` 立刻认出 `source="downloaded"`，另含两条失败分支（跑不起来的构建报「跑不起来」、端口没人听时错误里留着 `ConnectionError` 原文）。`vue-tsc --noEmit` rc=0。前端在 **Vite dev server + 浏览器 mock** 实测：缺失态自动弹窗 → 下载进度 → verifying → done 自动关窗 → 闸门放开；`?mockFfmpeg=fail` 的错误块渲染出网络异常原文；手填路径被采纳、「重新检测」、复制安装命令的「已复制」反馈。
- **验收（产物层 + 真机，打 tag 之前做完）**：三件留给产物的判据都已闭合，下面的话全部来自脚本输出，不是源码推断。①这一句曾经是「只证明到配置里再没有 ffmpeg glob、CI 不再有下载步骤、`check-resources.cjs` 不再报 ffmpeg 缺失」——本机那次剩下的 MISSING 全是还没跑 `npm run build:sidecar` 的 Nuitka 产物，现在由产物层证据接上。
  - **① bundle 里确实不含 ffmpeg**：CI 运行 `38683403875` 三平台全绿，两个产物跨机核对字节数与 SHA256 一致；`tools/accept-macos-artifact.sh 2.3.11` 判 **ALL PASS**，其中本轮新增的判据是整个 `.app` 里 `ffmpeg`/`ffprobe`/`ffmpeg.exe` **零命中**（v2.3.10 的产物里有两份）、三条 `ffmpeg_*` 命令注册在打包的 `commands.py` 里、`ffmpeg_manager.py` 里 `_get_base_path` / `_find_in_program_dir` 两个函数名已不存在。产物内 29 个 sidecar 源文件（口径：`accept-macos-artifact.sh:35-44` 的清单，含 `screencast/www/index.html`；整轮共 88 条 PASS）逐个与 `git show v2.3.11:…` 比 sha256，含新增的 `utils/ffmpeg_deps.py`（验收脚本一度把它错登在 `screencast/` 下，判据因此拿到空哈希——路径已修，重跑才全绿）。
  - **② Windows 能检出系统已装那份**：`tools/verify-ffmpeg-detect.ps1 -TempAppData`（只把 APPDATA/LOCALAPPDATA/USERPROFILE 指进一次性目录，PATH 原样）驱动**装好的** `hancast-sidecar.exe` → `ok=True source=system path=C:\Users\Administrator\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe`，版本 `8.1.2-full_build`，ffprobe 同目录一并认成 `source=system`。**这一跑的命中只能来自进程 PATH**：`-TempAppData` 已经把 `LOCALAPPDATA` 指进沙盒，而 `_extra_dirs()`（`ffmpeg_deps.py:60-91`）读的正是 `LOCALAPPDATA` 下的 `WinGet\Links|Packages`——那条通道被中和了，还能命中就说明是 PATH 给的。⚠️ 探针进程是 ssh 起来的 PowerShell 的子进程，**不等于 GUI 冷启动时那份 PATH**（`_extra_dirs()` 存在的理由「装了但没进 PATH」这次没有被复现，也没被推翻）。
  - **③ 没有 ffmpeg 的机器上弹窗与「让程序下载」可用**：同一脚本再加 `-BarePath`（PATH 削到只剩 `C:\Windows`）拿到弹窗的数据源本体——`ok=False`、`missing=FFmpeg`、`optional=FFprobe`、两条安装命令（`winget install --id Gyan.FFmpeg -e` / `choco install ffmpeg -y`）、`download.available=True kind=zip`，错误原文一起进载荷（弹窗正文就是它）。再把一份真 ffmpeg 放进 `managed_dir`，复检立刻 `ok=True source=downloaded`——第三层归属在产物里成立。按下下载确实在流：任务 `ffmpeg_429515`，600 秒内 `received` 从 0 走到 11,010,048 / 114,768,076（9.6%），`speed` 16–20 KB/s 逐帧更新。
  - **macOS 的下载分支跑到收口**：验收脚本用一次性 `HOME` + `PATH=/usr/bin:/bin` 起打包 sidecar，先 `source=system` 命中 `/opt/homebrew/bin/ffmpeg`（9.0.2）并真跑出 `-version`，再 `ffmpeg_download_start` → 阶段轨迹 `downloading → extracting → done` → 落盘那份能执行（`ffmpeg version 6.0`，来自 `b6.1.1` 的 `ffmpeg-darwin-arm64.gz`）→ 复检按「系统已装 > 自下载」归位 `source=system` → `set_ffmpeg_path` 后 `source=manual` 且 `ok=True` 不破。
- **本轮没闭合的口子（别当成已验）**：Windows 那条 gyan zip **只验到「开始流 + 进度真实」，没跑到 `done`**——`.68` 直连 gyan 只有 ~18 KB/s，114.8 MB 单包要两小时。zip 的解包与 `-version` 收口由 `tests/test_ffmpeg_download_e2e.py` 用本地 HTTP 源覆盖，那是源码层证据；「gyan → 解包 → 可用」的产物级端到端仍未实测。
- **升级遗留（本轮发现的边界，不改代码）**：从 ≤2.3.10 升上来的机器，`hancast_setting.json` 的 `screencast.ffmpeg_path` 仍指向**已经不再随包的那个目录**（`.68` 实测 `C:\Users\Administrator\AppData\Local\HanCast\ffmpeg\ffmpeg.exe`，6.1.1），而 NSIS 卸载不清理残留文件——于是①层优先命中，**这些机器实际还在用旧版随包那份 FFmpeg**，既不会自动改用系统新装的，也不会随之更新。它不算坏（`-version` 跑得通，功能可用），文件一旦消失会按设计降级到②③；要清只能用户在弹窗里重填路径（`set_ffmpeg_path` 只能设不能清，§屏幕投屏 5.1）。另外 Windows 单包 114.8 MB，慢链路上「让程序下载」近似不可用，弹窗里那两条安装命令才是主路。
- **产物层判据与真机探针**：见 [docs/屏幕投屏.md](docs/屏幕投屏.md) §5.8、[docs/故障排查.md](docs/故障排查.md) §6.6，以及新入库的 `tools/verify-ffmpeg-detect.ps1`（一次性沙盒，不碰用户的 winget 安装与真实设置；登记在 [tools/README.md](tools/README.md) §1.4，产物层判据的表格在 [docs/构建与发布.md](docs/构建与发布.md) §6.5）。
- **已知边界**：`set_ffmpeg_path` 只能设不能清（§屏幕投屏 5.1），靠失效降级兜住；流式下载经 curl_cffi 时会打 `CurlCffiWarning: chunk_size is ignored`（curl 没有分块大小的概念），只影响进度粒度不影响字节；`_SOURCES` 四条源里 **darwin 的 gz 已在产物级端到端验过、win32/amd64 的 gyan zip 只验到开始流**（见上一条），win32/arm64（BtbN）与 linux（johnvansickle `tar.xz`）两条从未真下载验证过；Linux 产物路径整体仍只在源码层。
- **两个词表并存（读日志时容易踩）**：`ffmpeg_download_status` 的 `status` 全程是 `pending`——它是任务表的早退闸门（`ffmpeg_deps.py:450`，`pending` 期间不重复起线程），面向用户的细粒度阶段只在 `stage` 里。前端只看 `stage`，所以功能没问题，但按 `status` 判断「下载卡住了」会一直读到 pending。

## v2.3.10 — 2026-10-15（本轮发布提交）

修的是**「解析失败」的判定口径**：随便粘一个视频站的 HTML 播放页（例：`https://www.lvsc168.com/play/14439-1-0.html`）也能点投屏，点了却毫无动作。

- **根因不在后端**：`ShareResolver.resolve()` 对这类页面已经如实抛「页面中未找到可播放的视频源」并记进台账（`share_resolver.py:680-683`、`353-354`）。吞掉失败的是前端 `src/stores/media.ts` 的 catch —— 旧口径「只要从文本里抠得出链接就降级透传原始地址」，于是网页地址被当成可播媒体交给电视，电视拉到的是 HTML；顺带这条失败也再没人看得见。
- **收紧**：新增媒体扩展名白名单 `MEDIA_FILE_RE`（`media.ts:15-19`，mp4/mkv/m3u8/mpd/音频图片类），catch 里只有**地址本身就是媒体文件**才透传，其余如实报错、投屏按钮保持禁用（`media.ts:142-182`）。
- **台账入口就地可见**：报错下方新增一行提示「这条已记入解析失败台账：设置 → 解析插件 → 解析失败台账（按域名分组）」（`media.resolveLedgerHint`，`MediaInput.vue:732`；中英双份文案）。台账本身 v2.3.6 就有，只是入口藏在设置页折叠区底部，用户不知道去哪找他粘过的失败地址。
- **dev mock 保真**：`src/api/commands.ts` 的 `resolve_share` 对网页地址同样抛「解不出可播源」。此前 mock 是无条件成功，浏览器模式下永远走不到真实报错分支，这类口径问题也就永远测不出来。
- **测试不再污染用户数据**：新增 `hancast-backend/tests/conftest.py`（session 级 fixture 把 `failures.SETTING_DIR` 指进临时目录），`tools/share_resolve_probe.py` 默认同样重定向、`--keep-ledger` 才写真实台账。此前跑一次测试就往用户设置页那份台账里塞进 `b23.tv/AbCdEf`、`ads.example.com/lp` 之类的假域名，把真实失败冲淡。
- **验收**：本机浏览器实测两条分支——网页地址 → 报错 + 台账提示、三台设备的投屏按钮全禁用；`…/movie.mp4` 直链 → 出预览卡片、按钮可用且不再误显示台账提示。`vue-tsc --noEmit` rc=0；定向 `pytest tests/test_share_resolver.py tests/test_jsplugins.py` 99 passed，且 `parse_failures.json` 跑前后 md5 逐字节一致。文档同步：[docs/HanCast-Frontend-API.md](docs/HanCast-Frontend-API.md) §4.3、[docs/HanCast-Frontend-Spec.md](docs/HanCast-Frontend-Spec.md) 链路 1 要点 3、[docs/故障排查.md](docs/故障排查.md) §7.4/§7.5、[docs/开发指南.md](docs/开发指南.md) §5.1、[tools/README.md](tools/README.md)。
- **验收层级要说清**：上面那两条分支是在 **Vite dev server + 浏览器 mock** 上实测的，不是装好的 `.app`。Tauri 把前端资源压缩后内嵌进主二进制，`strings` 在 `Contents/MacOS/HanCast` 里搜 `m2ts`/`ledgerHint`/提示文案全是 0 命中，所以 `tools/accept-macos-artifact.sh` 这次**证明不了前端那一半**（它只覆盖 sidecar 与打包资源；2.3.10 三平台 CI 全绿 + 该脚本 ALL PASS + `probe-installed-ja3.py` PASS 说明的是后端与二进制）。产物内前端的真实判据只能在装好的 GUI 里粘一次网页地址看报错与按钮状态。
- **没动的地方**：`share_resolver.py:695-699` 候选地址验证遇网络层异常时「按原样交付」是刻意取舍（本机网络判定不稳，电视端反而可能拉得通），本轮不改；它和 `_publish` 预算见底、`_media_ok` 对未知 Content-Type 判 OK 一起，是后端侧仅剩的三类假成功来源。

## v2.3.9 — 2026-10-15（本轮发布提交）

修的是**发布链路自己**：v2.3.8 的 `windows-x64` 作业在 `Build frontend` 步就炸，Windows 安装包从未产出，连带 `Upload to draft Release` 被 skip——功能代码一行没错，错在上一轮刚收进契约点的 `Cargo.lock` 正则。

- **根因**：`scripts/sync-version.cjs:57-68` 的 `read`/`replace`/`expect` 三条正则写死了 `\n`。仓库里 `Cargo.lock` 是 LF，但 Windows runner 的 `actions/checkout` 把文本刷成 CRLF，于是三条同时落空；`expect` 闸门如实判「找不到应被刷新的版本字段，脚本正则已失效」并 `exit 1`。macOS/Linux 检出是 LF，所以只有 windows 一路红——**这条 FAIL 是真的，不是抖动**。
- **复现**：把 `src-tauri/Cargo.lock` 临时转成 CRLF 再跑 `node scripts/sync-version.cjs 2.3.8`，本机输出与 CI 日志逐字一致（`⏭️ …（已是最新）` + `❌ …` + `💥 1 个版本契约点没匹配上`，退出码 1）。
- **修法**：三处正则改 `\r?\n`；`scripts/check-version.cjs:18` 同一形状一起改。判据补了两条：CRLF + 滞后值注入时 `✅ src-tauri/Cargo.lock` 必须改写成功，且改写后仍是纯 CRLF（5618 行 CRLF、0 行混入裸 LF），不污染行尾；两轮结束后 `Cargo.lock` 与改前 md5 逐字节一致。
- **契约文档**：[docs/构建与发布.md](docs/构建与发布.md) §1.2 记下这第二课——契约点的正则必须容忍 CRLF，闸门的表现是「宁可毫秒级炸掉也不安静发一版没人知道装的是哪版」。
- **与 v2.3.8 的关系**：功能内容与 v2.3.8 完全相同，只差这个脚本修复。v2.3.8 的 macOS 产物已验收通过（`tools/accept-macos-artifact.sh 2.3.8` 全绿 + `tools/probe-installed-ja3.py` 判 PASS，产物 JA3 与源码级 `curl_cffi[chrome124]` 逐字节同一个哈希），已装在本机。

## v2.3.8 — 2026-10-15（`2562d9f`，修复本体在 `9e3f9c9`）

修 v2.3.7 的一个**产物级**缺陷：源码里的 TLS/JA3 指纹伪造在打包版里根本没生效。

- **根因**：`bundle.resources` 是白名单，v2.3.7 只加了 `--include-package=curl_cffi`，没往三份平台 conf 里加 `curl_cffi/**/*`，于是 Nuitka 冻结出的 `curl_cffi/` 目录在打包时被整体丢弃，`make_session()` 的 `import curl_cffi` 当场失败并静默回落到 `requests`——指纹照样是 python-requests，且日志里一句错都不报。
- **修法**：三端 conf 各补 `curl_cffi/**/*`（`_cffi_backend*.so/.pyd` 由既有的 `*.so`/`*.pyd` 顶层 glob 接住）；`scripts/check-resources.cjs` 新增预检，把 `build_sidecar.py` 里每条 `--include-package` 与 resources 白名单逐条对齐，产出有该目录而白名单没列就 exit 1；`uv.lock` 补齐 curl-cffi 0.16.3 / cffi 2.1.1 / pycparser 3.11。
- **契约**：`src-tauri/Cargo.lock` 收进版本契约点（第 7 处），`version:set`、无参数同步、`check-version.cjs` 三处同时覆盖；`tools/rust-check.sh` 的桩列表补 `curl_cffi`，本地 `cargo check` 不会因新 glob 落空而失败。
- **验收判据**：`tools/accept-macos-artifact.sh` / `tools/verify-windows-artifact.sh` 按 tag 探测 `curl_cffi` 与 `browser.rs`，产物里缺二进制即 FAIL。另加产物级闭环探针 `tools/probe-installed-ja3.py`：直接起 `.app` 里那个冻结 sidecar，喂一条带一次性标记的 `resolve_share`，在同一次运行里与 stdlib ssl 基线对照，**判据只认 GREASE**（源码级 `probe-tls-ja3.py --client hancast` 走 `sys.path` 里的源码，测不到这一层）。
- **实测**：v2.3.7 产物 JA3 `4f05321b…`、零 GREASE（判 FAIL，正是降级形状）；装好 v2.3.8 后 `tools/accept-macos-artifact.sh 2.3.8` 全绿（含 curl_cffi 目录 / `_wrapper` 二进制 / 顶层 `_cffi_backend` 三项），同一条探针判 PASS，产物 JA3 `73e88c3c…` 与源码级 `curl_cffi[chrome124]` **逐字节同一个哈希**。

## v2.3.7 — 2026-10-15（`2a93873`）

- **浏览器通道**：规则包可借宿主 WebView 真渲染一次（macOS WKWebView / Windows WebView2），离屏加载播放页、静音起播、嗅探 `master.m3u8` 一类流地址，并把含 HttpOnly 的 Cookie 一起搬回给规则包。串行一把锁、90s 熔断，渲染失败规则包照旧走自己的路。
- **TLS/JA3 指纹伪造**（源码级）：`utils/httpclient.py` `make_session()` 按 UA 反推 curl_cffi 的 impersonate 目标，后台参数 `http.tls_impersonate` 可关。**注意：这一版打包产物里 curl_cffi 被打包白名单漏掉，指纹伪造在打包版没生效，v2.3.8 才修好**——三端 CI 产物由 `tools/accept-macos-artifact.sh` / `tools/verify-windows-artifact.sh` 抓出来的。
- 取证记录见 [docs/反爬实现取证与浏览器通道.md](docs/反爬实现取证与浏览器通道.md)。

## v2.3.6 — 2026-10-15（`efa3fec`）

解析链「规则包自己走完一条路」的四个缺口。

- **B 站多画质**：默认投最高档，投屏中还能切。档位不是缓存直链（源站签名带时效），切档 = 带 `ctx.quality` 重新解析再 `SetAVTransportURI`；规则包回报实际交付档，避免「UI 写 1080P、电视收到 720P」。切完 Stop→SetURI→Play 后用 `restorePosition` 重试 Seek 续进度。
- **解析失败台账** `media/failures.py`：按域名记录「粘了但解不出来」的地址与原因次数，设置页可看可删；只写本机配置目录，不外发、不进日志。这是后续挑站点写规则包的清单来源。
- **沙箱扩接口**：签名原语一套（md5/sha1/sha256/sha512、HMAC、AES-ECB/CBC、RSA PKCS#1 v1.5、hex/base64）＋身份/Cookie（`host.deviceId()`、`uuid`/`randomHex`、`cookies`/`setCookie`/`clearCookies`，罐子落在各包自己的 `cookies.json`）。见 [docs/解析插件开发指南.md](docs/解析插件开发指南.md) §3.5-3.6。
- **身份收口** `utils/identity.py`：桌面/移动 UA 单点定义并走后台参数；此前规则里写 Chrome/124、本机代理另写 Chrome/120，同一次投屏向源站报两个浏览器。设备号改为恒定 32-hex 存盘复用。

## v2.3.5 — 2026-10-14（`87b109b`）

- **投屏不再被「挖字节」**：链路内代理只在探测首块时多读，之后原样转发（`media/server.py` `_peek_upstream`）。
- **封面走 https**：B 站缩略图统一升级安全域，电视端不再拿到会被重定向的 http 图链。
- **静默下线的设备会消失**：SSDP 侧新增陈旧摘除（`discovery.device_stale_s`，默认 90s），不再靠 byebye 才能移除。
- **抖音包 v1.1.0**：领券口令/链接解析补齐。
- 验收：静默下线用替身设备端到端验过（死亡→摘除 147s）。

## v2.3.4 — 2026-10-14（`47acc76`）

- **规则包索引超时改为后台参数** `rules.index_timeout_s`（默认 40s）——之前硬编码，慢网络直接整体失败。
- **版本 SSOT 装滞后闸门**：`check-version.cjs` 会拦下「只改了产物、源码版本号滞后」这类漏改。
- 参数表验收脚本改为与 tag 源码逐键比对，不再写死条数（`9787f2b`）。

## v2.3.3 — 2026-10-14（`9227adf`）

**解析规则彻底包化，程序不再携带任何内置规则。**

- 删除编译进程序的站点规则（`bili.py` / `douyin.py` / `bili_resolver.py`）与随包播种的「内置规则包」概念：站点解析能力只能来自用户安装的规则包，全新安装就是不解析。
- 新增官方规则包索引与一键更新：`rule-packs/index.json` + zip 产物 + `plugin_pull`（sha256 校验）。见 [rule-packs/README.md](rule-packs/README.md)。

## v2.3.2 — 2026-10-14（`60f8432`）

- 内置规则包随包播种（`seed_bundled()` 按版本播种进用户插件目录）＋设置页「规则总览」统一管理。
- 该轮的播种机制在 v2.3.3 已整体退役。

## v2.3.1 — 2026-10-14（`0bc4983`）

- chore 发版：把 JS 解析插件与系统声音「当前出声」标记（`1a2f862`）带进第一个正式产物。
- 验收补 JS 解析插件的产物级判据（`9787f2b` 一线）。

## v2.3.0 — 2026-10-14（`3bb1cca`）

**JS 规则包解析插件。**

- QuickJS 沙箱（`media/rules/jsruntime.py`）＋ ZIP 导入（`media/rules/jsplugins.py`）＋设置页管理界面。
- `host.*` 宿主接口：fetch、DOM/CSS 选择、日志、超时预算；脚本拿不到 Python 世界。
- 声明式 JSON 规则与 JS 包共用同一条 `share_resolver` 管线。见 [docs/解析插件开发指南.md](docs/解析插件开发指南.md)。

## v2.2.25 — 2026-10-14（`c97ff52`）

- **环回按单调时钟补静音**：WASAPI 环回在静音渲染端点可能整场零字节，把 `amix`/HLS 饿死成「超时未生成」。改成按单调时钟节流补帧。对照脚本 `tools/verify-win-loopback-feed.cmd`。

## v2.2.24 — 2026-10-14（`05c1033`）

- 环回流改由读线程关闭，停止链路不再打崩 sidecar。

## v2.2.23 — 2026-10-14（`68bbb29`）

- 视频滤镜挪到所有输入之后：一选麦克风/系统声音就投崩（滤镜链引用了尚未建立的输入）。

## v2.2.22 — 2026-10-14（`a9dc541`）

- 图片皮判型窗口按上游类型分档，投哑原因写进日志。
- dshow 分段头兜底：别把 `Alternative name` 当设备名（`ff4a208`）。

## v2.2.21 — 2026-10-13（`f7da157`）

- **投屏指定窗口**改成真·选窗口列表；**系统声音与麦克风真正能采**（Windows 走 pyaudiowpatch 环回，macOS 走 CoreAudio Audio Tap）。
- 前提事实：FFmpeg 没有 WASAPI 输入（上游 ticket #9408 未合并）。

## v2.2.20 — 2026-10-13（`dd3c271`）

- sidecar 自报版本补齐版本契约点（`config.py` 的 `self.version` 纳入同步链）。

## v2.2.19 — 2026-10-13（`12d6196`）

- **stdio 一律强制 UTF-8**（不再只在 Windows 包裹）：没给 locale 时 macOS/Linux 退回 ASCII，所有带中文的响应变成 `success:false`，中文日志被编码器吞掉。表现为「设置页读不到后台参数」。

## v2.2.18 — 2026-10-13（`3181082`）

- 浏览器观看通道改 **1 秒分片**（DLNA 侧仍 2s），首屏等待砍半。
- **后台参数设置页**：26 项可调参数集中管理（`params.py` `PARAM_SPECS`）。
- 修手机音量键（DLNA `RenderingControl` 按键链路）。

## v2.2.17 — 2026-10-13（`6b9c84b`）

- 采集站（JS 渲染页）粘贴投屏可用：规则里补 `render`/多阶段候选。

## v2.2.16 — 2026-10-13（`4fadddd`）

- **粘贴解析改成站点规则管线**：站点专路从 `share_resolver` 里拆出来，一站一段 JSON（`media/rules/declarative.py`），加站点不再需要改代码重打包。
- 规则解析失败只让路并记日志，不冒泡成用户看到的解析失败。

## v2.2.15 — 2026-10-13（`99260b5`）

- **控制端 SOAP 信封补 `s:encodingStyle`**：真机二分锁定 TCL 85T8G Max 只接受带 SOAP 1.1 encodingStyle 的信封，同一份 URI/DIDL 带上稳定 200、去掉稳定 500。此前那条 500 被误读成「电视端投屏服务已退出」，即用户口中的「投屏只成功过一次」。

## v2.2.14 — 2026-10-13（`c983c4e`）

- macOS 产物补 **adhoc 深签**，解锁打包版组播：linker-signed 身份每版换 cdhash，TCC「本地网络」门按身份判定会静默拒绝；重签后同一份字节从「通道 broadcast / Errno 65」变「通道 multicast / 24 条」。

## v2.2.13 — 2026-10-13（`bd847da`）

- **停止链路如实回报**：`AVTransport Stop` 控制地址解析失败时以前只记 warning 就返回成功，本机拆了会话、UI 关掉，电视一条指令都没收到 →「怎么点都停不掉」。现在 `stop()` 返回是否送达，未送达原因随 `control_failed` 传到前端并给明确提示。
- macOS `Info.plist` 补 `NSBonjourServices`。

## v2.2.12 — 2026-10-13（`8eaca95`）

- **macOS 声明「本地网络」权限**：macOS 15+ 把本地网络做成 TCC 权限，缺 `NSLocalNetworkUsageDescription` 的应用不弹窗、直接静默拒绝——出站组播 `[Errno 65] No route to host`、入站 LAN 连接握手后零字节。修掉「发现不了 Windows 设备」「浏览器分享不可用」两条同源缺陷。

## v2.2.11 — 2026-10-12（`65ad943`）

- **DLNA 控制地址按描述基准解析**：设备描述并不固定在 `/description.xml`（TCL 只在根路径提供），拿到 404 HTML 后每条 SOAP 被静默跳过、界面报「推送成功」而电视一次都没收到。改为以 SSDP LOCATION／手动添加命中的 URL 为基准解析并回退穷举；解析不出抛 `ControlUrlUnavailable`，电视返回 5xx 抛 `RendererUnresponsive`。
- **发现链路取证**（NOTIFY 心跳条数/网卡/通道）与 **链路内 HTTP 绕系统代理**。

## v2.2.10 — 2026-10-12（`304a1fa`，未打 tag）

- 屏幕投屏改 **HLS 双供**（DLNA 电视 + 浏览器观看页）。
- **手动添加设备**（多播被拦时的兜底）＋**日志面板**。
- 粘贴解析增强。
- 该轮做了版本 bump 与发布提交，但没有对应 tag；下一个 tag 是 v2.2.11。

## v2.2.9 — 2026-10-12（`7413de6`）

- 复制改三级降级：`navigator.clipboard.writeText()` 是 promise，同步 `try/catch` 抓不到 reject，原降级路径永远不触发。现在 Rust `write_clipboard` → Web API → `execCommand`。

## v2.2.8 — 2026-10-12（`d7a7567`）

- **「粘贴」按钮改由 Rust 读剪贴板**：WKWebView 不给页面 clipboard-read 权限，`readText()` 在 macOS 打包版静默 reject，点一次输入框仍为空。新增 `read_clipboard` 命令，浏览器 dev 模式再回退 Web API。

## v2.2.7 — 2026-10-12（`ca3e558`）

- NOTIFY 组播被阻断时回退子网广播；发送失败打印 errno 且去重（此前上千条无 errno 告警刷屏，本机 renderer 对手机完全不可见）。

## v2.2.6 — 2026-10-12（`2e8990c`）

- **解析任务化**：`resolve_share` 立即返回 `task_id`，后台线程执行，新增 `get_resolve_result` 轮询（pending 上限 3、完成 10min TTL）；解析期间投屏状态轮询不再被阻塞最长 25s。
- 候选地址按媒体似然度重排（已知平台域名优先）；快手短链、口令粘贴即解析。

## v2.2.5 — 2026-10-12（`7c40157`）

- **粘贴投屏增强**：新增 `resolve_share`，从任意粘贴文本提取地址（http(s) 直链、`b23.tv`/抖音/小红书裸短链、BV/av 号兜底），短链自动展开，B 站取流＋本地代理，抖音走 iesdouyin 分享页 JSON，其余按 `og:video`/`<video>`/内嵌 m3u8・mp4 提取，HLS 优先以适配电视 DLNA。
- 解析跑在单线程命令循环内，全部请求共享 25s 总预算（该限制在 v2.2.6 解除）。

## v2.2.4 — 2026-10-11（`1a19f0c`）

全项目复查的 9 处修复：

- MediaServer 固化默认路由 IP：选定网卡后投本地文件电视拉不到流。
- `start_raw` 首帧校验重构：先读帧再起读取线程（此前双 reader 抢管道致帧撕裂），读取限时 10s（此前 macOS 权限弹窗会永久卡死命令循环）。
- `RawCaptureThread` EOF 不再静默：非 stop 路径退出上报错误并回收子进程。

## v2.2.3 — 2026-10-11（`9ebfa79`）

- chore：版本同步到 2.2.2，修安装包版本号不一致。

## v2.2.2 — 2026-10-11（`6dd2e9f`）

- CI：macOS FFmpeg 改用 `ffmpeg-static` 静态构建（BtbN 不提供 macOS 资产）。

## v2.2.1 — 2026-10-11（`97835de`）

- 修托盘菜单 `update_tray_menu` 类型错误；CI 增加 FFmpeg 下载准备步骤。

## v2.2.0 — 2026-10-11（`933b7bb`）

- **添加电脑投屏**：本机屏幕/指定窗口推到 DLNA 大屏，并提供浏览器免安装观看页。
- 首版走 WebRTC，随后（v2.2.10）改为 HLS 双供，`aiortc` 依赖移除。

## v2.1.0 — 2026-10-11（`feec282`）

- **组播不可用时回退子网广播发现设备**：部分系统禁止 UDP 组播发送（实测 macOS 叠加代理/网络扩展后所有 `sendto` 返回 `EHOSTUNREACH`，连 lo0 也失败），M-SEARCH 完全发不出去、设备列表始终为空，而单播与子网广播正常。`_send_msearch` 失败即按各接口子网广播重发。

---

## 更早

v2.1.0 之前的历史在仓库首次打 tag 之前（基于 [xfangfang/Macast](https://github.com/xfangfang/Macast) 二次开发的 Tauri 2 + Python Sidecar 重构期），本文件不追溯；如需考古用 `git log --until=2026-10-11`。
