"""Shared helper for the emulator tests: repo root on sys.path, decrypted firmware on demand.

Set K3_FW to the official k3_v143.zip or fwdc220b.bin before running a test that needs the image:
    K3_FW=~/firmware/k3_v143.zip python tests/test_facesel.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def image():
    from k3mod.firmware import decrypt, read_official
    p = os.environ.get('K3_FW')
    if not p:
        sys.exit('set K3_FW to the official k3_v143.zip or fwdc220b.bin')
    return bytes(decrypt(read_official(p)))
