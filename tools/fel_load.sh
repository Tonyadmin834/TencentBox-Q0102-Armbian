#!/usr/bin/env bash
# 用法：XFEL=/path/to/xfel bash fel_load.sh
# 在 files/fel/ 目录下执行；要求盒子已进入 FEL（xfel version 可见 AWUSBFEX ID=0x00182300）
set -e
cd "$(dirname "$0")/../files/fel"
X="${XFEL:-xfel}"

"$X" version
"$X" write 0x20000 part0.bin
"$X" write 0x52a00 part1.bin
"$X" write 0x22000 part2.bin
"$X" write 0x53a00 thunk.bin
"$X" exec 0x53a00
sleep 2
"$X" version

# 可选 DRAM 回环校验
"$X" write32 0x42000000 0x5a5a5a5a
"$X" read32 0x42000000

# DTB 地址 = 0x4a000000 + u-boot-nodtb.bin 字节数（本包 749336 = 0xB6F18）
"$X" write 0x40000000 bl31.bin
"$X" write 0x4a000000 u-boot-nodtb.bin
"$X" write 0x4a0b6f18 u-boot.dtb
"$X" write 0x21000 rmr_blob_v2.bin
"$X" exec 0x21000

echo "已跳转 U-Boot；3~5 秒后 Windows 应出现 Linux UMS disk 0（约 31.3GB）"
