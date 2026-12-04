# K-3 1.43: orange frame on the menu background, to show at a glance that modified firmware is running
# (feature `menuframe`). The camera keeps three 720x480 background JPEGs in the image; table 0x02DDDEAC holds
# 3 x {u32 ptr, u32 size, u16 w, u16 h}.
# Body test (2026-12-04): the tab bar and the MENU bar are drawn over it, so only the left/right edges of the
# frame are visible in the menu. 0x027C67F0 copies size + 0xA bytes into a 0xEBA4-byte buffer, so a picture
# up to the original size is safe in place.
# Correction (test 23, 2026-12-04): the menu uses picture 1 (B, 0x02DCB75B, 0x7928 bytes), not picture 2. With
# our own picture in B the whole frame and text showed; Tore prefers just the orange side bars.
# The replacement is our own artwork (assets/menu_bg.jpg: dark gradient, orange bars at the left and right
# edges, no Ricoh pixels), baseline JPEG, 720x480, 4:2:0 like the original.
import os, struct
TABLE = 0x02DDDEAC
INDEX = 1
PIC, PIC_SIZE = 0x02DCB75B, 0x7928
ASSET = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'menu_bg.jpg')


def jpeg():
    j = open(ASSET, 'rb').read()
    assert j[:2] == b'\xff\xd8' and j[-2:] == b'\xff\xd9' and len(j) <= PIC_SIZE
    return j


def apply(img):
    j = jpeg()
    ent = TABLE + 12 * INDEX
    img.put(ent, struct.pack('<II', PIC, PIC_SIZE), struct.pack('<II', PIC, len(j)))
    img.put(PIC, img.orig(PIC, len(j)), j)
