# 腾讯极光盒子 6SE（Q0102 / cupid_p2）刷 Armbian 交付包

> 给接手的 AI：先读本文件，再按顺序执行。产物都在 `files/`，文中命令默认在盒子上以 root 执行（除非特别说明是 Windows PC）。

## 1. 结果与硬件

| 项目 | 值 |
|---|---|
| 设备 | 腾讯极光盒子 6SE，型号 Q0102 / 认证名 TencentBox Q601F，板号 Q0102_V1.1，代号 `cupid_p2` |
| SoC | Allwinner H618（sun50iw9p1 / H616 同族，CPUID 0x1823），4×Cortex-A53，最高 1416MHz |
| 内存 | 1GB DDR3（2×SK hynix，焊死不可换），DRAM 624MHz 时钟（约 1296MT/s） |
| 存储 | 32GB eMMC（BIWIN），无 TF 卡槽 |
| PMIC | AXP313A（DCDC3=1500mV 给 DRAM） |
| 网络 | 百兆网口（eth0，实测约 11.8MB/s）；WiFi SDIO `3030:3030`，SSV6006C / SV6256P（11n 1T1R，最高 150Mbps，支持 2.4G/5G） |
| USB | 单 USB OTG 口（MUSB），USB 2.0，OTG 口可作主机但要 PH8 打开 5V |
| 最终系统 | Armbian 27.02.0 bookworm，内核 `6.18.68-ophub`，BOARD=Vontar-H618，eMMC 原生启动 |

**使用镜像**：`Armbian_27.02.0_allwinner_vontar-h618_bookworm_6.18.68_server_2026.12.16.img`
来源 OPhub 社区构建（`ophub/amlogic-s9xxx-armbian` releases，同名文件）；`.gz` 压缩包 SHA256：
`094479b81223b9cc4dd588d726ee12431fd51db3b6af52916869447b228f59a1`
（`files/box/armbianEnv.txt` 和 `files/box/fstab` 里的 rootdev/UUID 是本次写盘生成的值，只作格式参考，**不要整文件覆盖**到其他机器/其他盘。）

**已知凭据（测试环境，接手后先改）**
- SSH：`root / 1234`（Armbian 默认，首次登录后立即改）
- 1Panel：`http://<盒子IP>:10086`，`<1Panel用户名> / <强密码>`
- WiFi：`<WiFi名>-5G / <WiFi密码>`（2.4G 同名 `<WiFi名>`，同密码）

## 2. 关键结论（先看）

1. 不要走 U 盘启动、不要走 OpenixSuit + 通用 BSP 固件：本机 DRAM 参数与通用包不符，会失败。
2. 唯一成功的刷机路径：`FEL → 载入定制 SPL 初始化 1GB DRAM → 载入 TF-A + U-Boot + RMR 跳板 → U-Boot 以 UMS 暴露 eMMC → PC 用 Rufus DD 写入 Armbian 镜像`。
3. 写完后，eMMC 里就是 Armbian 镜像自带的 SPL/U-Boot，开机直接启动；**定制 U-Boot 只是刷机工具，不需要每次进 FEL**。
4. 启动后必做两项修复：**USB 主机模式 + PH8 的 5V gpio-hog（设备树）**，以及 **WiFi 换 `ssv6x5x` 驱动**。其它（apt 源、zram、1Panel）按需。
5. 硬件上限：USB 2.0、百兆网口、WiFi 150Mbps、1GB 内存、无风扇（60℃ 开始降频）。

## 3. PC 侧刷机（Windows）

### 3.1 准备

- 硬件：USB-A 双公头线（接盒子 USB/OTG 口）、盒子 5V/2A 电源、网线、HDMI 线（可选，仅看启动画面）。
- 软件：`xfel` v1.4.0、`Zadig` 2.9、`Rufus` 4.16p（**右键以管理员运行**）。
- 驱动：盒子进 FEL 后设备管理器出现 `USB\VID_1F3A&PID_EFE8`（可能显示 unknown），用 Zadig 选择该设备、目标驱动选 **WinUSB** 安装。

### 3.2 进入 FEL

1. 拔掉盒子电源，等 10 秒。
2. **按住 AV 孔里的复位键**，同时用双公头 USB 线连接电脑和盒子，按住 3～5 秒后松开（电源适配器和线保持连接）。
3. 电脑上执行 `xfel version`，输出含 `AWUSBFEX ID=0x00182300` 即成功；否则断电重来。

### 3.3 加载定制 U-Boot（在 `files/fel/` 目录执行，xfel 路径自行替换）

```bash
X=xfel
$X write 0x20000 part0.bin
$X write 0x52a00 part1.bin
$X write 0x22000 part2.bin
$X write 0x53a00 thunk.bin
$X exec 0x53a00           # 运行 SPL 初始化 DRAM，完成后回到 FEL
sleep 2
$X write 0x40000000 bl31.bin
$X write 0x4a000000 u-boot-nodtb.bin
$X write 0x4a0b6f18 u-boot.dtb
$X write 0x21000 rmr_blob_v2.bin
$X exec 0x21000           # 跳入 BL31 → U-Boot
```

| 文件 | 加载地址 | 说明 |
|---|---|---|
| `part0.bin` / `part1.bin` / `part2.bin` | 0x20000 / 0x52a00 / 0x22000 | `sunxi-spl.bin` 的 0x0000–0x0fff / 0x1000–0x1fff / 0x2000–0x9fff 三段；thunk 负责搬运/交换 |
| `thunk.bin` | 0x53a00（exec 同址） | 来自 sunxi-tools `fel-to-spl-thunk`，参数：spl=0x20000，swap=(0x21000,0x52a00,0x1000) |
| `bl31.bin` | 0x40000000 | TF-A 2.14.0，PLAT=sun50i_h616 |
| `u-boot-nodtb.bin` | 0x4a000000 | 定制 U-Boot v2026.07，749336 字节 |
| `u-boot.dtb` | **0x4a0b6f18** | `0x4a000000 + 0xB6F18`（= u-boot-nodtb.bin 大小）。**换 U-Boot 后要重算** |
| `rmr_blob_v2.bin` | 0x21000（exec 同址） | 80 字节 AArch32 跳板：读 VER_REG(0x03000024) 选 RVBAR(0x08100040/0x09010040)，写入口 0x40000000，RMR|=3，isb/wfi，切 AArch64 |

**成功标志**：
- `exec 0x53a00` 后 `xfel version` 仍在（FEL 未消失）；可 `xfel write32 0x42000000 0x5a5a5a5a && xfel read32 0x42000000` 验证 DRAM。
- `exec 0x21000` 后 3～5 秒 `xfel version` 报 `No FEL device found!`，同时 Windows 出现新磁盘 **`Linux UMS disk 0`（约 31.3GB）**。

U-Boot 内置启动命令：`for i in 2 0 1; do ums 0 mmc ${i}; sleep 1; done; reset`（会依次尝试把 eMMC 当 UMS 盘暴露）。

### 3.4 把 Armbian 写入 eMMC

1. 打开 Rufus（管理员），"设备"选刚出现的 31.3GB 盘（**别选错成电脑硬盘**）。
2. "引导类型选择"选解压后的 Armbian `.img`；分区类型/目标系统保持默认，弹出提示选 **以 DD 镜像模式写入**。
3. 开始，等待完成；完成后盒子断电再上电。
4. 盒子从 eMMC 启动 Armbian（HDMI 显示 `armbian login:`）；SSH：`root@<eth0 DHCP IP>`（本环境为 `<盒子IP>`），密码 `1234`。

## 4. 盒子端配置（按顺序）

### 4.1 换国内 apt 源并更新

```bash
cp /etc/apt/sources.list.d/debian.sources /root/debian.sources.bak.orig
cp files/box/debian.sources /etc/apt/sources.list.d/debian.sources
apt update && apt -y full-upgrade && reboot
```

`debian.sources` 内容见 `files/box/debian.sources`（阿里云 bookworm / updates / backports / security）。

### 4.2 纯服务器：去掉首次登录向导和 tty 自动登录

```bash
rm -f /root/.not_logged_in_yet
rm -f /etc/systemd/system/getty@.service.d/override.conf \
      /etc/systemd/system/serial-getty@.service.d/override.conf
systemctl daemon-reload
```

tty1 恢复普通 agetty，显示 `armbian login:`；开机不再进首次配置向导。

### 4.3 WiFi（ssv6x5x 驱动）

**症状**：内核自带 `ssv6051` 驱动误认 SSV6006C，`dmesg` 报 `Failed to initialize mac`，wlan0 不可用。
**方案**：`cdhigh/armbian_sv6256p` 移植的 `ssv6x5x`（v6.0.0）+ 屏蔽 ssv6051。

**方式 A：同镜像快速安装（内核必须为 6.18.68-ophub / aarch64）**

```bash
cp files/wifi/ssv6x5x.ko /lib/modules/6.18.68-ophub/updates/dkms/ssv6x5x.ko
cp files/wifi/ssv6x5x-sw.bin files/wifi/ssv6x5x-wifi.cfg /lib/firmware/
cp files/box/blacklist-ssv6051.conf /etc/modprobe.d/blacklist-ssv6051.conf
depmod -a
modprobe -r ssv6051 2>/dev/null; modprobe ssv6x5x
nmcli dev status
```

**方式 B：DKMS 从源码编译（内核版本不同或要重编时）**

源码包：`files/wifi/ssv6x5x-6.0.0.tar.gz`（已含 `dkms.conf`、`install-dkms.sh`、固件）。
解压到 `/root/armbian_sv6256p`（或直接放到 `/usr/src/ssv6x5x-6.0.0`），编译前必须先在 `/usr/src/linux-headers-<ver>` 做 3 处修复：

```bash
# 1) 头文件 Makefile：gcc 15 参数兼容
M=/usr/src/linux-headers-6.18.68-ophub/Makefile
cp -n $M $M.orig.bak
sed -i 's/-fmin-function-alignment=$(CONFIG_FUNCTION_ALIGNMENT)/-falign-functions=$(CONFIG_FUNCTION_ALIGNMENT)/' $M

# 2) 重新生成 autoconf.h（头文件包缺该文件），并补 rustc_cfg
cd /usr/src/linux-headers-6.18.68-ophub
awk -F= '/^CONFIG_[A-Za-z0-9_]+=/{k=$1; v=substr($0, index($0,"=")+1);
  if(v=="y") printf "#define %s 1\n", k;
  else if(v=="m") printf "#define %s_MODULE 1\n", k;
  else printf "#define %s %s\n", k, v}' .config > include/generated/autoconf.h
: > include/generated/rustc_cfg

# 3) 预编译 modpost 依赖 glibc 2.38 的 __isoc23_*（bookworm 是 2.36），加 shim 重链接
cat > /tmp/glibc_compat.c <<'EOF'
#include <stdlib.h>
#include <stdio.h>
unsigned long __isoc23_strtoul(const char *n, char **e, int b){ return strtoul(n,e,b); }
long __isoc23_strtol(const char *n, char **e, int b){ return strtol(n,e,b); }
unsigned long long __isoc23_strtoull(const char *n, char **e, int b){ return strtoull(n,e,b); }
long long __isoc23_strtoll(const char *n, char **e, int b){ return strtoll(n,e,b); }
int __isoc23_sscanf(const char *s, const char *f, ...){ return sscanf(s,f); }
EOF
gcc -O2 -c /tmp/glibc_compat.c -o /tmp/glibc_compat.o
cd /usr/src/linux-headers-6.18.68-ophub
cp -n scripts/mod/modpost scripts/mod/modpost.orig
gcc -o /tmp/modpost.new scripts/mod/modpost.o scripts/mod/file2alias.o \
    scripts/mod/sumversion.o scripts/mod/symsearch.o /tmp/glibc_compat.o
cp /tmp/modpost.new scripts/mod/modpost && chmod +x scripts/mod/modpost
```

然后安装 DKMS 与固件：

```bash
cd /root/armbian_sv6256p && bash ./install-dkms.sh    # 或放到 /usr/src/ssv6x5x-6.0.0 后 dkms add/build/install -m ssv6x5x -v 6.0.0
cp /root/armbian_sv6256p/ssv6x5x-sw.bin /root/armbian_sv6256p/ssv6x5x-wifi.cfg /lib/firmware/
printf 'blacklist ssv6051\ninstall ssv6051 /bin/false\n' > /etc/modprobe.d/blacklist-ssv6051.conf
depmod -a && modprobe ssv6x5x
```

（`install-dkms.sh` 已自带固件拷贝与 dkms 注册；若用的是本包 `/usr/src/ssv6x5x-6.0.0`，直接 `dkms add/build/install -m ssv6x5x -v 6.0.0`。）

**连接 WiFi（NetworkManager）**

```bash
nmcli dev wifi rescan; nmcli dev wifi list
nmcli dev wifi connect "<WiFi名>-5G" password "<WiFi密码>" ifname wlan0
nmcli connection modify "<WiFi名>-5G" connection.autoconnect yes
```

- 2.4G SSID `<WiFi名>` 同密码，可作备用（建议 `autoconnect no` 防止覆盖 5G）。
- 模块参数 `ssv6xxx_sdio_slow_clock=0`（默认即 50MHz 高速 SDIO）。

### 4.4 USB 主机模式 + 5V 供电（关键设备树）

**症状**：`lsusb` 只有 root hub，`/dev/sdX` 不存在；USB 口插 U 盘/手机无反应，主机控制器端口 `CCS=0`。
**原因**：通用 `vontar-h618` DTB 把 `usb@5100000` 配成 `dr_mode="peripheral"`，且未描述 USB0 VBUS 供电；主板由 **PH8（gpiochip1 line 232，bank7 pin8）** 控制 USB0 的 5V 负载开关，默认关闭。

**做法（直接替换现成 DTB）**

```bash
cp files/dtb/sun50i-h618-vontar-h618-host.dtb /boot/dtb/allwinner/
sed -i 's#^fdtfile=.*#fdtfile=allwinner/sun50i-h618-vontar-h618-host.dtb#' /boot/armbianEnv.txt
reboot
```

**验证**：

```bash
grep usb0-vbus /sys/kernel/debug/gpio     # 期望：gpio-232 (...) out hi
lsblk                                      # 期望出现 sda / sda1
dmesg | grep -E "usb 1-1|ehci-platform"    # new high-speed USB device
```

**DTB 相对原 `sun50i-h618-vontar-h618.dtb` 的改动**（`files/dtb/` 有 `-host.dts` 和 `.orig` 可 diff）：

- `/soc/usb@5100000`：`dr_mode = "host"`（原 `peripheral`，`extcon` 属性保留）。
- `/soc/pinctrl@300b000` 下新增：

```dts
usb0-vbus-hog {
    gpio-hog;
    gpios = <0x07 0x08 0x00>;   // gpiochip 7(bank7) 第8脚 = PH8
    output-high;
    line-name = "usb0-vbus";
};
```

**挂载 U 盘（示例，UUID 用 `blkid` 换成自己的）**

```bash
mkdir -p /mnt/usb
grep -q /mnt/usb /etc/fstab || echo 'UUID=CEB0-32B8 /mnt/usb vfat defaults,nofail,noatime,uid=0,gid=0,umask=022,iocharset=utf8,shortname=mixed 0 0' >> /etc/fstab
mount -a && findmnt /mnt/usb
```

> 后续换移动固态时：格 **ext4**（Docker 数据不能用 FAT32），换 fstab 的 UUID；USB 2.0 实测上限约 30～40MB/s，足够跑满百兆网口。注意 5V 负载开关供电能力，NVMe 盒若掉盘需用带供电 HUB。

### 4.5 zram

```bash
cp /etc/default/armbian-zram-config /root/armbian-zram-config.orig
cp /etc/default/armbian-ramlog /root/armbian-ramlog.orig
sed -i 's/^ENABLED=true/ENABLED=false/' /etc/default/armbian-ramlog
systemctl enable --now armbian-zram-config.service
zramctl; swapon --show    # zram0: zstd, 1.9GB, prio 5；mem_limit≈645MB
```

### 4.6 1Panel + Docker

```bash
apt -y install docker.io expect
systemctl enable --now docker
mkdir -p /etc/docker
cat > /etc/docker/daemon.json <<'EOF'
{"registry-mirrors": ["https://docker.1panel.live"]}
EOF
systemctl restart docker

curl -sL -o /usr/local/bin/docker-compose \
  https://resource.fit2cloud.com/docker/compose/releases/download/v2.26.1/docker-compose-linux-aarch64
chmod +x /usr/local/bin/docker-compose

V=$(curl -s https://resource.fit2cloud.com/1panel/package/stable/latest)   # 本次为 v1.10.35-lts
mkdir -p /root/1panel_pkg
curl -sL -o /root/1panel.tar.gz \
  "https://resource.fit2cloud.com/1panel/package/stable/$V/release/1panel-$V-linux-arm64.tar.gz"
tar zxf /root/1panel.tar.gz -C /root/1panel_pkg
cd /root/1panel_pkg/1panel-$V-linux-arm64 && echo en > .selected_language
# 上传 files/scripts/install_1panel.exp 到 /tmp/install_1panel.exp 后：
expect /tmp/install_1panel.exp
```

`install_1panel.exp` 自动应答：安装目录默认、开启镜像加速、端口 `10086`、安全入口 `armbian`、用户 `admin`、密码 `ChangeMe_StrongPass`（**使用前先改成自己的强密码**）。

改账号、去掉安全入口（让根地址直接进面板）：

```bash
printf '<1Panel用户名>\n' | 1panel update username
# 密码需 TTY 交互，执行后按提示输入三次新密码：
ssh -tt root@<盒子IP> '1panel update password'

1pctl stop
cp -a /opt/1panel/db/1Panel.db /root/1Panel.db.bak.$(date +%H%M%S)
python3 - <<'EOF'
import sqlite3
c=sqlite3.connect("/opt/1panel/db/1Panel.db")
c.execute("update settings set value=? where key=?",("","SecurityEntrance"))
c.commit()
EOF
1pctl start
```

访问 `http://<盒子IP>:10086`，`<1Panel用户名> / <强密码>`。

### 4.7 Cockpit（可选，不推荐）

`apt -y install cockpit cockpit-storaged cockpit-networkmanager cockpit-packagekit`，放行 root 写 `/etc/cockpit/disallowed-users`，监听 `:9090`（HTTPS）。坑：自签证书 SAN 只有 localhost，必须重签 `/etc/cockpit/ws-certs.d/0-self-signed.cert`（395 天、CA:TRUE、SAN 加盒子 IP）才能被现代浏览器接受。已有 1Panel 时不必装。

## 5. 文件清单

| 路径 | 内容 |
|---|---|
| `files/fel/` | FEL 阶段全部二进制：`part0-2.bin`、`thunk.bin`（+`thunk.h`）、`bl31.bin`、`u-boot-nodtb.bin`、`u-boot.dtb`、`rmr_blob_v2.bin` |
| `files/u-boot/cupid_p2_defconfig` | 定制 U-Boot 配置（DRAM 参数、AXP313、MUSB gadget/UMS、UMS 启动命令） |
| `files/u-boot/u-boot.its` | 手工 mkimage 打 FIT 用的 its |
| `files/dtb/sun50i-h618-vontar-h618-host.dtb` | **已修好 USB 主机 + PH8 5V 的设备树（直接可用）** |
| `files/dtb/sun50i-h618-vontar-h618-host.dts` | 上面的反编译文本（可核对/重建） |
| `files/dtb/sun50i-h618-vontar-h618.dtb.orig` | 原始未改设备树（从 Armbian 取出） |
| `files/box/armbianEnv.txt` | 改好的启动环境（`fdtfile=...-host.dtb`） |
| `files/box/fstab` | 含 `/mnt/usb` 的挂载示例 |
| `files/box/debian.sources` | 阿里云 bookworm 源 |
| `files/box/blacklist-ssv6051.conf` | 屏蔽错误 ssv6051 驱动 |
| `files/box/armbian-ramlog` / `armbian-zram-config` | zram 相关配置（ramlog 关闭，zram 开启） |
| `files/box/docker-daemon.json` | Docker 镜像加速 |
| `files/wifi/ssv6x5x.ko` | 编译好的 ssv6x5x 驱动（6.18.68-ophub aarch64） |
| `files/wifi/ssv6x5x-6.0.0.tar.gz` | DKMS 源码树（含 dkms.conf / install-dkms.sh） |
| `files/wifi/ssv6x5x-sw.bin` / `-wifi.cfg` | WiFi 固件与配置 |
| `files/scripts/install_1panel.exp` | 1Panel 安装自动应答脚本 |
| `tools/gen_rmr_v2.py` | 生成 `rmr_blob_v2.bin` 的脚本 |
| `tools/fel_load.sh` | 按顺序调用 xfel 的模板脚本（改 xfel 路径即可用） |

## 6. 失败/弃用路径（各一句）

- `adb root` / 改 `service.adb.root` / Magisk 纯软件 root：adbd 被限制，无法提权；本机无 fastboot。
- OpenixSuit + BSP 引导固件：`Timeout(-110) DRAM initialization`，通用固件 DRAM 参数与板子不符。
- xfel v1.4 直接 `write/exec` 启动：H618 不在其 DDR 初始化支持内。
- U 盘启动 Armbian：未成功（原厂引导与通用镜像 DRAM/引导不匹配），放弃，改走 UMS 写 eMMC。
- 定制 U-Boot 开 MUSB **host** 枚举 U 盘：无 VBUS 5V，控制器 CCS 恒为 0；改为 gadget + UMS 成功。
- `vontar-h618` 默认 DTB：USB0 是 peripheral、无 VBUS，U 盘/手机无反应；已用 host DTB 修复。
- Cockpit 自签证书 SAN 不含局域网 IP：浏览器拒绝，后重签证书才可用（现以 1Panel 为主）。
- 超频 CPU/内存：未实施；CPU 最高 1416MHz、温控 60℃ 降频，DRAM 1296MT/s，风险高收益低。

## 7. 已知限制

- 存储：eMMC 读约 116MB/s、写约 92MB/s；测试 U 盘（FAT32）写 2.1MB/s、读 18MB/s；移动固态走 USB2.0 约 30～40MB/s。
- 网络：有线百兆实测约 11.8MB/s；无线 1T1R 11n 上限 150Mbps，实测 box→PC 11.6MB/s，AP→box 受 mesh/同频信道影响只有 2.7～11.6MB/s。单连接无法聚合双网卡；多连接可用 ECMP（未配置）。
- 1Panel 首次打开慢主要是 CPU 现场 gzip 3.3MB JS（约 1.1s），非网络；浏览器缓存后正常。
- 系统无风扇，待机约 50℃，`cpu-thermal` 60℃ 起降频；加 5V 小风扇建议接主板 5V 输入（电源口正极/大电容正极 + GND），不要从 AXP 细脚或 3.3V 取电。
- 文中密码均为默认值或占位符；部署时请改成自己的强密码。
- 盒子的启动文件备份在 `/root/`：`sun50i-h618-vontar-h618.dtb.orig`、`host-dtb.before-hog.bak`、`armbianEnv.txt.orig`、`debian.sources.bak.orig` 等（本包未含这些 box 内备份）。

## 8. 重新编译 U-Boot（仅在需要改 U-Boot 时看）

- 工具链：`arm-gnu-toolchain-13.2.Rel1-mingw-w64-i686-aarch64-none-elf`（aarch64-none-elf-gcc 13.2.1），MSYS2（make/bison/flex/swig/dtc/bc/perl/openssl-devel/libgnutls-devel/gcc）。
- 源码：U-Boot **v2026.07**（`make cupid_p2_defconfig`，配置见 `files/u-boot/cupid_p2_defconfig`）；TF-A **v2.14.0**（`make PLAT=sun50i_h616 CROSS_COMPILE=aarch64-none-elf- bl31`）。
- 关键配置：基于 `transpeed-8k618-t`；`DRAM_CLK=624`、`DX_ODT=0x03030303`、`DX_DRI=0x0e0e0e0e`、`CA_DRI=0x1f12`、`TPR0=0xc0001002`、`TPR6=0x33808080`、`TPR10=0x2f1107`、`TPR11=0xddddcccc`、`TPR12=0xeddc7665`、`SUNXI_DRAM_H616_DDR3_1333=y`、`AXP313_POWER=y`、`AXP_DCDC2_VOLT=1100`、`AXP_DCDC3_VOLT=1500`；`USB_MUSB_GADGET=y`、`USB_GADGET_DOWNLOAD=y`、`CMD_USB_MASS_STORAGE=y`、`USB_MUSB_SUNXI=y`；`BOOTCOMMAND="for i in 2 0 1; do ums 0 mmc ${i}; sleep 1; done; reset"`。
- DRAM 参数来自原安卓 `/proc/device-tree/dram/`（无需 root）：`dram_type=3`、`dram_clk=0x270(624)`、`dx_odt=0x03030303`、`dx_dri=0x0e0e0e0e`、`ca_dri=0x1f12`、`odt_en=0x0e0e0e0e`、`zq=0x03030303`、`mr0=0x30fa`、`mr1=0x04000000`、`mr2=0x1f14`、`para1=0x1f12`、`para2=1`、`tpr0=0x20`、`tpr13=0x80000000`。
- Windows 编译修补（均已在上面的构建中生效）：
  1. 源码放纯英文路径（如 `C:\Temp\ub`），中文路径会让工具链报错；tar 里的 symlink 用 Python 解压后复制成实体文件。
  2. `NO_PYTHON=1` 跳过 pylibfdt；脚本 `scripts/dtc/dtc` 复制一份无 `.exe` 后缀的副本。
  3. `scripts/basic/fixdep.c` 把 `\r` 当空白（CRLF）。
  4. OpenSSL 3.6 去掉 ENGINE API：`lib/rsa/rsa-sign.c` 把 `ENGINE_*` 打成桩宏。
  5. `lib/bch.c` 的 `static fls` 在 Cygwin 冲突：加 `!defined(__CYGWIN__)` 保护。
  6. 缺 `binman` 的 termios：不打完整镜像，手工 `mkimage -f files/u-boot/u-boot.its u-boot.itb`，然后按 eGON 布局拼接：SPL（40960B，`eGON.BT0`，len=0xa000）@0x0 + FIT @0xa000。
- 如果替换了 `u-boot-nodtb.bin`：FEL 中 dtb 加载地址改为 `0x4a000000 + len(u-boot-nodtb.bin)`，并把 `u-boot-nodtb.bin`、`u-boot.dtb`、`bl31.bin` 一起换成新产物。
