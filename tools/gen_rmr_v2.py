#!/usr/bin/env python3
"""生成 rmr_blob_v2.bin（80 字节）。

AArch32 跳板逻辑（等价 sunxi-tools aw_rmr_request + die 变体判断）：
  读 VER_REG(0x03000024)，低 8 位非 0 -> RVBAR=0x08100040，否则 0x09010040
  把入口 0x40000000 写入 RVBAR，RMR |= 3，isb，wfi 循环
用法：python3 gen_rmr_v2.py [输出路径，默认 rmr_blob_v2.bin]
"""
import struct
import sys

code = [
    0xE59F2038,  # ldr r2, [pc, #0x38]   -> 0x03000024
    0xE5922000,  # ldr r2, [r2]
    0xE21220FF,  # ands r2, r2, #0xff
    0x159F0030,  # ldrne r0, [pc, #0x30] -> 0x08100040
    0x059F0030,  # ldreq r0, [pc, #0x30] -> 0x09010040
    0xE59F1030,  # ldr r1, [pc, #0x30]   -> 0x40000000
    0xE5801000,  # str r1, [r0]
    0xF57FF04F,  # dsb sy
    0xF57FF06F,  # isb sy
    0xE3A01003,  # mov r1, #3
    0xEE1C0F50,  # mrc p15, 0, r0, c1, c0, 5 (RMR)
    0xE1800001,  # orr r0, r0, r1
    0xEE0C0F50,  # mcr p15, 0, r0, c1, c0, 5
    0xF57FF06F,  # isb sy
    0xE320F003,  # wfi
    0xEAFFFFFD,  # b .-4
    0x03000024,  # VER_REG
    0x08100040,  # RVBAR variant A
    0x09010040,  # RVBAR variant B
    0x40000000,  # BL31 entry
]
blob = b"".join(struct.pack("<I", w) for w in code)
assert len(blob) == 80
out = sys.argv[1] if len(sys.argv) > 1 else "rmr_blob_v2.bin"
with open(out, "wb") as f:
    f.write(blob)
print(out, len(blob), blob.hex())
