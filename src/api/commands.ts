/**
 * Tauri invoke command wrappers.
 * These are placeholders — real implementations will call the Rust backend.
 */
import type { Device } from '@/types/device'
import type { MediaInfo } from '@/types/media'
import type { CastState, CastUrlInfo } from '@/types/cast'
import type { AppSettings, NetworkInterfacesInfo, ParamSpec, SaveParamsResult } from '@/types/settings'
import type { GuardDevicesResponse, GuardSettings } from '@/types/guard'
import type { UpdateAsset, UpdateApplyResult, UpdateChannel, UpdateInfo, UpdatePlan, UpdateTask } from '@/types/update'
import type { LogPage, LogQuery } from '@/types/logs'
import type {
  ScreenSources,
  ScreenCastState,
  ScreenCastStartParams,
  FfmpegStatus,
  FfmpegDownloadTask,
} from '@/types/screencast'
import type {
  MirrorStatus,
  MirrorDevicesReport,
  MirrorConnectResult,
  MirrorStartParams,
  MirrorStartResult,
  MirrorState,
} from '@/types/mirror'

// ── Helpers ──

let invoke: <T>(cmd: string, args?: Record<string, unknown>) => Promise<T>

async function initInvoke() {
  if (invoke) return invoke
  try {
    // Check if Tauri runtime is actually available (not just the module)
    if (window.__TAURI_INTERNALS__?.metadata) {
      const core = await import('@tauri-apps/api/core')
      invoke = core.invoke
    } else {
      invoke = mockInvoke as unknown as typeof invoke
    }
  } catch {
    // Running outside Tauri (e.g. browser dev), use mock fallback
    invoke = mockInvoke as unknown as typeof invoke
  }
  return invoke
}

// ── Mock fallback for browser dev ──

// 浏览器 dev 的手机镜像内存态：一台在线、一台未授权，面板能演示两种分支
let mockMirrorRunning = false
const mockMirrorDevices = [
  {
    serial: 'mock' + '-phone-online',
    state: 'device',
    online: true,
    model: 'Pixel 7',
    product: 'panther',
    transport_id: '1',
    wireless: false,
  },
  {
    serial: '192.168.1.23:5555',
    state: 'unauthorized',
    online: false,
    model: 'Xiaomi 13',
    product: 'fuxi',
    transport_id: '2',
    wireless: true,
  },
]
function mockMirrorTools() {
  return [
    {
      key: 'adb' as const,
      found: true,
      path: '/opt/homebrew/bin/adb',
      version: '1.0.41',
      source: 'system' as const,
      error: null,
    },
    {
      key: 'scrcpy' as const,
      found: true,
      path: '/opt/homebrew/bin/scrcpy',
      version: '5.0.1',
      source: 'system' as const,
      error: null,
    },
  ]
}
function mockMirrorStatus() {
  return {
    ok: true,
    running: mockMirrorRunning,
    serial: mockMirrorRunning ? 'mock' + '-phone-online' : null,
    model: mockMirrorRunning ? 'Pixel 7' : null,
    started_at: mockMirrorRunning ? new Date().toISOString() : null,
    pid: mockMirrorRunning ? 4242 : null,
    window: 'external' as const,
    error: null,
    platform: /Mac|iPhone|iPad/.test(navigator.platform) ? 'darwin' : 'win32',
    tools: mockMirrorTools(),
    install_commands: ['brew install scrcpy', 'brew install android-platform-tools'],
    scrcpy_audio_supported: true,
    scrcpy_audio_min_version: '2.0.0',
  }
}

/** 浏览器 dev 的插件仓库（plugin_* 命令的内存态）
 *
 * 程序不带规则，所以这里模拟的就是「装了包」的样子：官方包与用户包同权，
 * 都能删、都能停。dev 里看不到真实索引，检查更新用一份内存假索引。
 */
const mockPlugins: PluginInfo[] = [
  {
    name: 'demo-site',
    version: '1.0.0',
    author: 'example',
    description: '演示插件：页面阶段提取 m3u8',
    rules: [
      { id: 'main', name: 'main', hosts: ['example.com', 'demo.example'], stage: 'page', enabled: true },
      { id: 'legacy', name: 'legacy', hosts: ['old.example'], stage: 'url', enabled: false },
    ],
  },
  {
    name: 'hancast-bilibili',
    version: '1.0.0',
    author: 'HanCast',
    description: 'B 站解析：APP 签名多线路取流',
    rules: [
      { id: 'bilibili-playurl', name: 'B 站 playurl', hosts: ['bilibili.com', 'b23.tv'], stage: 'url', enabled: true },
    ],
  },
]

/** dev 用假索引：一条可更新（hancast-bilibili）、一条本机没装（hancast-douyin） */
const mockIndexPacks: PackIndexEntry[] = [
  { name: 'hancast-bilibili', version: '1.1.0', url: 'https://example.invalid/hancast-bilibili-1.1.0.zip', description: 'B 站解析：APP 签名多线路取流', sha256: 'aa'.repeat(32) },
  { name: 'hancast-douyin', version: '1.0.0', url: 'https://example.invalid/hancast-douyin-1.0.0.zip', description: '抖音分享页解析', sha256: 'bb'.repeat(32) },
]

const mockDeclarative: DeclarativeRuleInfo[] = [
  {
    name: 'maccms-box',
    file: '~/Library/Application Support/HanCast/share_rules/maccms-box.json',
    hosts: ['dyrsxm.cc'],
    stage: 'page',
    enabled: true,
    steps: 4,
  },
]

/** 清单的两个命令共用同一份内存态：包开关不能把 JSON 段清空 */
function mockInventory(): RuleInventory {
  return {
    rules_dir: '~/Library/Application Support/HanCast/share_rules',
    script_packs: mockPlugins.map((p) => ({ ...p, rules: p.rules.map((r) => ({ ...r })) })),
    declarative: mockDeclarative.map((d) => ({ ...d })),
  }
}

/** 解析失败台账的内存态：mock 模式下也能演示删域名/删单条/清空 */
const mockFailureHosts: FailureHost[] = [
  {
    host: 'weibo.com',
    count: 3,
    first_at: 1759000000,
    last_at: 1759600000,
    entries: [
      { url: 'https://weibo.com/tv/show/1035:4800000000000000', error: '页面里没有可播放地址', count: 2, last_at: 1759600000 },
      { url: 'https://video.weibo.com/show?1lxz3u', error: '接口返回 403', count: 1, last_at: 1759500000 },
    ],
  },
  {
    host: 'v.ixigua.com',
    count: 1,
    first_at: 1759400000,
    last_at: 1759400000,
    entries: [
      { url: 'https://v.ixigua.com/hdlA2B3/', error: '短链展开后没有媒体', count: 1, last_at: 1759400000 },
    ],
  },
]

function mockLedger(): FailureLedger {
  return {
    enabled: true,
    path: '~/Library/Application Support/HanCast/parse_failures.json',
    hosts: mockFailureHosts.map((h) => ({ ...h, entries: h.entries.map((e) => ({ ...e })) })),
    total: mockFailureHosts.reduce((n, h) => n + h.count, 0),
  }
}

const mockCastFailures: CastFailureEntry[] = [
  {
    at: Date.now() / 1000 - 300,
    device_id: 'mock-tv',
    device_name: '客厅电视',
    stage: 'set_uri',
    stage_label: 'SetAVTransportURI 被拒',
    error: 'HTTP 500 | 电视端的投屏服务可能已退出',
    url: 'http://192.168.1.13/control',
    count: 2,
  },
]

function mockCastLedger(): CastFailureLedger {
  return {
    path: '/mock/cast_failures.json',
    entries: [...mockCastFailures],
    total: mockCastFailures.reduce((s, e) => s + e.count, 0),
  }
}

const MOCK_DEVICES: Device[] = [
  {
    id: 'samsung-tv-001',
    name: 'Samsung TV',
    type: 'tv',
    ip: '192.168.1.100',
    port: 8008,
    status: 'online',
    is_default: true,
    manufacturer: 'Samsung',
    model_name: 'QN65Q80B',
    udn: 'uuid:samsung-tv-001',
  },
  {
    id: 'living-room-speaker',
    name: '客厅音箱',
    type: 'speaker',
    ip: '192.168.1.101',
    port: 8008,
    status: 'online',
    is_default: false,
    manufacturer: 'Sonos',
    model_name: 'One SL',
    udn: 'uuid:sonos-one-sl',
  },
  {
    id: 'study-speaker',
    name: '书房音箱',
    type: 'speaker',
    ip: '192.168.1.102',
    port: 8008,
    status: 'online',
    is_default: false,
    manufacturer: 'Sonos',
    model_name: 'One SL',
    udn: 'uuid:sonos-study',
  },
  {
    id: 'mi-box-001',
    name: '小米盒子',
    type: 'box',
    ip: '192.168.1.103',
    port: 8008,
    status: 'offline',
    is_default: false,
    manufacturer: 'Xiaomi',
    model_name: 'Mi Box S',
    udn: 'uuid:mi-box-001',
  },
]

const MOCK_SETTINGS: AppSettings = {
  usn: 'hancast-uuid-001',
  friendly_name: 'HanCast',
  protocol: 'dlna',
  version: '2.4.15',
  media_port: 8080,
  default_device: null,
  network_interface: '',
  settings: {},
}

// 后台参数登记表在后端 params.py；dev 模式下只放三种控件类型各一项代表，
// 用于设置页布局验证，不代表真实参数集。
const mockParamOverrides: Record<string, number | boolean | string> = {}

function mockParamSpecs(): ParamSpec[] {
  const base: Omit<ParamSpec, 'value' | 'overridden'>[] = [
    {
      key: 'screencast.browser_segment_seconds', section: 'screencast', type: 'number',
      default: 1, min: 1, max: 10, unit: 's',
      label_zh: '浏览器通道分片时长', label_en: 'Browser HLS segment length',
      help_zh: '越短延迟越低，但分片太碎会增加播放列表请求与解码压力',
      help_en: 'Shorter = lower latency, but more playlist requests and keyframe pressure',
    },
    {
      key: 'screencast.x264_preset', section: 'screencast', type: 'enum', default: 'veryfast',
      options: ['ultrafast', 'superfast', 'veryfast', 'faster', 'fast'],
      label_zh: '编码速度档', label_en: 'x264 preset',
      help_zh: '越快越省 CPU 但同码率画质更差', help_en: 'Faster saves CPU but costs quality',
    },
    {
      key: 'player.low_latency_mode', section: 'player', type: 'bool', default: true,
      label_zh: 'hls.js 低延迟模式', label_en: 'hls.js low latency mode',
      help_zh: '关闭后播放器按普通 HLS 保守缓冲', help_en: 'Off = conservative buffering',
    },
    {
      key: 'rules.index_url', section: 'rules', type: 'text',
      default: 'https://raw.githubusercontent.com/pingod/HanCast/main/rule-packs/index.json',
      label_zh: '规则包索引地址', label_en: 'Rule pack index URL',
      help_zh: '「检查规则包更新」读取的清单；清单里每个包的下载地址只认 https',
      help_en: 'Index read by "check for pack updates"; listed pack URLs must be https',
    },
    {
      key: 'rules.index_timeout_s', section: 'rules', type: 'number',
      default: 40, min: 5, max: 120, unit: 's',
      label_zh: '规则包索引超时', label_en: 'Rule pack index timeout',
      help_zh: '拉索引和查更新时单次网络请求的等待上限',
      help_en: 'Per-request wait limit for fetching the index and update checks',
    },
    {
      key: 'github.mirror_enabled', section: 'network', type: 'bool', default: false,
      label_zh: 'GitHub 走国内镜像', label_en: 'Use GitHub mirror',
      help_zh: '国内直连 GitHub 不通时打开：规则包索引与下载、检查新版本、FFmpeg 按需下载都先走镜像地址，镜像失败会自动回退直连并记日志。包的 sha256 仍按官方索引校验，镜像换包会被当场拦下',
      help_en: "Route GitHub traffic (rule pack index and zips, update check, FFmpeg download) through the mirror prefix below; falls back to a direct request if the mirror fails. Pack sha256s are still verified",
    },
    {
      key: 'github.mirror_prefix', section: 'network', type: 'text',
      default: 'https://gh-proxy.com/',
      label_zh: 'GitHub 镜像前缀', label_en: 'GitHub mirror prefix',
      help_zh: '填镜像站根地址并以 / 结尾，最终请求 = 前缀 + 原地址（例：https://gh-proxy.com/https://raw.githubusercontent.com/…）。只有 GitHub 的地址会被改写，Gitee 等其它源原样通过',
      help_en: 'Mirror root ending with /; the request becomes prefix + original URL. Only GitHub hosts are rewritten, other sources pass through untouched',
    },
  ]
  return base.map((s) => ({
    ...s,
    value: mockParamOverrides[s.key] ?? s.default,
    overridden: s.key in mockParamOverrides,
  }))
}

// ── 应用内更新的 dev mock ────────────────────────────────────────────────
// 默认「已是最新版」，与其他流程互不干扰；URL 加 ?mockUpdate=1 演「有新版」整条链路
// （挑产物 → 下载进度 → 校验 → 装），?mockUpdate=slow 让下载停在半路方便验取消，
// ?mockUpdate=fail 让下载失败（错误原文要能显示出来）。
// 浏览器模式下没有壳层，「装」这一步只回 manual，不当成成功。
let mockUpdateMode: 'off' | 'available' | 'slow' | 'fail' = 'off'
if (typeof window !== 'undefined') {
  const q = new URLSearchParams(window.location.search).get('mockUpdate') || ''
  if (q === '1' || q === 'available' || q === 'slow' || q === 'fail') mockUpdateMode = q as typeof mockUpdateMode
}
// 远端版本不参与 sync-version 的版本替换（它替换的是字面量 `latest: 'x.y.z'`）：
// 本机版本会被刷成当前版本，而「远端有 2.5.0」这件事必须由 mock 自己编出来。
const MOCK_UPDATE_REMOTE = '2.5.0'
const mockUpdateDownload = { active: false, ticks: 0, done: false, asset: '' }

function mockUpdateOs(): string {
  const ua = typeof navigator !== 'undefined' ? navigator.userAgent : ''
  if (/Windows/.test(ua)) return 'windows'
  if (/Mac|iPhone|iPad/.test(ua)) return 'macos'
  return 'linux'
}

function mockUpdateAssets(os: string): UpdateAsset[] {
  const url = (name: string) => `https://github.com/pingod/HanCast/releases/download/v${MOCK_UPDATE_REMOTE}/${name}`
  const sha = (n: number) => n.toString(16).padStart(64, '0')
  if (os === 'windows') {
    return [{ name: `HanCast_${MOCK_UPDATE_REMOTE}_x64-setup.exe`, url: url(`x.exe`), size: 68_773_696,
      sha256: sha(1), kind: 'nsis', os, arch: 'x86_64', arch_match: true, priority: 0 }]
  }
  if (os === 'macos') {
    return [{ name: `HanCast_${MOCK_UPDATE_REMOTE}_aarch64.dmg`, url: url(`x.dmg`), size: 85_684_153,
      sha256: sha(2), kind: 'dmg', os, arch: 'arm64', arch_match: true, priority: 0 }]
  }
  return [
    { name: `HanCast_${MOCK_UPDATE_REMOTE}_amd64.AppImage`, url: url(`x.AppImage`), size: 203_909_624,
      sha256: sha(3), kind: 'appimage', os, arch: 'x86_64', arch_match: true, priority: 0 },
    { name: `HanCast_${MOCK_UPDATE_REMOTE}_amd64.deb`, url: url(`x.deb`), size: 55_858_054,
      sha256: sha(4), kind: 'deb', os, arch: 'x86_64', arch_match: true, priority: 1 },
    { name: `HanCast-${MOCK_UPDATE_REMOTE}-1.x86_64.rpm`, url: url(`x.rpm`), size: 55_864_152,
      sha256: sha(5), kind: 'rpm', os, arch: 'x86_64', arch_match: true, priority: 2 },
    { name: `hancast-${MOCK_UPDATE_REMOTE}-1-x86_64.pkg.tar.zst`, url: url(`x.pkg.tar.zst`), size: 52_701_758,
      sha256: sha(6), kind: 'arch', os, arch: 'x86_64', arch_match: true, priority: 3 },
  ]
}

function mockUpdateTask(): UpdateTask {
  const os = mockUpdateOs()
  const assets = mockUpdateAssets(os)
  const picked = assets.find((a) => a.name === mockUpdateDownload.asset) || assets[0]
  const base = {
    status: 'pending' as const, asset: picked.name, kind: picked.kind,
    version: MOCK_UPDATE_REMOTE, dest: `/mock/updates/${picked.name}`, url: picked.url,
  }
  if (mockUpdateDownload.done) {
    return {
      ...base, status: 'done', stage: 'done', percent: 100,
      received: picked.size, total: picked.size, speed: 0, elapsed: 8,
      via: '', resumed_from: 0,
      sha256_expected: picked.sha256, sha256_actual: picked.sha256, verified: true,
      note: '已按 GitHub 声明的 sha256 校验', error: null,
    }
  }
  const ticks = mockUpdateDownload.ticks
  if (mockUpdateMode === 'fail' && ticks >= 3) {
    return {
      ...base, status: 'error', stage: 'failed', percent: Math.min(99, ticks * 12),
      received: ticks * 1_200_000, total: picked.size,
      error: '下载安装包失败：直连 下载被截断（远端只给了一半，通常是连接被掐）—— 再点一次会从断点接着下',
    }
  }
  // slow：卡在 45% 不动，专门给「取消」留窗口（取消之后由 cancel 分支落 cancelled）
  if (mockUpdateMode === 'slow') {
    const percent = Math.min(45, ticks * 9)
    return { ...base, stage: 'downloading', percent, received: Math.round(picked.size * percent / 100),
      total: picked.size, speed: 1_100_000, elapsed: ticks }
  }
  // 9 个轮询点走完一条完整链路：下载 → 校验摘要 → done
  if (ticks >= 9) {
    mockUpdateDownload.done = true
    return mockUpdateTask()
  }
  if (ticks >= 8) {
    return { ...base, stage: 'verifying', percent: 100, received: picked.size, total: picked.size, speed: 0, elapsed: ticks }
  }
  const percent = ticks * 12
  return {
    ...base, stage: 'downloading', percent, received: Math.round(picked.size * percent / 100),
    total: picked.size, speed: 1_100_000, elapsed: ticks, resumed_from: 0,
  }
}

// FFmpeg 运行依赖的 dev mock。默认「本机已装」，免得其他流程被牵动；
// URL 加 ?mockFfmpeg=missing 演缺失态（含下载中/下载失败两条分支），
// ?mockFfmpeg=fail 让「下载并继续」直接失败，用来验错误块里的网络异常原文。
let mockFfmpegMode: 'ok' | 'missing' = 'ok'
let mockFfmpegFail = false
if (typeof window !== 'undefined') {
  const q = new URLSearchParams(window.location.search).get('mockFfmpeg')
  if (q === 'missing' || q === 'fail') mockFfmpegMode = 'missing'
  mockFfmpegFail = q === 'fail'
}
const mockFfmpegDownload = { active: false, ticks: 0, done: false }
let mockFfmpegManual: string | null = null

function mockFfmpegStatus(): FfmpegStatus {
  const installed = mockFfmpegMode === 'ok' || mockFfmpegDownload.done || mockFfmpegManual !== null
  const platform = /Mac|iPhone|iPad/.test(navigator.platform) ? 'darwin' : 'win32'
  const managedDir = platform === 'darwin'
    ? '/Users/mock/Library/Application Support/HanCast/bin'
    : 'C:\\Users\\mock\\AppData\\Local\\HanCast\\bin'
  const source = mockFfmpegManual !== null
    ? 'manual'
    : (mockFfmpegMode === 'ok' ? 'system' : 'downloaded')
  const items = [
    {
      key: 'ffmpeg',
      label: 'FFmpeg',
      required: true,
      found: installed,
      path: installed ? (mockFfmpegManual ?? (mockFfmpegMode === 'ok' ? '/opt/homebrew/bin/ffmpeg' : `${managedDir}/ffmpeg`)) : null,
      source: installed ? source : null,
      version: installed ? 'ffmpeg version 7.1' : null,
    },
    {
      key: 'ffprobe',
      label: 'FFprobe',
      required: false,
      found: mockFfmpegMode === 'ok',
      path: mockFfmpegMode === 'ok' ? '/opt/homebrew/bin/ffprobe' : null,
      source: mockFfmpegMode === 'ok' ? 'system' : null,
      version: mockFfmpegMode === 'ok' ? 'ffprobe version 7.1' : null,
    },
  ]
  return {
    ok: installed,
    path: items[0].path,
    version: items[0].version,
    source: items[0].source,
    ffprobe_path: items[1].path,
    items,
    missing: installed ? [] : ['FFmpeg'],
    optional_missing: items[1].found ? [] : ['FFprobe'],
    managed_dir: managedDir,
    platform,
    arch: 'arm64',
    install_commands: installed
      ? []
      : platform === 'darwin'
        ? ['brew install ffmpeg']
        : ['winget install --id Gyan.FFmpeg -e'],
    download: {
      available: true,
      kind: platform === 'darwin' ? 'gz' : 'zip',
      url: platform === 'darwin'
        ? 'https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/ffmpeg-darwin-arm64.gz'
        : 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip',
    },
    error: installed ? null : '未检测到 FFmpeg：屏幕投屏需要它，可自己安装后点「重新检测」，或让本程序下载一份',
  }
}

const MOCK_CAST_STATE: CastState = {
  status: 'idle',
  device_id: null,
  media: null,
  position: 0,
  volume: 80,
  is_muted: false,
  positionTime: '00:00:00',
  durationTime: '00:00:00',
}

// 日志级别 / 手动设备：dev 模式下要能自洽回读，否则面板开关看起来没生效
let mockLogLevel = 'INFO'
const mockManualDevices: string[] = []

function mockManualDevice(addr: string): Device {
  const bare = addr.replace(/^https?:\/\//, '')
  const host = bare.split('/')[0].split(':')[0]
  const portMatch = bare.match(/:(\d{1,5})(?:\/|$)/)
  return {
    id: `manual-${host}`,
    name: `手动设备 ${host}`,
    type: 'tv',
    ip: host,
    port: portMatch ? Number(portMatch[1]) : 8080,
    status: 'online',
    is_default: false,
    udn: `uuid:manual-${host}`,
  }
}

async function mockInvoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  await new Promise((r) => setTimeout(r, 300))

  switch (cmd) {
    case 'get_devices':
    case 'refresh_devices':
      // 真机里手动设备存在于 SSDP 注册表，get_devices 会一并返回
      return [...MOCK_DEVICES, ...mockManualDevices.map(mockManualDevice)] as T
    case 'get_cast_state':
      return MOCK_CAST_STATE as T
    case 'get_settings':
      return MOCK_SETTINGS as T
    case 'list_network_interfaces':
      return {
        interfaces: [
          { name: 'en0', ip: '192.168.1.10', netmask: '255.255.255.0', is_default: true },
          { name: 'en1', ip: '192.168.2.10', netmask: '255.255.255.0', is_default: false },
        ],
        selected: '',
      } as T
    case 'get_autostart':
      return false as T
    case 'get_params':
      return { specs: mockParamSpecs() } as T
    case 'save_params': {
      const values = (args?.values ?? {}) as Record<string, number | boolean | string>
      for (const [key, value] of Object.entries(values)) {
        // 必须比「同一个 key 的默认值」：早先只比「任意参数的默认值」，
        // 于是把 github.mirror_enabled 切成 true 时，因为别的参数默认值是 true，
        // 这条覆盖被当成「回到默认」删掉——dev 里镜像开关永远拨不上去。
        if (mockParamSpecs().some((s) => s.key === key && s.default === value)) {
          delete mockParamOverrides[key]
        } else {
          mockParamOverrides[key] = value
        }
      }
      return { ok: true, errors: [], specs: mockParamSpecs() } as T
    }
    case 'set_autostart':
      return undefined as T
    case 'parse_media_file': {
      const fp = String(args?.filePath ?? '')
      const name = fp.split(/[/\\]/).pop() ?? 'Unknown'
      const ext = name.split('.').pop()?.toLowerCase() ?? ''
      const mimeMap: Record<string, string> = {
        mp4: 'video/mp4', mkv: 'video/x-matroska', avi: 'video/x-msvideo',
        mov: 'video/quicktime', webm: 'video/webm', flv: 'video/x-flv',
        mp3: 'audio/mpeg', flac: 'audio/flac', wav: 'audio/wav',
        jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png',
        gif: 'image/gif', webp: 'image/webp', bmp: 'image/bmp',
      }
      return {
        media_type: 'file',
        uri: fp,
        title: name,
        mime_type: mimeMap[ext] ?? 'application/octet-stream',
        file_size: 1024 * 1024 * 50,
        duration: null,
        thumbnail: null,
      } as T
    }
    case 'parse_media_url':
      return {
        media_type: 'url',
        uri: args?.url ?? '',
        title: String(args?.url ?? '').split('/').pop() ?? 'Unknown',
        mime_type: 'video/mp4',
        file_size: null,
        duration: null,
        thumbnail: null,
      } as T
    case 'list_folder_media': {
      // 浏览器 dev 模式：无文件系统访问，编几个媒体文件让队列 UI 可试
      const folder = String(args?.folderPath ?? '')
      const base = folder.split(/[/\\]/).pop() || 'folder'
      const exts = ['mp4', 'mp4', 'mkv', 'mp3']
      const files = exts.map((ext, i) => {
        const name = `第${i + 1}集.${ext}`
        const mimeMap: Record<string, string> = {
          mp4: 'video/mp4', mkv: 'video/x-matroska', mp3: 'audio/mpeg',
        }
        return {
          media_type: 'file' as const,
          uri: `${folder}/${name}`,
          title: name,
          mime_type: mimeMap[ext] ?? 'application/octet-stream',
          file_size: 1024 * 1024 * 40,
          duration: null,
          thumbnail: null,
        }
      })
      return { folder: folder || base, files } as T
    }
    case 'read_clipboard':
      // 浏览器 dev 模式：交回 navigator.clipboard 处理
      return '' as T
    case 'write_clipboard':
      navigator.clipboard?.writeText(String(args?.text ?? '')).catch(() => {})
      return undefined as T
    case 'resolve_share': {
      // 浏览器 dev 模式：只做本地提取（口令文本取第一个链接，按扩展名猜 MIME）
      const raw = String(args?.text ?? '')
      const urlMatch = raw.match(/https?:\/\/[^\s"'<>，。；！？、【】]+/i)
      const url = urlMatch ? urlMatch[0].replace(/[),.;!?'"]+$/, '') : raw.trim()
      const ext = url.split('/').pop()?.split('?')[0]?.split('.').pop()?.toLowerCase() ?? ''
      const mimeMap: Record<string, string> = {
        mp4: 'video/mp4', mkv: 'video/x-matroska', webm: 'video/webm',
        mov: 'video/quicktime', flv: 'video/x-flv', m3u8: 'application/vnd.apple.mpegurl',
        mp3: 'audio/mpeg', aac: 'audio/aac', ogg: 'audio/ogg', m4a: 'audio/mp4',
        jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', gif: 'image/gif',
      }
      // B 站类链接：dev 模式下也要有多画质可点，否则画质选择器无从验证
      if (/bilibili\.com|b23\.tv/i.test(url)) {
        const q = String(args?.quality ?? '') || '80'
        return {
          media_type: 'url',
          uri: `https://mock.bilivideo.com/v/${q}.mp4`,
          title: '示例视频（浏览器 mock）',
          mime_type: 'video/mp4',
          file_size: null,
          duration: null,
          thumbnail: null,
          qualities: [
            { id: '80', label: '1080P 高清' },
            { id: '64', label: '720P 超清' },
            { id: '32', label: '480P 清晰' },
          ],
          quality: q,
          source_url: url,
          via: 'mock/hancast-bilibili',
        } as T
      }
      // 网页地址在真后端里是「解不出可播源」而不是原样透传：mock 也必须失败，
      // 否则 dev 模式永远看不到前端那条真实报错分支
      if (!mimeMap[ext]) {
        let host = url
        try { host = new URL(url).host } catch { /* 非标准链接，按原文报出来 */ }
        throw new Error(
          `无法解析出可播放地址 — ${host}: 页面中未找到可播放的视频源（${host}），` +
          '该站点可能需要登录或由脚本动态加载（可为该站点添加解析规则，或在设置页安装规则包）')
      }
      return {
        media_type: 'url',
        uri: url,
        title: decodeURIComponent(url.split('/').pop()?.split('?')[0] || url) || url,
        mime_type: mimeMap[ext] ?? '',
        file_size: null,
        duration: null,
        thumbnail: null,
        source_url: url,
        via: 'direct',
      } as T
    }
    case 'plugin_list':
      return { plugins: mockPlugins.map((p) => ({ ...p, rules: p.rules.map((r) => ({ ...r })) })) } as T
    case 'rule_inventory':
      return mockInventory() as T
    case 'failure_list':
      return mockLedger() as T
    case 'failure_delete': {
      const host = String(args?.host ?? '').toLowerCase()
      const url = String(args?.url ?? '').toLowerCase()
      if (url) {
        for (const h of mockFailureHosts) {
          h.entries = h.entries.filter((e) => e.url.toLowerCase() !== url)
          h.count = h.entries.reduce((s, e) => s + e.count, 0)
        }
      } else if (host) {
        const i = mockFailureHosts.findIndex((h) => h.host === host)
        if (i >= 0) mockFailureHosts.splice(i, 1)
      }
      for (let j = mockFailureHosts.length - 1; j >= 0; j--) {
        if (!mockFailureHosts[j].entries.length) mockFailureHosts.splice(j, 1)
      }
      return mockLedger() as T
    }
    case 'failure_clear':
      mockFailureHosts.length = 0
      return mockLedger() as T
    case 'cast_failure_list':
      return mockCastLedger() as T
    case 'cast_failure_clear':
      mockCastFailures.length = 0
      return mockCastLedger() as T
    case 'subtitle_apply':
      return { ok: true, status: 'running' } as T
    case 'subtitle_status':
      return { status: 'idle', progress: 0, message: '', path: '' } as T
    case 'start_remote_control':
      return { ok: true, url: 'http://192.168.1.5:8899/r/demo-token/', port: 8899 } as T
    case 'stop_remote_control':
      return { ok: true } as T
    case 'remote_status':
      return { running: false, url: '', port: 0 } as T
    case 'remote_update_ui':
      return { ok: true } as T
    case 'probe_url':
      return { ok: true, status: 200, ms: 12, final_url: String(args?.url ?? '') } as T
    case 'plugin_check_updates': {
      const installed = new Map(mockPlugins.map((p) => [p.name, p.version]))
      const cmp = (v: string) => v.split('.').map((n) => parseInt(n, 10) || 0)
      const newer = (a: string, b: string) => {
        const x = cmp(a), y = cmp(b)
        for (let i = 0; i < Math.max(x.length, y.length); i++) {
          const d = (x[i] ?? 0) - (y[i] ?? 0)
          if (d !== 0) return d > 0
        }
        return false
      }
      const updates: PackUpdateEntry[] = []
      const available: PackIndexEntry[] = []
      for (const meta of mockIndexPacks) {
        const current = installed.get(meta.name)
        if (current === undefined) available.push(meta)
        else if (newer(meta.version, current))
          updates.push({ ...meta, current })
      }
      return {
        index_url: 'https://example.invalid/rule-packs/index.json',
        updates, available, installed: mockPlugins.length,
      } as T
    }
    case 'plugin_pull': {
      const name = String(args?.name ?? '')
      const meta = mockIndexPacks.find((p) => p.name === name)
      if (!meta) throw new Error(`mock: 索引里没有 ${name}`)
      const existing = mockPlugins.find((p) => p.name === name)
      if (existing) existing.version = meta.version
      else mockPlugins.push({
        name, version: meta.version, author: 'HanCast',
        description: meta.description,
        rules: [{ id: `${name}-main`, name: 'main', hosts: ['example.com'], stage: 'page', enabled: true }],
      })
      return { plugins: mockPlugins.map((p) => ({ ...p, rules: p.rules.map((r) => ({ ...r })) })) } as T
    }
    case 'plugin_import': {
      const name = args?.url
        ? decodeURIComponent(String(args.url).split('/').pop() || 'plugin').replace(/\.zip$/i, '')
        : 'imported-plugin'
      const existing = mockPlugins.find((p) => p.name === name)
      const plugin: PluginInfo = existing ?? {
        name,
        version: '0.1.0',
        author: 'mock',
        description: '',
        rules: [],
      }
      if (!existing) mockPlugins.push(plugin)
      plugin.rules = [
        { id: 'main', name: 'main', hosts: ['example.com'], stage: 'page', enabled: true },
      ]
      return { plugins: mockPlugins.map((p) => ({ ...p, rules: p.rules.map((r) => ({ ...r })) })) } as T
    }
    case 'plugin_remove': {
      const name = String(args?.name ?? '')
      const idx = mockPlugins.findIndex((p) => p.name === name)
      if (idx >= 0) mockPlugins.splice(idx, 1)
      return { plugins: mockPlugins.map((p) => ({ ...p, rules: p.rules.map((r) => ({ ...r })) })) } as T
    }
    case 'plugin_set_rule_enabled': {
      const plugin = mockPlugins.find((p) => p.name === String(args?.plugin ?? ''))
      const rule = plugin?.rules.find((r) => r.id === String(args?.rule ?? ''))
      if (rule) rule.enabled = Boolean(args?.enabled)
      return { plugins: mockPlugins.map((p) => ({ ...p, rules: p.rules.map((r) => ({ ...r })) })) } as T
    }
    case 'plugin_test': {
      const raw = String(args?.text ?? '')
      const urlMatch = raw.match(/https?:\/\/[^\s"'<>，。；！？、【】]+/i)
      const url = urlMatch ? urlMatch[0] : ''
      if (!url) throw new Error('mock: 未找到链接')
      // 同步返回结果（无 task_id），走调用方的「直接结果」兼容通道
      return {
        media_type: 'url',
        uri: url,
        title: decodeURIComponent(url.split('/').pop()?.split('?')[0] || url) || url,
        mime_type: 'video/mp4',
        file_size: null,
        duration: null,
        thumbnail: null,
        via: 'mock/main',
      } as T
    }
    case 'get_cast_url':
      return {
        url: 'http://example.com/video.mp4',
        title: 'Sample Video',
        duration: '00:05:30',
        position: '00:02:15',
        status: 'PLAYING',
      } as T
    case 'stop_cast':
      return { ok: true, stopped: [], control_failed: [], reasons: {} } as T
    case 'get_guard_devices':
      return {
        trusted: [],
        blacklisted: [],
      } as T
    case 'get_guard_settings':
      return {
        enabled: true,
        confirm_timeout: 15,
      } as T
    case 'respond_cast_confirm':
      return true as T
    case 'remove_guard_device':
      return true as T
    case 'set_guard_policy':
      return true as T
    case 'save_guard_settings':
      return {} as T
    case 'check_update': {
      if (mockUpdateMode === 'off') {
        return {
          has_update: false,
          current: '2.4.15',
          latest: '2.4.15',
          url: '',
          body: '',
          source: 'github',
        } as T
      }
      const os = mockUpdateOs()
      const assets = mockUpdateAssets(os)
      return {
        has_update: true,
        current: '2.4.15',
        // 远端版本刻意不用字面量，见 MOCK_UPDATE_REMOTE
        latest: MOCK_UPDATE_REMOTE,
        url: `https://github.com/pingod/HanCast/releases/tag/v${MOCK_UPDATE_REMOTE}`,
        body: '### 变更\n- 应用内更新：发现新版可以直接下、直接装\n- 国内镜像开关搬进更新弹窗',
        source: 'github',
        platform: { os, arch: 'x86_64' },
        assets,
        selected: assets[0],
        no_asset_for_platform: '',
      } as T
    }
    case 'update_release_info': {
      const os = mockUpdateOs()
      const assets = mockUpdateAssets(os)
      return {
        tag: `v${MOCK_UPDATE_REMOTE}`, version: MOCK_UPDATE_REMOTE,
        release_url: `https://github.com/pingod/HanCast/releases/tag/v${MOCK_UPDATE_REMOTE}`,
        platform: { os, arch: 'x86_64' }, assets, selected: assets[0],
        no_asset_for_platform: '', via: '',
      } as T
    }
    case 'update_download_start': {
      mockUpdateDownload.active = true
      mockUpdateDownload.done = false
      mockUpdateDownload.ticks = 0
      mockUpdateDownload.asset = String(args?.asset || '')
      const picked = mockUpdateAssets(mockUpdateOs()).find((a) => a.name === mockUpdateDownload.asset)
        || mockUpdateAssets(mockUpdateOs())[0]
      mockUpdateDownload.asset = picked.name
      return { ...mockUpdateTask(), status: 'pending', stage: 'connecting', percent: 0,
        received: 0, speed: 0, asset: picked.name, kind: picked.kind } as T
    }
    case 'update_download_status': {
      if (!mockUpdateDownload.active && !mockUpdateDownload.done) return { status: 'idle' } as T
      if (!mockUpdateDownload.done) mockUpdateDownload.ticks += 1
      return mockUpdateTask() as T
    }
    case 'update_download_cancel':
      mockUpdateDownload.active = false
      mockUpdateDownload.done = false
      mockUpdateDownload.ticks = 0
      return { status: 'cancelled', stage: 'cancelled', error: '已取消下载（半份文件已删除）' } as T
    case 'update_install_plan': {
      const task = mockUpdateTask()
      // 与壳层同一分叉：能自动装的回真实 kind，要提权的回 'command' + 命令原文
      const commandKind = ['deb', 'rpm', 'arch', 'msi']
      const manual = commandKind.includes(String(task.kind))
      return {
        ok: true, kind: manual ? 'command' : task.kind, asset_kind: task.kind,
        path: task.dest || '', asset: task.asset, version: task.version,
        sha256: task.sha256_actual, verified: true, auto: !manual,
        command: manual ? `sudo apt install "${task.dest || ''}"` : undefined,
      } as T
    }
    case 'update_apply': {
      const task = mockUpdateTask()
      // 浏览器里没有壳层：能自动装的那条按「已开始安装」回（真应用会直接退出，
      // 界面就停在「正在退出并安装…」，这条正是要验的形态）；要提权的回 manual
      const commandKind = ['deb', 'rpm', 'arch', 'msi']
      if (commandKind.includes(String(task.kind))) {
        // manual 这条与壳层同形：把 plan 一起带回，界面直接从里面取命令
        return {
          ok: false, manual: true,
          plan: {
            kind: 'command', asset_kind: task.kind, path: task.dest || '',
            asset: task.asset, version: task.version, auto: false,
            command: `sudo apt install "${task.dest || ''}"`,
          },
        } as T
      }
      return {
        ok: true, kind: task.kind, path: task.dest || '',
        log: '/mock/updates/update-apply.log', helper: '/tmp/hancast-apply.sh',
      } as T
    }
    case 'open_update_dir':
      return { ok: true, path: '/mock/updates' } as T
    case 'ignore_update_version':
      return true as T
    case 'get_update_channel':
      return 'github' as T
    case 'open_store_page':
      return 'protocol' as T
    case 'export_logs':
      return true as T
    case 'list_screen_sources':
      return {
        screens: [{ id: 'desktop', title: '整个屏幕' }],
        windows: [],
        audio_inputs: [
          { name: '麦克风 (Realtek)', kind: 'mic' },
          { name: '立体声混音', kind: 'system' },
        ],
        platform: /Mac|iPhone|iPad/.test(navigator.platform) ? 'darwin' : 'win32',
        ffmpeg: mockFfmpegStatus(),
      } as T
    case 'start_screen_cast':
      return { ok: true, target: 'browser', session_id: 'abc123', watch_url: 'http://127.0.0.1:8765/r/abc123' } as T
    case 'stop_screen_cast':
      return { ok: true, control_failed: [], reasons: {} } as T
    case 'screen_cast_status':
      return { running: false, ffmpeg: { ok: true } } as T
    case 'set_ffmpeg_path': {
      const p = String(args?.path ?? '').trim()
      if (!p) return { ok: false, error: '请输入 FFmpeg 可执行文件路径' } as T
      mockFfmpegManual = p
      return { ok: true } as T
    }
    case 'ffmpeg_status':
      return mockFfmpegStatus() as T
    case 'ffmpeg_download_start':
      mockFfmpegDownload.active = true
      mockFfmpegDownload.ticks = 0
      return {
        status: 'pending',
        stage: 'connecting',
        task_id: 'mock-ffmpeg-download',
        url: mockFfmpegStatus().download.url,
        error: null,
      } as T
    case 'ffmpeg_download_status': {
      if (!mockFfmpegDownload.active && !mockFfmpegDownload.done) {
        return { status: 'idle' } as T
      }
      if (mockFfmpegDownload.done) {
        const s = mockFfmpegStatus()
        return {
          status: 'done',
          stage: 'done',
          percent: 100,
          result: { ok: true, paths: [s.path ?? '', ''].filter(Boolean), dir: s.managed_dir },
          error: null,
        } as T
      }
      mockFfmpegDownload.ticks += 1
      if (mockFfmpegFail && mockFfmpegDownload.ticks >= 3) {
        mockFfmpegDownload.active = false
        const failUrl = mockFfmpegStatus().download.url
        return {
          status: 'error',
          stage: 'failed',
          error: `连接下载源失败（${failUrl}）` +
            ' — [Errno 8] nodename nor servname provided, or not known ← gaierror(-2)',
          url: failUrl,
        } as T
      }
      if (mockFfmpegDownload.ticks >= 8) {
        mockFfmpegDownload.active = false
        mockFfmpegDownload.done = true
        return { status: 'pending', stage: 'verifying', percent: 100 } as T
      }
      const percent = mockFfmpegDownload.ticks * 12
      return {
        status: 'pending',
        stage: percent < 100 ? 'downloading' : 'extracting',
        received: percent * 11_477,
        total: 114_768_076,
        percent,
        speed: 1_100_000,
        elapsed: mockFfmpegDownload.ticks,
        url: mockFfmpegStatus().download.url,
      } as T
    }
    case 'open_ffmpeg_dir':
      return { ok: true, path: mockFfmpegStatus().managed_dir } as T
    case 'mirror_status':
      return mockMirrorStatus() as T
    case 'mirror_devices':
      return { devices: mockMirrorDevices, error: null, tools: mockMirrorTools() } as T
    case 'mirror_connect': {
      const address = String(args?.address ?? '').trim()
      if (!/^([A-Za-z0-9._\-]+|\[[0-9a-fA-F:]+\]):\d{1,5}$/.test(address)) {
        return { ok: false, error: '地址格式应为 IP:端口（例如 192.168.1.20:5555）' } as T
      }
      return { ok: true, address, message: `connected to ${address}` } as T
    }
    case 'mirror_start': {
      const serial = String((args?.params as { serial?: string } | undefined)?.serial ?? '')
      if (!serial) return { ok: false, error: '请先选择一台设备' } as T
      mockMirrorRunning = true
      return { ...mockMirrorStatus(), ok: true } as T
    }
    case 'mirror_stop':
      mockMirrorRunning = false
      return { ...mockMirrorStatus(), ok: true, stopped: true } as T
    case 'mirror_set_tool_path': {
      const tool = String(args?.tool ?? '')
      const path = String(args?.path ?? '').trim()
      if (tool !== 'adb' && tool !== 'scrcpy') return { ok: false, error: `未知工具：${tool}` } as T
      if (path && !path.startsWith('/')) {
        return { ok: false, error: 'mock: 请填写绝对路径' } as T
      }
      return { ok: true } as T
    }
    case 'add_device': {
      const addr = String(args?.address ?? '').trim()
      if (!addr) throw new Error('请输入设备 IP 或描述地址')
      if (!mockManualDevices.includes(addr)) mockManualDevices.push(addr)
      return mockManualDevice(addr) as T
    }
    case 'add_local_device':
      return mockManualDevice('192.168.1.5:8080') as T
    case 'get_manual_devices':
      return [...mockManualDevices] as T
    case 'remove_manual_device': {
      const target = String(args?.target ?? '').trim()
      if (!target) throw new Error('要删除的地址不能为空')
      const i = mockManualDevices.indexOf(target)
      if (i >= 0) mockManualDevices.splice(i, 1)
      return undefined as T
    }
    case 'get_hidden_devices':
      return [
        { udn: 'uuid:mock-hidden-1', name: '客厅电视', ip: '192.168.1.44', device_type: 'MediaRenderer', online: true, is_self: false },
        { udn: 'uuid:mock-hidden-2', name: '3f2a91bc', ip: '', device_type: 'unknown', online: false, is_self: false },
      ] as T
    case 'unhide_device': {
      const id = String(args?.id ?? '')
      if (!id) throw new Error('缺少设备 id')
      return undefined as T
    }
    case 'get_logs': {
      // dev 模式：样本行覆盖多模块/多级别，过滤器才看得出效果
      // get_logs 走 Rust 的 params 形参，所以查询条件在 args.params 里
      const q = (args?.params ?? args ?? {}) as Record<string, unknown>
      const sample = [
        { ts: '2026-10-12 10:00:00,000', module: 'hancast.ssdp', level: 'INFO', msg: 'SSDP search sent on 192.168.1.5:54641' },
        { ts: '2026-10-12 10:00:01,120', module: 'hancast.screencast', level: 'WARNING', msg: 'DLNA target did not fetch the playlist within 12s' },
        { ts: '2026-10-12 10:00:02,480', module: 'hancast.media', level: 'ERROR', msg: 'resolve_share failed: 403 for https://v.douyin.com/xxxx' },
        { ts: '2026-10-12 10:00:03,900', module: 'hancast.commands', level: 'DEBUG', msg: 'recv start_screen_cast {"target":"browser"}' },
      ].map((l) => ({ ...l, raw: `[${l.ts}] ${l.module} ${l.level}: ${l.msg}` }))
      const wantModule = q.module ? String(q.module) : ''
      const wantLevel = q.level ? String(q.level).toUpperCase() : ''
      const kw = q.keyword ? String(q.keyword).toLowerCase() : ''
      const lines = sample.filter((l) =>
        (!wantModule || l.module.startsWith(wantModule)) &&
        (!wantLevel || l.level === wantLevel) &&
        (!kw || l.raw.toLowerCase().includes(kw))
      )
      // 查询条件（含 limit）都在 args.params 里：Rust 的 get_logs 只收一个
      // params 形参，早先从 args.limit 读永远是 undefined，面板的档位形同虚设。
      const limit = Math.max(1, Number(q.limit ?? 400))
      return {
        lines: lines.slice(-limit),
        total: lines.length,
        truncated: false,
        path: 'hancast.log',
        level: mockLogLevel,
        modules: [
          { id: 'hancast.ssdp', label: '设备发现 (SSDP/UPnP)' },
          { id: 'hancast.screencast', label: '屏幕投屏' },
          { id: 'hancast.media', label: '媒体与链接解析' },
          { id: 'hancast.commands', label: '命令处理' },
        ],
      } as T
    }
    case 'set_log_level':
      mockLogLevel = String(args?.level ?? 'INFO').toUpperCase()
      return { ok: true, level: mockLogLevel } as T
    default:
      return {} as T
  }
}

// ── Public API ──

// Device management
export async function getDevices(): Promise<Device[]> {
  const invoke = await initInvoke()
  return invoke<Device[]>('get_devices')
}

export async function refreshDevices(): Promise<Device[]> {
  const invoke = await initInvoke()
  return invoke<Device[]>('refresh_devices')
}

export async function setDefaultDevice(id: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('set_default_device', { id })
}

export async function renameDevice(id: string, name: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('rename_device', { id, name })
}

export async function removeDevice(id: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('remove_device', { id })
}

export async function hideDevice(id: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('hide_device', { id })
}

/** 取消隐藏：把设备从隐藏列表里移除，重新出现在设备列表里 */
export async function unhideDevice(id: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('unhide_device', { id })
}

/** 隐藏设备条目（Sidecar 按 UDN 回查补了名字与在离线，查不到则退回 UDN 尾段） */
export interface HiddenDevice {
  udn: string
  name: string
  ip: string
  device_type: string
  online: boolean
  /** 就是本程序自己的渲染端（隐藏它是正常状态，别让用户以为出了 bug） */
  is_self?: boolean
}

export async function getHiddenDevices(): Promise<HiddenDevice[]> {
  const invoke = await initInvoke()
  return invoke<HiddenDevice[]>('get_hidden_devices')
}

/** 手动添加设备：IP / IP:端口 / 完整 description.xml 地址 */
export async function addDevice(address: string): Promise<Device> {
  const invoke = await initInvoke()
  return invoke<Device>('add_device', { address })
}

/** 把「本机」加进设备列表：HanCast 自己也是 DLNA 渲染端，可用于自己投自己 */
export async function addLocalDevice(): Promise<Device> {
  const invoke = await initInvoke()
  return invoke<Device>('add_local_device')
}

/** 已持久化的手动设备地址（重启后仍会自动重连） */
export async function getManualDevices(): Promise<string[]> {
  const invoke = await initInvoke()
  return invoke<string[]>('get_manual_devices')
}

/** 删除一条手动设备地址（不动已发现的设备；地址填错时唯一的出口） */
export async function removeManualDevice(target: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('remove_manual_device', { target })
}

// Media parsing
export async function parseMediaFile(filePath: string): Promise<MediaInfo> {
  const invoke = await initInvoke()
  return invoke<MediaInfo>('parse_media_file', { filePath })
}

export async function parseMediaUrl(url: string): Promise<MediaInfo> {
  const invoke = await initInvoke()
  return invoke<MediaInfo>('parse_media_url', { url })
}

/** 文件夹投屏：列出目录下可投屏的媒体文件（后端按文件名自然序返回） */
export interface FolderListing {
  folder: string
  files: MediaInfo[]
}

export async function listFolderMedia(folderPath: string): Promise<FolderListing> {
  const invoke = await initInvoke()
  return invoke<FolderListing>('list_folder_media', { folderPath })
}

/** 分享文本解析结果：MediaInfo + 提取出的原始地址与解析通道 */
export type ShareResolveResult = MediaInfo & {
  source_url?: string
  /** 解析通道：内置平台 / 站点规则 id / JS 插件的「插件名/规则名」 */
  via?: string
  author?: string
  bvid?: string
}

interface ResolveTaskStart {
  task_id: string
  status: 'pending'
}
interface ResolveTaskEntry {
  status: 'pending' | 'done' | 'error'
  result?: ShareResolveResult
  error?: string
}

/**
 * 从任意粘贴文本（分享口令/短链/网页/直链）解析可播放媒体。
 * 后端为异步任务：resolve_share 立即返回 task_id，轮询 get_resolve_result
 * 直到 done/error（sidecar 单条解析预算 25s，这里给 45s 兜底）。
 */
export async function resolveShare(text: string, quality = ''): Promise<ShareResolveResult> {
  const invoke = await initInvoke()
  const start = await invoke<ResolveTaskStart & Partial<ShareResolveResult>>(
    'resolve_share', { text, quality })

  // 兼容直接返回结果的实现（浏览器 mock / 旧版）
  if (!start.task_id) {
    if (!start.uri) throw new Error('解析结果为空')
    return start as ShareResolveResult
  }

  const deadline = Date.now() + 45_000
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 400))
    const entry = await invoke<ResolveTaskEntry>('get_resolve_result', {
      taskId: start.task_id,
    })
    if (entry.status === 'done' && entry.result) return entry.result
    if (entry.status === 'error') throw new Error(entry.error || '解析失败')
  }
  throw new Error('解析超时，请稍后重试')
}

// ── 解析插件（JS 规则包）管理 ──

/** 插件内单条规则元信息（不含 resolve 函数） */
export interface PluginRuleInfo {
  id: string
  name: string
  hosts: string[]
  stage: 'url' | 'page'
  enabled: boolean
}

export interface PluginInfo {
  name: string
  version: string
  author: string
  description: string
  rules: PluginRuleInfo[]
  broken?: boolean
  error?: string
  update_url?: string
}

/** 官方索引里的一个包条目 */
export interface PackIndexEntry {
  name: string
  version: string
  url: string
  description: string
  sha256?: string
}

/** 已装包有新版本 */
export interface PackUpdateEntry extends PackIndexEntry {
  current: string
}

export interface PackUpdateCheck {
  index_url: string
  updates: PackUpdateEntry[]
  available: PackIndexEntry[]
  installed: number
}

/** 外置声明式 JSON 规则（<配置目录>/share_rules/*.json） */
export interface DeclarativeRuleInfo {
  name: string
  file: string
  hosts: string[]
  stage: string
  enabled: boolean
  steps?: number
  error?: string
}

export interface RuleInventory {
  rules_dir: string
  script_packs: PluginInfo[]
  declarative: DeclarativeRuleInfo[]
}

/** 解析失败台账：一条没解出来的地址 */
export interface FailureEntry {
  url: string
  error: string
  count: number
  last_at: number
}

/** 台账里按域名分组的一堆 */
export interface FailureHost {
  host: string
  count: number
  first_at: number
  last_at: number
  entries: FailureEntry[]
}

export interface FailureLedger {
  enabled: boolean
  path: string
  hosts: FailureHost[]
  total: number
}

/** 投屏（出站）失败台账的一条：哪台设备、卡在哪一步、错误原文 */
export interface CastFailureEntry {
  at: number
  device_id: string
  device_name: string
  stage: string
  stage_label: string
  error: string
  url: string
  count: number
}

export interface CastFailureLedger {
  path: string
  entries: CastFailureEntry[]
  total: number
}

export interface ProbeResult {
  ok: boolean
  status: number
  ms: number
  final_url?: string
  error?: string
}

export async function pluginList(): Promise<PluginInfo[]> {
  const invoke = await initInvoke()
  const resp = await invoke<{ plugins: PluginInfo[] }>('plugin_list', {})
  return resp.plugins ?? []
}

export async function pluginImportFile(filePath: string): Promise<PluginInfo[]> {
  const invoke = await initInvoke()
  const resp = await invoke<{ plugins: PluginInfo[] }>('plugin_import', { filePath })
  return resp.plugins ?? []
}

export async function pluginImportData(dataBase64: string): Promise<PluginInfo[]> {
  const invoke = await initInvoke()
  const resp = await invoke<{ plugins: PluginInfo[] }>('plugin_import', { dataBase64 })
  return resp.plugins ?? []
}

export async function pluginImportUrl(url: string): Promise<PluginInfo[]> {
  const invoke = await initInvoke()
  const resp = await invoke<{ plugins: PluginInfo[] }>('plugin_import', { url })
  return resp.plugins ?? []
}

export async function pluginRemove(name: string): Promise<PluginInfo[]> {
  const invoke = await initInvoke()
  const resp = await invoke<{ plugins: PluginInfo[] }>('plugin_remove', { name })
  return resp.plugins ?? []
}

export async function pluginSetRuleEnabled(
  plugin: string,
  rule: string,
  enabled: boolean,
): Promise<PluginInfo[]> {
  const invoke = await initInvoke()
  const resp = await invoke<{ plugins: PluginInfo[] }>('plugin_set_rule_enabled', {
    plugin,
    rule,
    enabled,
  })
  return resp.plugins ?? []
}

/**
 * 规则总览：脚本包 / 声明式 JSON 两种来源一屏列全。
 */
export async function ruleInventory(): Promise<RuleInventory> {
  const invoke = await initInvoke()
  const resp = await invoke<RuleInventory>('rule_inventory', {})
  return {
    rules_dir: resp.rules_dir ?? '',
    script_packs: resp.script_packs ?? [],
    declarative: resp.declarative ?? [],
  }
}

/** 解析失败台账：哪些站解不出来、卡在哪一步（按域名分组，供以后写规则） */
export async function failureList(): Promise<FailureLedger> {
  const invoke = await initInvoke()
  return normalizeLedger(await invoke<FailureLedger>('failure_list', {}))
}

/** 删台账里的一个域名（传 host）或其中一条地址（传 url） */
export async function failureDelete(host = '', url = ''): Promise<FailureLedger> {
  const invoke = await initInvoke()
  return normalizeLedger(
    await invoke<FailureLedger>('failure_delete', { host: host || null, url: url || null }),
  )
}

export async function failureClear(): Promise<FailureLedger> {
  const invoke = await initInvoke()
  return normalizeLedger(await invoke<FailureLedger>('failure_clear', {}))
}

function normalizeCastLedger(resp: CastFailureLedger): CastFailureLedger {
  return { path: resp.path ?? '', entries: resp.entries ?? [], total: resp.total ?? 0 }
}

/** 投屏失败台账（出站） */
export async function castFailureList(): Promise<CastFailureLedger> {
  const invoke = await initInvoke()
  return normalizeCastLedger(await invoke<CastFailureLedger>('cast_failure_list', {}))
}

export async function castFailureClear(): Promise<CastFailureLedger> {
  const invoke = await initInvoke()
  return normalizeCastLedger(await invoke<CastFailureLedger>('cast_failure_clear', {}))
}

/** 1 秒预算探一次地址是否还活着（历史条目重投前预检） */
export async function probeUrl(url: string, timeout = 1.0): Promise<ProbeResult> {
  const invoke = await initInvoke()
  const resp = await invoke<ProbeResult>('probe_url', { url, timeout })
  return { ok: resp.ok === true, status: resp.status ?? 0, ms: resp.ms ?? 0,
           final_url: resp.final_url, error: resp.error }
}

/** 外挂字幕内封任务状态 */
export interface SubtitleTask { status: 'idle' | 'running' | 'done' | 'error'; progress: number; message: string; path: string }

/** 把字幕文件封进当前视频并重投同一台设备 */
export async function subtitleApply(deviceId: string, subtitlePath: string): Promise<{ ok: boolean; status: string }> {
  const invoke = await initInvoke()
  return await invoke<{ ok: boolean; status: string }>('subtitle_apply', { deviceId, subtitlePath })
}

export async function subtitleStatus(deviceId: string): Promise<SubtitleTask> {
  const invoke = await initInvoke()
  const r = await invoke<SubtitleTask>('subtitle_status', { deviceId })
  return { status: (r?.status as any) ?? 'idle', progress: r?.progress ?? 0, message: r?.message ?? '', path: r?.path ?? '' }
}

/** 启动手机遥控器页：返回局域网地址（手机浏览器直接打开） */
export interface RemoteControlInfo { ok: boolean; url: string; port: number; running?: boolean }
export async function startRemoteControl(): Promise<RemoteControlInfo> {
  const invoke = await initInvoke()
  const r = await invoke<RemoteControlInfo>('start_remote_control', {})
  return { ok: r?.ok !== false, url: r?.url ?? '', port: r?.port ?? 0 }
}

export async function stopRemoteControl(): Promise<void> {
  const invoke = await initInvoke()
  await invoke('stop_remote_control', {})
}

export async function remoteStatus(): Promise<RemoteControlInfo> {
  const invoke = await initInvoke()
  const r = await invoke<RemoteControlInfo>('remote_status', {})
  return { ok: r?.running === true, url: r?.url ?? '', port: r?.port ?? 0 }
}

/** 把前端权威状态（队列/历史/播放模式/播完即停）同步给手机遥控器页 */
export interface RemoteUiSnapshot {
  queue?: Array<{ title: string; playing?: boolean }>
  history?: Array<{ title: string; device_name?: string; kind?: string; thumbnail?: string | null }>
  play_mode?: string
  stop_after_current?: boolean
}
export async function remoteUpdateUi(payload: RemoteUiSnapshot): Promise<void> {
  try {
    const invoke = await initInvoke()
    await invoke('remote_update_ui', { payload })
  } catch {
    /* 遥控器页同步是便利功能，失败不打断主流程 */
  }
}

function normalizeLedger(resp: FailureLedger): FailureLedger {
  return {
    enabled: resp.enabled !== false,
    path: resp.path ?? '',
    hosts: resp.hosts ?? [],
    total: resp.total ?? 0,
  }
}

/** 对照官方索引：哪些包有新版本、哪些还没装（indexUrl 留空走后台参数） */
export async function pluginCheckUpdates(
  indexUrl = '',
): Promise<PackUpdateCheck> {
  const invoke = await initInvoke()
  const resp = await invoke<PackUpdateCheck>('plugin_check_updates', {
    indexUrl: indexUrl || null,
  })
  return {
    index_url: resp.index_url ?? '',
    updates: resp.updates ?? [],
    available: resp.available ?? [],
    installed: resp.installed ?? 0,
  }
}

/** 从索引装/更新一个包；indexUrl 留空走后台参数里的官方索引。
 * 摘要校验在后端完成：包按索引条目下载，sha256 对不上就不落盘。 */
export async function pluginPull(name: string, indexUrl = ''): Promise<PluginInfo[]> {
  const invoke = await initInvoke()
  const resp = await invoke<{ plugins: PluginInfo[] }>('plugin_pull', {
    name,
    indexUrl: indexUrl || null,
  })
  return resp.plugins ?? []
}

/**
 * 用一段分享文本试跑某插件，复用 resolveShare 的任务轮询通道。
 */
export async function pluginTest(plugin: string, text: string): Promise<ShareResolveResult> {
  const invoke = await initInvoke()
  const start = await invoke<{ task_id?: string } & Partial<ShareResolveResult>>(
    'plugin_test', { plugin, text })

  if (!start.task_id) {
    if (!start.uri) throw new Error('解析结果为空')
    return start as ShareResolveResult
  }

  const deadline = Date.now() + 45_000
  while (Date.now() < deadline) {
    await new Promise((r) => setTimeout(r, 400))
    const entry = await invoke<ResolveTaskEntry>('get_resolve_result', {
      taskId: start.task_id,
    })
    if (entry.status === 'done' && entry.result) return entry.result
    if (entry.status === 'error') throw new Error(entry.error || '解析失败')
  }
  throw new Error('解析超时，请稍后重试')
}

/**
 * 读取系统剪贴板文本。
 *
 * macOS 的 WKWebView 不给页面 clipboard-read 权限，navigator.clipboard.readText()
 * 会静默 reject，所以优先走 Rust 侧；浏览器开发模式再回退到 Web API。
 */
export async function readClipboardText(): Promise<string> {
  const invoke = await initInvoke()
  try {
    const text = await invoke<string>('read_clipboard')
    if (typeof text === 'string' && text) return text
  } catch {
    /* 旧版 Rust 无此命令，落到 Web API */
  }
  try {
    return await navigator.clipboard.readText()
  } catch {
    return ''
  }
}

/** 写入系统剪贴板，失败抛错交由调用方降级处理。 */
export async function writeClipboardText(text: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('write_clipboard', { text })
}

// Cast control — all commands accept optional deviceId for multi-device support
export async function startCast(deviceId: string, mediaUri: string, mimeType?: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('start_cast', { deviceId, mediaUri, mimeType })
}

// 停止类命令的返回体：control_failed 是「本地会话已释放、但电视没确认收到
// Stop」的设备列表，前端必须据此提示，不能把「界面关了」当成「电视停了」。
export interface StopCastResult {
  ok: boolean
  stopped?: string[]
  control_failed?: string[]
  reasons?: Record<string, string>
  already_stopped?: boolean
}

/** 界面用的停止告警：哪些设备没确认收到 Stop、以及后端给的原因 */
export interface StopWarning {
  devices: string[]
  reasons: string[]
}

export async function stopCast(deviceId?: string): Promise<StopCastResult> {
  const invoke = await initInvoke()
  return invoke<StopCastResult>('stop_cast', deviceId ? { deviceId } : {})
}

export async function pauseCast(deviceId?: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('pause_cast', deviceId ? { deviceId } : {})
}

export async function resumeCast(deviceId?: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('resume_cast', deviceId ? { deviceId } : {})
}

export async function seekCast(position: string, deviceId?: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('seek_cast', { position, ...(deviceId ? { deviceId } : {}) })
}

export async function getCastState(deviceId?: string): Promise<CastState> {
  const invoke = await initInvoke()
  return invoke<CastState>('get_cast_state', deviceId ? { deviceId } : {})
}

export async function getCastUrl(deviceId?: string): Promise<CastUrlInfo> {
  const invoke = await initInvoke()
  return invoke<CastUrlInfo>('get_cast_url', deviceId ? { deviceId } : {})
}

export async function setVolume(volume: number, deviceId?: string): Promise<number> {
  const invoke = await initInvoke()
  return invoke<number>('set_volume', { volume, ...(deviceId ? { deviceId } : {}) })
}

export async function setMute(muted: boolean, deviceId?: string): Promise<void> {
  const invoke = await initInvoke()
  await invoke('set_mute', { muted, ...(deviceId ? { deviceId } : {}) })
}

// Settings
export async function getSettings(): Promise<AppSettings> {
  const invoke = await initInvoke()
  return invoke<AppSettings>('get_settings')
}

export async function saveSettings(settings: Partial<AppSettings>): Promise<void> {
  const invoke = await initInvoke()
  await invoke('save_settings', { settings })
}

export async function listNetworkInterfaces(): Promise<NetworkInterfacesInfo> {
  const invoke = await initInvoke()
  return invoke<NetworkInterfacesInfo>('list_network_interfaces')
}

/** 后台可调参数登记表（后端 params.py 渲染设置页用） */
export async function getParams(): Promise<ParamSpec[]> {
  const invoke = await initInvoke()
  const res = await invoke<{ specs: ParamSpec[] }>('get_params')
  return res.specs ?? []
}

/** 提交参数改动，返回校验结果与最新登记表 */
export async function saveParams(values: Record<string, number | boolean | string>): Promise<SaveParamsResult> {
  const invoke = await initInvoke()
  return invoke<SaveParamsResult>('save_params', { values })
}

// Autostart
export async function getAutostart(): Promise<boolean> {
  const invoke = await initInvoke()
  return invoke<boolean>('get_autostart')
}

export async function setAutostart(enabled: boolean): Promise<void> {
  const invoke = await initInvoke()
  await invoke('set_autostart', { enabled })
}

// Window control
export async function minimizeWindow(): Promise<void> {
  try {
    const invoke = await initInvoke()
    await invoke('minimize_window')
  } catch {
    // Ignore in browser dev
  }
}

export async function closeWindow(): Promise<void> {
  try {
    const invoke = await initInvoke()
    await invoke('close_window')
  } catch {
    // Ignore in browser dev
  }
}

// ── Device Guard ──

export async function respondCastConfirm(
  requestId: string,
  approved: boolean,
  policy: string,
): Promise<boolean> {
  const invoke = await initInvoke()
  return invoke<boolean>('respond_cast_confirm', { requestId, approved, policy })
}

export async function getGuardDevices(): Promise<GuardDevicesResponse> {
  const invoke = await initInvoke()
  return invoke<GuardDevicesResponse>('get_guard_devices')
}

export async function removeGuardDevice(deviceKey: string): Promise<boolean> {
  const invoke = await initInvoke()
  return invoke<boolean>('remove_guard_device', { deviceKey })
}

export async function setGuardPolicy(
  deviceKey: string,
  policy: 'trusted' | 'blacklisted',
): Promise<boolean> {
  const invoke = await initInvoke()
  return invoke<boolean>('set_guard_policy', { deviceKey, policy })
}

export async function getGuardSettings(): Promise<GuardSettings> {
  const invoke = await initInvoke()
  return invoke<GuardSettings>('get_guard_settings')
}

export async function saveGuardSettings(settings: {
  enabled?: boolean
  confirm_timeout?: number
}): Promise<void> {
  const invoke = await initInvoke()
  await invoke('save_guard_settings', { settings })
}

// ── Export Logs ──

export async function exportLogs(): Promise<boolean> {
  const invoke = await initInvoke()
  return invoke<boolean>('export_logs')
}

export async function getLogs(query: LogQuery = {}): Promise<LogPage> {
  const invoke = await initInvoke()
  return invoke<LogPage>('get_logs', { params: { ...query } })
}

export async function setLogLevel(level: string): Promise<{ ok: boolean; level: string }> {
  const invoke = await initInvoke()
  return invoke('set_log_level', { level })
}

/**
 * 把 WebView 里的报错送进同一份 hancast.log（后台日志面板里就能看见前端出了什么）。
 *
 * 为什么需要：界面上某块区域整个不见、按钮点了没反应，这类问题只发生在前端，
 * 后端日志里一个字都没有——2026-11-03 用户报「首页中间的媒体输入区自己消失了」，
 * 翻遍 hancast.log 只有 DLNA 的记录，完全查不下去。
 * 这个通道**自己绝不能再抛错**：它是在错误处理里被调用的，所以整段吞掉异常。
 */
export async function frontendLog(entry: {
  level?: 'error' | 'warn' | 'info'
  message: string
  stack?: string
  source?: string
}): Promise<void> {
  try {
    const invoke = await initInvoke()
    await invoke('frontend_log', {
      level: entry.level || 'error',
      message: entry.message,
      stack: entry.stack || '',
      source: entry.source || 'webview',
    })
  } catch {
    // 日志通道坏了就闭嘴，不能在这里引发新的错误
  }
}

// ── Update Check ──

export async function checkUpdate(currentVersion: string, force?: boolean): Promise<UpdateInfo> {
  const invoke = await initInvoke()
  return invoke<UpdateInfo>('check_update', { currentVersion, force })
}

export async function ignoreUpdateVersion(version: string): Promise<boolean> {
  const invoke = await initInvoke()
  return invoke<boolean>('ignore_update_version', { version })
}

// ── Update Channel ──

// ── 应用内更新（v2.4.12）──
//
// 与 FFmpeg 依赖下载同一套形状：start 立即返回、进度靠 status 轮询（1 秒一次），
// 差别是多了一条 cancel——安装包 55~204 MB，用户等得起但有权走开。

/** 某版本的产物清单（version 空 = 语义最新的已发布版） */
export async function updateReleaseInfo(version?: string): Promise<UpdateInfo & {
  tag?: string
  release_url?: string
  platform?: { os: string; arch: string }
  assets?: UpdateAsset[]
  selected?: UpdateAsset | null
  no_asset_for_platform?: string
}> {
  const invoke = await initInvoke()
  return invoke('update_release_info', { version: version || '' })
}

/** 起一次安装包下载（同名任务进行中时幂等返回当前任务） */
export async function updateDownloadStart(asset?: string, version?: string): Promise<UpdateTask> {
  const invoke = await initInvoke()
  return invoke<UpdateTask>('update_download_start', {
    asset: asset || '', version: version || '',
  })
}

export async function updateDownloadStatus(): Promise<UpdateTask> {
  const invoke = await initInvoke()
  return invoke<UpdateTask>('update_download_status')
}

/** 请求取消；**不等它停**，终态由下一次 status 给出 */
export async function updateDownloadCancel(): Promise<UpdateTask> {
  const invoke = await initInvoke()
  return invoke<UpdateTask>('update_download_cancel')
}

/** 已下好的产物该怎么装 */
export async function updateInstallPlan(): Promise<UpdatePlan> {
  const invoke = await initInvoke()
  return invoke<UpdatePlan>('update_install_plan')
}

/**
 * 退出并安装。
 *
 * 成功返回后本进程就没了，所以调用方**不要**等它的结果做任何收尾——
 * 界面要在调用之前就把话说完（「正在退出并安装」）。
 * `manual: true` 表示这类产物要提权（deb/rpm/Arch），命令在 `plan.command` 里。
 */
export async function updateApply(): Promise<UpdateApplyResult> {
  const invoke = await initInvoke()
  return invoke<UpdateApplyResult>('update_apply')
}

/** 打开存放安装包目录（路径由 Sidecar 报，前端不传路径） */
export async function openUpdateDir(): Promise<{ ok: boolean; path?: string; error?: string }> {
  const invoke = await initInvoke()
  return invoke('open_update_dir')
}

export async function isStoreVersion(): Promise<boolean> {
  try {
    const invoke = await initInvoke()
    return invoke<boolean>('is_store_version')
  } catch {
    return false
  }
}

/** 进程内判定好的更新渠道（github / store / off） */
export async function getUpdateChannel(): Promise<UpdateChannel> {
  const invoke = await initInvoke()
  return invoke<UpdateChannel>('get_update_channel')
}

/** 拉起微软商店详情页；返回 "protocol" 或 "web" */
export async function openStorePage(): Promise<string> {
  const invoke = await initInvoke()
  return invoke<string>('open_store_page')
}

// ── Screen Cast (电脑投屏) ──

export async function listScreenSources(): Promise<ScreenSources> {
  const invoke = await initInvoke()
  return invoke<ScreenSources>('list_screen_sources')
}

export async function startScreenCast(params: ScreenCastStartParams): Promise<{ ok: boolean; error?: string; watch_url?: string; session_id?: string; url?: string }> {
  const invoke = await initInvoke()
  return invoke('start_screen_cast', { params })
}

export async function stopScreenCast(): Promise<StopCastResult> {
  const invoke = await initInvoke()
  return invoke<StopCastResult>('stop_screen_cast')
}

export async function getScreenCastStatus(): Promise<ScreenCastState> {
  const invoke = await initInvoke()
  return invoke<ScreenCastState>('screen_cast_status')
}

export async function setFfmpegPath(path: string): Promise<{ ok: boolean; error?: string }> {
  const invoke = await initInvoke()
  return invoke('set_ffmpeg_path', { path })
}

/** FFmpeg/FFprobe 检测结果，供「需要下载运行依赖」弹窗与投屏门禁共用 */
export async function ffmpegStatus(refresh = false): Promise<FfmpegStatus> {
  const invoke = await initInvoke()
  return invoke<FfmpegStatus>('ffmpeg_status', { refresh })
}

/** 起一次后台下载（立即返回，进度靠 ffmpegDownloadStatus 轮询） */
export async function ffmpegDownloadStart(): Promise<FfmpegDownloadTask> {
  const invoke = await initInvoke()
  return invoke<FfmpegDownloadTask>('ffmpeg_download_start')
}

export async function ffmpegDownloadStatus(): Promise<FfmpegDownloadTask> {
  const invoke = await initInvoke()
  return invoke<FfmpegDownloadTask>('ffmpeg_download_status')
}

/** 在系统文件管理器里打开本程序存放依赖的目录 */
export async function openFfmpegDir(): Promise<{ ok: boolean; path?: string; error?: string }> {
  const invoke = await initInvoke()
  return invoke('open_ffmpeg_dir')
}

// ── 手机镜像接收（Android → 本机）──

export async function getMirrorStatus(refresh = false): Promise<MirrorStatus> {
  const invoke = await initInvoke()
  return invoke<MirrorStatus>('mirror_status', { refresh })
}

export async function listMirrorDevices(): Promise<MirrorDevicesReport> {
  const invoke = await initInvoke()
  return invoke<MirrorDevicesReport>('mirror_devices')
}

export async function connectMirrorDevice(address: string): Promise<MirrorConnectResult> {
  const invoke = await initInvoke()
  return invoke<MirrorConnectResult>('mirror_connect', { address })
}

export async function startMirror(params: MirrorStartParams): Promise<MirrorStartResult> {
  const invoke = await initInvoke()
  return invoke<MirrorStartResult>('mirror_start', { params })
}

export async function stopMirror(): Promise<{ ok: boolean; stopped?: boolean } & Partial<MirrorState>> {
  const invoke = await initInvoke()
  return invoke('mirror_stop')
}

export async function setMirrorToolPath(
  tool: 'adb' | 'scrcpy',
  path: string,
): Promise<{ ok: boolean; error?: string } & Partial<MirrorStatus>> {
  const invoke = await initInvoke()
  return invoke('mirror_set_tool_path', { tool, path })
}

// ── 系统通知 ────────────────────────────────────────────────
// 投屏失败时窗口常常已经收进托盘，界面里那条红字用户根本看不见——
// 电视返回的原因必须落到 OS 通知里，否则表现就是「点了没反应」。

let notifyGranted: Promise<boolean> | null = null

async function notificationModule() {
  try {
    return await import('@tauri-apps/plugin-notification')
  } catch {
    return null // 浏览器 dev，或没装插件的旧版壳层
  }
}

/** 权限只在真要发通知时申请一次；被拒不缓存，下次失败还能再问（用户可能后来在系统设置里放开） */
async function ensureNotifyPermission(): Promise<boolean> {
  if (notifyGranted) {
    const ok = await notifyGranted
    if (!ok) notifyGranted = null
    return ok
  }
  notifyGranted = (async () => {
    const n = await notificationModule()
    if (!n) return false
    try {
      if (await n.isPermissionGranted()) return true
      return (await n.requestPermission()) === 'granted'
    } catch {
      return false
    }
  })()
  return notifyGranted
}

/**
 * 窗口收进托盘时，界面里那条红字同样没人看得见——把窗口带回前台。
 * 只在真的不可见时做，避免用户正在别的程序里打字时被抢焦点。
 */
async function raiseIfHidden(): Promise<void> {
  try {
    const { getCurrentWindow } = await import('@tauri-apps/api/window')
    const win = getCurrentWindow()
    if (await win.isVisible()) return
    await win.show()
    await win.setFocus()
  } catch {
    /* 浏览器 dev，或旧壳层没给 is-visible 权限：通知照发，不为此改投屏流程 */
  }
}

/** 发一条系统通知。没权限 / 不在 Tauri 里就静默——调用方的界面提示仍然在。 */
export async function notify(title: string, body: string): Promise<void> {
  await raiseIfHidden()
  // macOS 交给壳层：插件那条路走的是已废弃的 NSUserNotificationCenter，在当前 macOS 上
  // 只把消息存进通知中心、不弹横幅（实测 presented=0），等于用户仍然看不见失败原因。
  // 其余平台这条命令返回错误，落回下面的插件路径。
  const invoke = await initInvoke()
  if (invoke) {
    try {
      await invoke('notify_os', { title, body })
      return
    } catch {
      /* 非 macOS，或旧壳层没这条命令 */
    }
  }
  if (!(await ensureNotifyPermission())) return
  const n = await notificationModule()
  if (!n) return
  try {
    n.sendNotification({ title, body })
  } catch {
    /* 通知本身失败不该再冒一层错，也不该影响投屏流程 */
  }
}
