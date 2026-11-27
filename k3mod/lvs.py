# K-3 1.43 Live View service object ("lvs") addresses shared by the LV features.
#   GUARD  bit 0 set while the LV service is alive
#   MGR    manager object; lvs = [MGR + 0x14]
#   LVS_VT vtable the lvs object must point to (sanity check before touching it)
GUARD, MGR, LVS_VT = 0x40419E30, 0x404801B8, 0x02A3FB54
