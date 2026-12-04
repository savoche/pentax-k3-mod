"""Emulator test for k3mod/peakblink.py (needs K3_FW): the hooked getter on the real image, tk_get_otm stubbed."""
import struct, random, _fw
from k3mod import peakblink as P
from unicorn import *
from unicorn.arm_const import *
IMG = _fw.image()
b = P.build()
uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
uc.mem_map(0x02000000, 0x01100000); uc.mem_write(0x02000000, IMG)
uc.mem_write(P.CAVE, b['code'])
for a, o, n in b['hooks']:
    assert bytes(uc.mem_read(a, 4)) == o
    uc.mem_write(a, n)
uc.mem_map(0x40000000, 0x100000); uc.mem_map(0x40F00000, 0x10000)
RET, SP, LVP = 0x02FFFFF0, 0x40F0F000, 0x40001000
uc.mem_write(RET, bytes.fromhex('feffffea'))
state = {'t': 0, 'err': 0, 'calls': 0, 'sp': []}
def otm(u, a, s, _):
    state['calls'] += 1; state['sp'].append(u.reg_read(UC_ARM_REG_SP))
    p = u.reg_read(UC_ARM_REG_R0)
    u.mem_write(p, struct.pack('<II', 0x1234, state['t'] & 0xffffffff))
    u.reg_write(UC_ARM_REG_R0, state['err'] & 0xffffffff)
    u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
uc.hook_add(UC_HOOK_CODE, otm, begin=P.GET_OTM, end=P.GET_OTM)
KEEP = {r: 0x5000 + i for i, r in enumerate((UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
                                              UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11))}
def call(peak, live, t, err=0):
    uc.mem_write(LVP, b'\0' * 0x100); uc.mem_write(LVP + 0xd4, bytes([peak])); uc.mem_write(LVP + 0x92, bytes([live]))
    state.update(t=t, err=err, calls=0, sp=[])
    for r, x in KEEP.items(): uc.reg_write(r, x)
    uc.reg_write(UC_ARM_REG_R0, LVP); uc.reg_write(UC_ARM_REG_SP, SP); uc.reg_write(UC_ARM_REG_LR, RET)
    uc.emu_start(P.GETTER, RET, count=1000)
    assert uc.reg_read(UC_ARM_REG_SP) == SP
    for r, x in KEEP.items(): assert uc.reg_read(r) == x
    return uc.reg_read(UC_ARM_REG_R0), state['calls']
n = 0
random.seed(22)
for peak in (0, 1, 2, 255):
    for live in (0, 1):
        for _ in range(60):
            t = random.choice([random.randrange(1 << 32), random.randrange(10000), 0xffffffff, 249, 250, 499, 500])
            err = random.choice([0, 0, 0, -50])
            v, calls = call(peak, live, t, err)
            if not peak or not live: exp, ec = peak, 0
            elif err: exp, ec = peak, 1
            else: exp, ec = (0 if (t // P.HALF) & 1 else peak), 1
            assert (v, calls) == (exp, ec), (peak, live, t, err, v, calls)
            assert all(s % 8 == 0 for s in state['sp'])
            n += 1
# every 32-bit t: the magic division equals t // 250 (spot check over the range)
for t in list(range(0, 2000)) + [random.randrange(1 << 32) for _ in range(20000)] + [0xffffffff, 0xfffffffe]:
    assert ((t * P.MAGIC) >> P.SHIFT) == t // P.HALF, t
    n += 1
print('peakblink emulator tests passed:', n)
