#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Local, read-only photo container and fixed Legend token checks.

No image decoder, metadata dumper, network access, sidecar or filename output.
Never follow Exif, GPS, MakerNote or face-region pointers. The only strings
searched are fixed ASCII tokens. A token alone does not validate a raw payload.
"""
import argparse
import json
import os
import re
import stat

TOKENS = ("Legend.M9", "Legend.M9.meta", "Legend.M3", "Legend.MONOPAN", "image/mipiraw10")
XMP = b"http://ns.adobe.com/xap/1.0/\0"
MAX_ITEMS = 32768
NEXT_MARKER = re.compile(rb"\xff[^\x00\xd0-\xd7]")


class Unknown(Exception):
    pass


def require(ok):
    if not ok:
        raise Unknown()


class Photo:
    def __init__(self, file):
        self.f = file
        st = os.fstat(file.fileno())
        require(stat.S_ISREG(st.st_mode))
        self.size = st.st_size
        self.kind = "unknown"
        self.tokens = set()
        self.budget = MAX_ITEMS
        self.extra = {}

    def take(self, pos, count):
        require(0 <= pos <= pos + count <= self.size and count <= 65536)
        self.f.seek(pos)
        raw = self.f.read(count)
        require(len(raw) == count)
        return raw

    def tick(self):
        self.budget -= 1
        require(self.budget >= 0)

    def number(self, pos, width=2, order="big"):
        return int.from_bytes(self.take(pos, width), order)

    def scan(self, pos, end):
        # Byte matching only, with overlap to catch chunk boundaries.
        tail = b""
        while pos < end:
            b = self.take(pos, min(65536, end - pos))
            pos += len(b)
            buf = tail + b
            for token in TOKENS:
                if token.encode("ascii") in buf:
                    self.tokens.add(token)
            tail = buf[-32:]

    def jpeg(self):
        self.kind = "JPEG"
        pos = 2
        frame = scan = data = False
        while True:
            self.tick()
            require(self.number(pos, 1) == 255)
            pos += 1
            while self.number(pos, 1) == 255:
                self.tick()
                pos += 1
            marker = self.number(pos, 1)
            pos += 1
            if marker == 217:
                require(frame and scan and data)
                self.extra["trailing_data"] = pos < self.size
                # There may be another image with private Exif here.
                # The existence of trailing bytes does not identify their type.
                return
            require(marker not in (0, 1, 216) and not 208 <= marker <= 215)
            n = self.number(pos)
            end = pos + n
            require(n >= 2 and end <= self.size)
            p = pos + 2
            if marker in (192, 193, 194, 195, 197, 198, 199, 201, 202, 203, 205, 206, 207):
                require(n >= 11 and self.number(p+1) and self.number(p+3))
                require(n == 8 + 3 * self.number(p+5, 1))
                frame = True
            elif marker == 225:
                # Skip Exif, including GPS, thumbnail, sensor and device fields.
                if n >= 2+len(XMP) and self.take(p, 6) == b"http:/" and self.take(p, len(XMP)) == XMP:
                    self.scan(p+len(XMP), end)
            elif 226 <= marker <= 239:
                self.scan(p, end)
            elif marker == 218:
                require(frame and n >= 8 and n == 6 + 2 * self.number(p, 1))
                scan = True
                start = end
                while end < self.size:
                    b = self.take(end, min(65536, self.size-end))
                    following = NEXT_MARKER.search(b)
                    if following is not None:
                        end += following.start()
                        break
                    require(len(b) > 1)
                    end += len(b) - int(b[-1] == 255)
                require(end > start)
                data = True
            pos = end

    def boxes(self, pos, end):
        while pos < end:
            self.tick()
            require(pos + 8 <= end)
            n, typ = self.number(pos, 4), self.take(pos+4, 4)
            header = 8
            if n == 1:
                require(pos+16 <= end)
                n, header = self.number(pos+8, 8), 16
            elif n == 0:
                n = end-pos
            require(header <= n <= end-pos)
            yield typ, pos+header, pos+n
            pos += n

    def locations(self, start, end):
        """Single-file HEIF subset. Refuse external data or unsupported methods."""
        pos = start
        def get(width):
            nonlocal pos
            require(pos + width <= end)
            value = self.number(pos, width)
            pos += width
            return value
        version = get(4) >> 24
        require(version in (0, 1, 2))
        n = get(2)
        off, length, base, index = (n >> 12, n >> 8 & 15, n >> 4 & 15, n & 15)
        require(all(w in (0, 4, 8) for w in (off, length, base, index)) and length)
        width = 4 if version == 2 else 2
        result = {}
        for _ in range(get(width)):
            self.tick()
            item = get(width)
            mode = get(2) if version else 0
            require(item not in result and mode in (0, 1) and not get(2))
            origin = get(base)
            parts = []
            for _ in range(get(2)):
                self.tick()
                if version and index:
                    get(index)
                at = origin + get(off)
                parts.append((at, at + get(length)))
            result[item] = mode, parts
        require(pos == end)
        return result

    def heif(self):
        self.kind = "ISO-BMFF"
        pict = False
        media, inline, locations = [], [], {}
        primary = 0
        images = set()
        for typ, p, end in self.boxes(0, self.size):
            if typ == b"ftyp":
                require(8 <= end-p <= 4096 and (end-p)%4 == 0)
                brands = {self.take(p, 4)}
                brands.update(self.take(i, 4) for i in range(p+8, end, 4))
                require(not brands.intersection((b"avif", b"avis")))
                require(brands.intersection((b"mif1", b"heic", b"heix", b"heim", b"heis")))
                self.kind = "HEIF"
            elif typ == b"meta":
                require(end >= p+4)
                for t, a, b in self.boxes(p+4, end):
                    if t == b"hdlr" and b-a >= 12:
                        pict = self.take(a+8, 4) == b"pict"
                    elif t == b"pitm" and b-a >= 6:
                        width = 2 if self.number(a, 1) == 0 else 4
                        require(b-a >= 4+width)
                        primary = self.number(a+4, width)
                    elif t == b"iloc" and b-a >= 8:
                        locations = self.locations(a, b)
                    elif t == b"iinf":
                        require(b-a >= 6)
                        count_bytes = 2 if self.number(a, 1) == 0 else 4
                        require(b-a >= 4+count_bytes)
                        count = self.number(a+4, count_bytes)
                        for k, x, y in self.boxes(a+4+count_bytes, b):
                            require(k == b"infe")
                            count -= 1
                            require(y-x >= 4)
                            version = self.number(x, 1)
                            if version not in (2, 3):
                                continue
                            width = 2 if version == 2 else 4
                            require(y-x >= 10+width)
                            item = self.number(x+4, width)
                            item_type = self.take(x+6+width, 4)
                            if item_type in (b"hvc1", b"grid", b"jpeg", b"av01", b"iden", b"iovl"):
                                images.add(item)
                            if item_type != b"Exif":
                                self.scan(x+10+width, y)
                        require(count == 0)
                    elif t == b"idat":
                        inline.append((a, b))
            elif typ == b"mdat":
                # Media data can include Exif. Do not search it.
                media.append((p, end))
        require(self.kind == "HEIF" and pict and primary and primary in images and primary in locations)
        mode, parts = locations[primary]
        require(parts)
        if mode:
            require(len(inline) == 1)
            media = [(0, inline[0][1] - inline[0][0])]
        require(len(parts)*len(media) <= MAX_ITEMS)
        for lo, hi in parts:
            require(any(m <= lo < hi <= n for m, n in media))

    def dng(self, endian):
        self.kind = "TIFF"
        num = lambda p, n=4: self.number(p, n, endian)
        work = [num(4)]
        seen = set()
        image = False
        while work:
            p = work.pop()
            require(8 <= p and p not in seen and len(seen) < 64)
            seen.add(p)
            count = num(p, 2)
            require(p+6+12*count <= self.size)
            fields = {}
            for i in range(count):
                self.tick()
                at = p+2+i*12
                tag = num(at, 2)
                if tag not in (256, 257, 262, 273, 279, 324, 325, 330, 50706):
                    continue
                fmt, length = num(at+2, 2), num(at+4)
                require(0 < length <= MAX_ITEMS)
                width = {1:1, 3:2, 4:4, 13:4}.get(fmt)
                require(width and tag not in fields)
                off = at+8 if length*width <= 4 else num(at+8)
                require(off+width*length <= self.size)
                values = []
                for j in range(length):
                    self.tick()
                    values.append(num(off+j*width, width))
                fields[tag] = values
                if tag == 50706 and fmt == 1 and length == 4 and values[0] == 1:
                    self.kind = "DNG"
            work.extend(fields.get(330, []))
            if fields.get(262) not in ([32803], [34892]):
                continue
            require(fields.get(256, [0])[0] and fields.get(257, [0])[0])
            starts, sizes = (324, 325) if 324 in fields else (273, 279)
            require(starts in fields and sizes in fields and len(fields[starts]) == len(fields[sizes]))
            for offset, n in zip(fields[starts], fields[sizes]):
                require(offset >= 8 and n and offset+n <= self.size)
            image = True
        require(self.kind == "DNG" and image)

    def inspect(self):
        ok = False
        try:
            signature = self.take(0, 4)
            if signature.startswith(b"\xff\xd8"):
                self.jpeg()
            elif signature in (b"II*\0", b"MM\0*"):
                self.dng("little" if signature[:2] == b"II" else "big")
            elif self.take(4, 4) == b"ftyp":
                self.heif()
            else:
                raise Unknown()
            ok = True
        except Unknown:
            pass
        return {"格式候选": self.kind, "容器基本结构": "通过" if ok else "无法确认",
                "命中固定字串": sorted(self.tokens), "附加段": self.extra,
                "扫描范围": {"JPEG": "标准 XMP 和 APP2 至 APP15，跳过 Exif 和 EOI 后数据",
                            "HEIF": "非 Exif 的 iinf 项目声明，跳过媒体内容",
                            "DNG": "仅核对版本和原始图像区段边界，不扫描标记"}.get(self.kind, "未确认"),
                "照片可解码及附加数据完整性": "未验证", "徕卡一瞬实际生效": "无法仅凭此检查判定"}


def check(path):
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise Unknown()
        with open(path, "rb", buffering=0) as f:
            return Photo(f).inspect()
    except (Unknown, OSError, ValueError):
        return {"容器基本结构": "文件无法读取"}


def main():
    ap = argparse.ArgumentParser(description="本机只读检查 JPEG、HEIF 和 DNG。字串仅供排查，未命中也不能排除功能。")
    ap.add_argument("samples", nargs="+")
    args = ap.parse_args()
    for i, path in enumerate(args.samples, 1):
        print(json.dumps({"样片编号": i, **check(path)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
