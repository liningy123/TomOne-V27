# Muse 槽迭代 7–9 实机排障反馈（2026-12-15）

## 一句话结论

iter7/8/9 各自修复的问题都已在实机数据里确认生效；**但三轮通话全程 `call heard` 始终为 0、下行 `spk pcm peak=0`**。当前瓶颈已收敛到**采集任务循环本身太慢**（`iters` 只有 12–15，健康值 ≈50），本文给出三处根因线索和建议验证方法。

设备：Tom V27 双槽 ESP32 8MB；`ota_0` 小智 v1.8.13.42（含放开 OTA 的两处改动），`ota_1` Muse；小智 OTA 走 `POST /do_update`；Muse 日志经 UDP 5514 导出到 Mac。分区表已改为 assets 1M + model 1M（小智的 esp-sr 需要 model 分区，否则 WakeNet 初始化失败）。

## 参照基准：曾经是好的

12-14 23:17，tail-hold 版（iter4 源码 + 手工修复）实机日志：

```
call heard: 已经说完了，你抓包吧.
spk pcm peak=7238 pushed=9600 sil_drop=0
call uplink ret_fail=0
```

同一版固件、同样的上行，在 23:17 之后所有通话都变成 `call heard` 0、下行静音。这是三轮迭代要追查的起点。

## 三轮迭代的实测数据

| 指标 | iter7 | iter8 | iter9 | 健康值 |
| --- | --- | --- | --- | --- |
| `call uplink chunks`/秒 | 7–13 | 31–35 | **12–15** | ≈50 |
| `call pump append`/秒 | 2–6 | 16–17 | **6–8** | ≈25 |
| `send_ms`/秒 | — | 625–744 | **158–202** | 几十 ms |
| `send_max_ms` | — | 50–69 | **30–57** | 越小越好 |
| `mic_samp`/秒（Sonix 生产） | ≈16000 | ≈10500 | **14258–18114** | ≈16000 |
| `mic_ovf`（累计溢出） | 4943 | 11361 且增长 | **0** | 0 |
| `iters`/秒 | 无字段 | 无字段 | **12–15** | ≈50 |
| `mic_ms`/秒 | 无字段 | 无字段 | **474–956** | 应远小于 1000 |
| `work_ms`/秒 | 无字段 | 无字段 | **79–583** | 应远小于 1000 |
| `withheld` / `drop_chunks` / `trim` / `spk_drop` | — | 0/0/0/0 | **0/0/0/0** | 0 |
| `call heard` | 0 | 0 | **0** | 有 |

三轮修复的实际效果确认：

- **iter7** 新增 `call pump` 观测，暴露 iter5/6 的 M5 背压把采集钳制到 session 排空速率（`append=2~6`、`chunks=7~13`、频繁 `trimmed`、`mic_ovf=4943`）。
- **iter8** 采集解耦（永不等待 + 丢最旧保最新）→ `trim/drop=0`、`mic_ovf` 停止增长；但暴露 TLS 小包问题（`send_ms=625~744/秒`，每条 append 约 40ms）。
- **iter9** TCP_NODELAY + 整帧一次 TLS 写 → `send_ms` 降到 158–202（约 -70%）；mic READ 轮询 32→16ms → `mic_samp` 回到实时、`mic_ovf=0`。`batch_max=1~3`，批量路径工作正常。

## 当前瓶颈：采集循环 `iters` 只有 12–15

iter9 新增字段给出了直接证据（15:42 那通 13.7 秒的通话）：

```
15:42:51  iters=12  mic_ms=686  work_ms=423  chunks=12  append=6   withheld=0  drop=0
15:42:53  iters=15  mic_ms=538  work_ms=517  chunks=15  append=8   withheld=0  trim=0
15:42:54  iters=15  mic_ms=663  work_ms=405  chunks=15  append=6   withheld=0  spk_drop=0
```

- `mic_ms + work_ms ≈ 1000ms/秒`，说明采集循环的时间被这两块**完全占满**；
- 每圈平均耗时约 70–80ms（健康应 20ms），因此 `iters` 只有 12–15；
- `chunks=12~15` 对应 `append=6~8`（每行 40ms 音频），服务端每秒只收到 6–8 行；
- `withheld=0`、`backlog` 很小（0–3200B）、`drop=0`、`trim=0`：**排除回声门、背压、积压、发送阻塞**。

## 三处根因线索（按证据强度排序）

### 线索 1：`work_ms` 高来自下行静音保活帧的搬运（推断，证据较强）

窗口末尾另一次通话（15:44:22 起）刚好抓到 `live` 前后对比：

```
15:44:24（state=2，未 live）  iters=43  mic_ms=903  work_ms=3
15:44:25（live 后）           iters=28  mic_ms=823  work_ms=197
```

`work_ms` 从 **3ms 跳到 197ms**，恰在通话 `live`、服务端开始下发音频之后。同期 `spk pcm peak=0 ... sil_drop=16000`——服务端持续下发**静音保活帧**，而循环里 `for (i<10)` 每圈都在 `muse_voice_call_read()` + `voice_player_write_try()` 搬运它们，最后又被 `voice_board_speaker_write` 静音丢弃。

**建议验证**：在下行搬运前判断纯静音帧，是则直接丢弃不调用 `voice_player_write_try()`（`sil_drop` 的统计移到丢弃点）。若 `work_ms` 随之大幅下降，即证实此因。

### 线索 2：`mic_ms` 高但生产端已实时（矛盾，需查等待逻辑）

`mic_samp≈16000` 说明 Sonix 生产实时、`mic_ovf=0` 说明环没有溢出，即 ring 里理应随时有数据；但 `mic_ms` 仍占 474–956ms/秒，说明 `voice_board_mic_read()` 内的 `while (avail < frames && now < deadline) vTaskDelay(1)` 仍在频繁等满 75ms 窗口。

**建议验证**：在 `mic_read` 里加一行每秒统计「等待进入次数 / 平均等待时长 / 进入等待时的 `tom_spi_mic_available()`」。若 `avail` 进入等待时经常为 0 而 `mic_samp` 又是实时，则是生产与消费的节拍/缓冲交接问题，而非产量不足。

### 线索 3：voice task 可能被抢占（备选）

`mic_ms + work_ms` 接近 1000ms 但 `iters` 很低，也存在 wall-clock 时间在流逝、task 被高优先级（Wi‑Fi/TLS）任务抢占的可能。

**建议验证**：打印 voice task 的优先级/核绑定，以及每圈实际 wall-clock 与 CPU 时间差（若可得）。

## 需要 Muse 确认的判据

按 iter9 说明的判读表，本轮观测落在这一档：

- `withheld=0`、`mic_samp≈16000`、`iters 低`、`work_ms 高` → **采集循环其余工作或任务饿死**（不是回声门、不是生产端）。
- `append≈25, drained=0, trim=0` 才轮到判断服务端；目前 `append=6~8`，**还不能下“服务端不识别”的结论**，必须先把 `append` 提到 ≈25 再测 `call heard`。

## 附录：本轮日志样本

- `/tmp/muse_udp7.log`：iter7，15.5 秒通话，`append=2~6`、`mic_ovf=4943`
- `/tmp/muse_udp8.log`：iter8，`send_ms=625~744`、`append=16~17`
- `/tmp/muse_udp9.log`：iter9 首次，3.3 秒通话（被第二次按键挂断），`send_ms=174`、`mic_samp≈16000`
- `/tmp/muse_udp9b.log`：iter9 第二次，13.7 秒通话，完整 `iters/mic_ms/work_ms` 数据 + 15:44 `live` 前后 `work_ms` 跳变

## 红线

不要 `erase_flash`、不动 NVS、不恢复出厂、不重输配对；小智槽 `ota_0` 全程不动；OTA 只能在小智运行时做（写入 `ota_1`）。
