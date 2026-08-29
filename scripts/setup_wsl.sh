#!/usr/bin/env bash
# WSL2 端环境准备: 安装 adb，并连接到 Windows 上的安卓模拟器。
# 说明: 模拟器与 Appium Server 跑在 Windows; 本脚本让 WSL2 能用 adb 连到模拟器。
# 用法: bash scripts/setup_wsl.sh
set -e

echo "==== [1/3] 安装 adb (android-tools-adb) ===="
if ! command -v adb >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y android-tools-adb
else
  echo "adb 已安装: $(adb version | head -n1)"
fi

echo ""
echo "==== [2/3] 探测 Windows 主机 IP ===="
WIN_IP=$(ip route 2>/dev/null | awk '/^default/ {print $3; exit}')
[ -z "$WIN_IP" ] && WIN_IP=$(grep -m1 nameserver /etc/resolv.conf | awk '{print $2}')
echo "Windows 主机 IP(默认网关): $WIN_IP"
echo "(若用 WSL2 镜像网络模式 mirrored, 可直接用 127.0.0.1)"

echo ""
echo "==== [3/3] 尝试连接常见模拟器 adb 端口 ===="
# MuMu(新)16384/(旧)7555, 雷电5555/5554, 夜神62001, 逍遥21503, 蓝叠5555
PORTS=(16384 7555 5555 5554 62001 21503 62025)
for HOST in "127.0.0.1" "$WIN_IP"; do
  for P in "${PORTS[@]}"; do
    adb connect "$HOST:$P" 2>/dev/null | grep -i "connected" && echo "  -> 连接成功: $HOST:$P"
  done
done

echo ""
echo "当前已连接设备:"
adb devices -l

cat <<'EOF'

下一步:
  1) 确认上面的 adb devices 列出了你的模拟器(device 状态)。
     若没有, 多半是模拟器 adb 端口只绑定了 Windows 的 127.0.0.1。解决办法二选一:
       a) 用 WSL2 镜像网络: 在 Windows 的 %UserProfile%\.wslconfig 写:
            [wsl2]
            networkingMode=mirrored
          然后 `wsl --shutdown` 重启, 再用 127.0.0.1:端口 连接。
       b) 在 Windows 上做端口转发(管理员 PowerShell):
            netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=端口 connectaddress=127.0.0.1 connectport=端口
  2) 安装 Python 依赖:  pip install -r requirements.txt
  3) config.yaml 里 appium.server_url 改为 http://<Windows-IP>:4723
     (Windows 上启动 appium 时用 `appium --address 0.0.0.0` 以允许 WSL2 访问)
EOF
