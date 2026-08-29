# 安卓模拟器连接指南（MuMu / 雷电 / 夜神）

> 目标：让 adb 连上模拟器 → Appium 能操作淘票票。连上后把 `adb devices` 里的设备名填进 `config.yaml` 的 `appium.udid`。

## 一、先选运行架构
- **方案 A（强烈推荐，最省事）**：脚本、adb、Appium 全在 **Windows** 跑，模拟器也在 Windows，本地 `127.0.0.1` 直连，零网络折腾。
- **方案 B**：脚本在 WSL2，Appium+模拟器在 Windows（需让 WSL2 能 adb 连到 Windows，见第六节）。

> 下面除特别说明，命令都在 **Windows PowerShell / CMD** 执行。

## 二、通用前置
1. 装 platform-tools（`scripts\setup_windows.ps1` 已含），确保 `adb version` 可用。
2. **统一 adb 版本（高频坑！）**：模拟器自带 adb 与 platform-tools 的 adb 版本不同，会导致设备 `offline` 或反复断连。
   - 现象：`adb devices` 显示 `offline`，或设备频繁掉线、Appium 连不上。
   - 解决：只用一个 adb。把 platform-tools 的 `adb.exe` 复制覆盖模拟器目录里的 adb；先 `adb kill-server` 再重连。

## 三、按模拟器对号入座

### ▶ MuMu 模拟器
- **MuMu Player 12**（安卓12，推荐）：adb 端口默认 **16384**（多开依次 16416、16448…）。
  - 查端口：MuMu「设置中心 → 关于 / 问题诊断」可看 ADB 端口。
  - 连接：`adb connect 127.0.0.1:16384`
  - 自带 adb：`...\MuMuPlayer-12.0\shell\adb.exe`
- **MuMu Player 6/X**（旧版）：端口 **7555** → `adb connect 127.0.0.1:7555`

### ▶ 雷电模拟器 LDPlayer
- 先在 雷电「设置 → 其他设置 → 开启『ADB调试』=『开启本地连接』」，**重启模拟器**。
- 端口 **5555**（多开依次 5557、5559…；旧版 5554）。
  - 连接：`adb connect 127.0.0.1:5555`（或 `adb devices` 直接看到 `emulator-5554`）
  - 自带 adb：`...\LDPlayer9\adb.exe`

### ▶ 夜神模拟器 NoxPlayer
- 端口 **62001**（多开依次 62025、62026…）。
  - 连接：`adb connect 127.0.0.1:62001`
  - 自带 adb：`...\Nox\bin\adb.exe`（或 `nox_adb.exe`）

> 懒人法：直接跑 `powershell -File scripts\connect_emulator.ps1`，会自动尝试以上所有常见端口。

## 四、验证连接 + 填 udid
```
adb devices -l
```
应看到类似 `127.0.0.1:16384   device` 或 `emulator-5554   device`（必须是 **device**，不是 offline）。把这个名字填进 `config.yaml`：
```yaml
appium:
  server_url: "http://127.0.0.1:4723"
  udid: "127.0.0.1:16384"   # 换成你实际看到的
```

## 五、启动 Appium 并测试链路
```
appium                       # 方案A
# 方案B(WSL2跑脚本)用:  appium --address 0.0.0.0
```
另开窗口，把淘票票停在「我的日程」页，跑：
```
python src\inspect_ui.py --config config.yaml
```
能打印控件树 + 生成截图 = 链路打通。

## 六、WSL2 连接 Windows 模拟器（仅方案 B）
模拟器 adb 端口只绑定 Windows 的 `127.0.0.1`，WSL2 默认访问不到。二选一：
1. **WSL2 镜像网络**：在 `%UserProfile%\.wslconfig` 写入：
   ```
   [wsl2]
   networkingMode=mirrored
   ```
   然后 `wsl --shutdown` 重启，WSL2 里即可 `adb connect 127.0.0.1:端口`。
2. **Windows 端口转发**（管理员）：
   ```
   netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=端口 connectaddress=127.0.0.1 connectport=端口
   ```

## 七、常见问题
- **offline / 频繁掉线**：adb 版本冲突，见第二节。`adb kill-server && adb connect ...` 重来。
- **connect 成功但 Appium 报 device not found**：udid 填错，以 `adb devices` 实际显示为准。
- **一直弹滑块验证码**：模拟器被风控识别。缓解：模拟器里分辨率设成手机档（如 1080×1920 / 420dpi）、机型选常见手机、开启 GPS、用常用账号；仍频繁则建议换 **真机**。

## 八、降低模拟器风控
- 分辨率/机型仿真常见手机；用有历史记录的常用淘票票账号（比新号"干净"）。
- 网络别套奇怪代理。
- 还是那句：**有真机就用真机**，模拟器风控天然更高，脚本无需改动即可切换。
