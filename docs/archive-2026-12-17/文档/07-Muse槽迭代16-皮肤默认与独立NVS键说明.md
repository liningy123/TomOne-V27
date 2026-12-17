# Muse 槽迭代 16：皮肤默认与独立 NVS 键（1.0.24）（2026-12-16）

镜像：`muse-gadget-tom-dual-slot-20261216-iter16.bin`
- 大小 2,126,000 B（0x2070B0），Muse 槽剩余 954,192 B（31%）
- SHA256 `a39a9bb2ffaa975dca52ca6013487dc7a8f2571294d408242bf174b9f71605a2`
- 版本 `1.0.24+nogit`，构建 Dec 16 2026 15:40:32，基于 iter15（1.0.23），仅改 `main/tom_display.c` 与 `version.txt`
- 源码包 `muse-tom-iter16-source.zip`，补丁 `iter16-vs-iter15.patch`
- 已 OTA 到小智槽在线设备（192.168.31.27 /do_update 返回 OK，38.1 s），15:42 重启进入 Muse 验证：`display armed (... default=emerald)`、`enter standby (style=emerald)`、`animate(REAL_CAT_GREEN,20,0.0)`，无 `restored saved eye skin`

## 改动

- `tom_display.c`：Muse 皮肤持久化从共享 NVS 键 `tom_cfg/skin` 改为独立键 `tom_cfg/muse_skin`（读取与写入共 2 处）。
  - 原因：小智与 Muse 同用 `tom_cfg/skin`，在任一系统「换眼睛」都会写入该键，导致另一系统启动时恢复成上次在对方系统选的眼睛（小智默认被 Muse 上次换的眼顶掉）。
  - 现在 Muse 启动只读 `muse_skin`，缺省为风格 0 = emerald（`REAL_CAT_GREEN` 翡翠绿猫眼）；Muse 内「换眼镜」只写 `muse_skin`，不再碰小智的 `tom_cfg/skin`。
- 版本号 1.0.23 → 1.0.24，与 1.0.21（两份不同 iter13）、1.0.22 区分。

## 待完成：小智侧默认设为 PIXAR_CAT

小智固件 1.8.13.42 启动读取 `tom_cfg/skin` 并在 15 s 后恢复；无该键时默认是出厂自然眼（非 PIXAR_CAT）。当前该键残留的是上次 Muse 写入的值（约 12:19 的 `REAL_CAT_AMBER`）。两种做法：

1. **小智在线时设置（无需重刷小智）**：对猫说「显示配对码」取得 token，调用
   `GET http://192.168.31.27:8080/api/cmd?k=<token>&c=SKIN%3APIXAR_CAT`
   → `StartSkinLoop("PIXAR_CAT")` 会写 `tom_cfg/skin=PIXAR_CAT`；之后 Muse 用独立键不再覆盖，小智每次启动恢复 PIXAR_CAT。
2. **重编小智固件**：默认皮肤改为 PIXAR_CAT、NVS 键改为独立 `xz_skin`，串口 `write-flash 0x20000` 刷 ota_0（需下载模式）。
