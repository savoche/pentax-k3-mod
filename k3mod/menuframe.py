# K-3 1.43: orange frame on the menu background, to show at a glance that modified firmware is running
# (feature `menuframe`). The camera keeps three 720x480 background JPEGs in the image; table 0x02DDDEAC holds
# 3 x {u32 ptr, u32 size, u16 w, u16 h}. The menu uses picture 2 (0x02DD3083, 0xAE29 bytes, dark texture).
# Body test (2026-12-04): the tab bar and the MENU bar are drawn over it, so only the left/right edges of the
# frame are visible in the menu. 0x027C67F0 copies size + 0xA bytes into a 0xEBA4-byte buffer, so a picture
# up to the original size is safe in place.
# The replacement is our own artwork (assets/menu_bg.jpg: dark gradient, orange frame, no Ricoh pixels),
# baseline JPEG, 720x480, 4:2:0 like the original.
import os, struct
TABLE = 0x02DDDEAC
INDEX = 2
PIC, PIC_SIZE = 0x02DD3083, 0xAE29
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
