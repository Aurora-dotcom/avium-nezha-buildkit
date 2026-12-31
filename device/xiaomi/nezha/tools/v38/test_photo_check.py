#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Structural fixtures only. No camera, personal image or external dependency."""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import photo_check as pc


def jpeg(mark=b"Legend.M9 image/mipiraw10", body=b"\x11\xff\x00\x22\xff\xd2\x33"):
    def seg(t, value):
        return bytes([255, t]) + struct.pack(">H", len(value)+2) + value
    return (b"\xff\xd8" + seg(225, b"Exif\0\0GPS-private Legend.M3") +
            seg(225, pc.XMP + mark) + seg(192, bytes([8,0,1,0,1,1,1,17,0])) +
            seg(218, bytes([1,1,0,0,63,0])) + body + b"\xff\xd9")


def heif(primary=1):
    def box(k, b):
        return struct.pack(">I", 8+len(b))+k+b
    def item(idx, kind, name):
        return box(b"infe", struct.pack(">IHH", 2<<24, idx, 0)+kind+name+b"\0")
    ftyp = box(b"ftyp", b"heic"+bytes(4)+b"mif1")
    info = (item(1,b"hvc1",b"Primary") + item(2,b"Exif",b"Legend.M9") +
            item(3,b"mime",b"Legend.MONOPAN\0image/mipiraw10"))
    def meta(start):
        loc = struct.pack(">IHHHHHII",0,0x4400,1,1,0,1,start,4)
        return box(b"meta",bytes(4)+box(b"hdlr",bytes(8)+b"pict") +
                   box(b"pitm",struct.pack(">IH",0,primary)) +
                   box(b"iloc",loc)+box(b"iinf",struct.pack(">IH",0,3)+info))
    return ftyp + meta(len(ftyp)+len(meta(0))+8) + box(b"mdat",b"Legend.M3 GPS-private")


def dng(order="<", count=4):
    fields=[(50706,1,4,b"\x01\x04\0\0"), (256,4,1,1), (257,4,1,1),
            (262,3,1,32803), (273,4,1,128), (279,4,1,count), (34853,4,1,132)]
    raw=(b"II" if order=="<" else b"MM")+struct.pack(order+"HIH",42,8,len(fields))
    for tag,fmt,n,value in fields:
        if isinstance(value,int):
            value=struct.pack(order+("H" if fmt==3 else "I"),value).ljust(4,b"\0")
        raw+=struct.pack(order+"HHI",tag,fmt,n)+value
    return raw.ljust(128,b"\0")+b"abcdGPS-private Legend.M3"


class TestPhoto(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"Private-person-camera.jpg"

    def inspect(self, data):
        self.path.write_bytes(data)
        result=pc.check(self.path)
        self.assertEqual(data,self.path.read_bytes())
        self.assertEqual(result["照片可解码及附加数据完整性"],"未验证")
        self.assertNotIn("private",json.dumps(result).lower())
        return result

    def test_jpeg(self):
        j=self.inspect(jpeg()+b"Legend.MONOPAN")
        self.assertEqual(j["格式候选"],"JPEG")
        self.assertEqual(j["容器基本结构"],"通过")
        self.assertTrue(j["附加段"]["trailing_data"])
        self.assertEqual(j["命中固定字串"],["Legend.M9","image/mipiraw10"])
        for size in [65534,65535,65536]:
            j=self.inspect(jpeg(b"Legend.M3",b"A"*size+b"\xff\x00"))
            self.assertEqual(j["容器基本结构"],"通过")
            self.assertEqual(j["命中固定字串"],["Legend.M3"])

    def test_heif(self):
        h=self.inspect(heif())
        self.assertEqual(h["格式候选"],"HEIF")
        self.assertEqual(h["容器基本结构"],"通过")
        self.assertEqual(h["命中固定字串"],["Legend.MONOPAN","image/mipiraw10"])
        self.assertNotEqual(self.inspect(heif(2))["容器基本结构"],"通过")
        bad=bytearray(heif())
        start=bad.index(b"iloc")+18
        bad[start:start+4]=bytes([255]*4)
        self.assertNotEqual(self.inspect(bad)["容器基本结构"],"通过")

    def test_dng(self):
        for endian in ["<",">"]:
            d=self.inspect(dng(endian))
            self.assertEqual(d["格式候选"],"DNG")
            self.assertEqual(d["容器基本结构"],"通过")
            self.assertFalse(d["命中固定字串"])
            self.assertNotEqual(self.inspect(dng(endian,999999))["容器基本结构"],"通过")

    def test_truncated_spoof(self):
        for data in [b"",b"Legend.M3 image/mipiraw10", b"\xff\xd8Legend.M9\xff\xd9",
                     jpeg()[:-2],jpeg(body=b""),heif()[:-1],dng()[:125],
                     b"\xff\xd8\xff\xe1\xff\xff",b"II*\0"+bytes([255]*4)]:
            self.assertNotEqual(self.inspect(data)["容器基本结构"],"通过")
        self.assertIn("Legend.M9",self.inspect(jpeg()[:-2])["命中固定字串"])

    def test_cli_privacy(self):
        self.path.write_bytes(jpeg())
        cmd=[sys.executable,"-B",pc.__file__,str(self.path),str(self.path)+".missing"]
        out=subprocess.check_output(cmd,stderr=subprocess.STDOUT,text=True)
        self.assertNotIn("private",out.lower())
        self.assertEqual(len(out.splitlines()),2)


if __name__=="__main__":
    unittest.main()
