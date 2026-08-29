# 上影节抢票脚本（淘票票 / Appium）

第 28 届上海国际电影节展映票自动化抢票工具。基于 **Appium + UiAutomator2** 驱动安卓端淘票票 App，开票瞬间从「我的日程」一键冲进、自动选座，停在支付页由你手动付款。

> ⚠️ **免责声明**：本工具仅供个人为自己购票、学习自动化技术使用。请遵守平台规则、抵制黄牛囤票。自动化操作存在账号风控风险，使用后果自负。

---

## 关键事实（第28届上影节）

| 项目 | 内容 |
| --- | --- |
| 上海场开票 | **2026-06-05（周五）12:00** 线上 |
| 长三角开票 | 2026-06-06 12:00（南京/苏州/杭州/宁波/合肥）|
| 展映期 | 2026-06-12 ~ 06-28 |
| 渠道 | 大麦 App（官方指定）、**淘票票 App**（本项目主攻）|
| 核心套路 | 开票前把影片点「+」加入**我的日程** → 开票后从日程一键购买 |
| 注意 | 大麦/淘票票日程**不互通**；账户同时只能留 1 笔未付款订单（新单清空旧单）|

---

## 架构与流程

```
开票前预热           开票瞬间(卡点)                选座               下单
 ┌─────────┐  对齐阿里服务器时间   ┌──────────┐  自动挑连座  ┌──────────┐  停在支付页
 │守在"我的 │ ───────────────────▶│点击"购买" │ ─────────▶ │确认/提交  │ ─────────▶ 人工付款
 │ 日程"页 │   毫秒级触发         │进入选座页 │            │订单       │            (更安全)
 └─────────┘                     └──────────┘            └──────────┘
        ▲                                                                  
        └──────────── 全程检测滑块验证码: 命中则响铃提醒 + 暂停等你手动过 ───────────┘
```

## 目录结构

```
Siff/
├── README.md                 本文件
├── requirements.txt          Python 依赖
├── config.example.yaml       配置模板(复制为 config.yaml 使用)
├── src/
│   ├── grab.py               主抢票脚本
│   ├── time_sync.py          服务器时间对齐(阿里 mtop 时间戳)
│   ├── selectors.py          淘票票控件定位策略(集中管理, 改版只动这里)
│   ├── seat.py               选座逻辑
│   ├── captcha.py            验证码检测 + 响铃 + 暂停
│   └── inspect_ui.py         抓取当前页面控件树(用于适配 selector)
├── scripts/
│   ├── setup_windows.ps1     Windows 一键装 platform-tools/node/appium/driver
│   ├── connect_emulator.ps1  Windows 探测并连接模拟器 adb 端口
│   └── setup_wsl.sh          WSL2 装 adb + 连接 Windows 模拟器
└── docs/
    ├── PLAYBOOK.md           开票当天操作手册(务必提前演练!)
    └── EMULATOR.md           模拟器连接指南(MuMu/雷电/夜神)
```

---

## 快速开始

> 推荐 **方案 A：全部在 Windows 上跑**（模拟器在 Windows，本地直连，最省事）。
> 方案 B：脚本在 WSL2、Appium+模拟器在 Windows（需配网络 adb，见 `scripts/setup_wsl.sh`）。

### 方案 A（Windows，推荐）

1. 安装安卓模拟器（MuMu / 雷电 / 夜神任一），登录淘票票 App。
2. 用管理员 PowerShell 跑 `scripts/setup_windows.ps1`（装 adb、Node、Appium、uiautomator2 驱动）。
3. 跑 `scripts/connect_emulator.ps1` 自动探测并 `adb connect` 模拟器。
4. `pip install -r requirements.txt`
5. `cp config.example.yaml config.yaml`，填影片/影院/场次/座位/开抢时间。
6. 开一个窗口跑 `appium`（启动 Server）。
7. **开票前演练**：见 `docs/PLAYBOOK.md`，用 `python src/inspect_ui.py` 抓页面控件校准 selector。
8. 开票前 2 分钟运行 `python src/grab.py`，脚本会自动预热并卡点。

### 方案 B（WSL2 跑脚本）

1. Windows 端同方案 A 第 1~3、6 步（模拟器 + Appium Server 在 Windows）。
2. WSL2: `bash scripts/setup_wsl.sh`，再 `pip install -r requirements.txt`。
3. config.yaml 里 `appium.server_url` 改成 `http://<Windows局域网IP>:4723`。
4. 同方案 A 第 7~8 步。

---

## 重要建议

- **真机 > 模拟器**：淘票票对模拟器的滑块验证码风控很严，真机成功率高一个数量级。脚本对两者都兼容，有真机请优先。
- **务必提前演练**：开票前用任意可购票的普通场次走一遍完整链路，校准选座/下单按钮的 selector。
- **`auto_pay: false`**：默认停在支付页人工付款，既安全又减少风控特征。
- **账号准备**：提前在淘票票登录、绑定支付方式、把目标影片加入「我的日程」。
