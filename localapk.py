"""Build a signed APK on the bot server itself (web apps only). No Android SDK or GitHub needed."""
import base64, datetime, hashlib, io, re, struct, zipfile
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
import apkbuild, apktemplate, appwriter, config

def patch_manifest(data, replace):
    """Rewrite strings in Android binary XML."""
    pool = 8
    _, head, size, count, styles, flags, start, _ = struct.unpack_from("<HHIIIIII", data, pool)
    assert styles == 0
    utf8 = flags & 0x100
    offsets = struct.unpack_from(f"<{count}I", data, pool + head)
    strings = []
    for off in offsets:
        p = pool + start + off
        if utf8:
            p += 2 if data[p] & 0x80 else 1          # UTF-16 length
            n = data[p]
            p += 1
            if n & 0x80:
                n = (n & 0x7F) << 8 | data[p]
                p += 1
            strings.append(data[p:p + n].decode("utf-8"))
        else:
            n = struct.unpack_from("<H", data, p)[0]
            strings.append(data[p + 2:p + 2 + n * 2].decode("utf-16le"))
    body, new_offsets = b"", []
    for s in (replace.get(s, s) for s in strings):   # always written as UTF-16
        new_offsets.append(len(body))
        raw = s.encode("utf-16le")
        body += struct.pack("<H", len(raw) // 2) + raw + b"\0\0"
    body += b"\0" * (-len(body) % 4)
    new_start = 28 + 4 * count
    chunk = struct.pack("<HHIIIIII", 1, 28, new_start + len(body), count, 0, 0, new_start, 0)
    chunk += struct.pack(f"<{count}I", *new_offsets) + body
    out = data[:8] + chunk + data[pool + size:]
    return out[:4] + struct.pack("<I", len(out)) + out[8:]

def version_code(data, number):
    """Set android:versionCode in the binary manifest."""
    out = bytearray(data)
    pos = 8 + struct.unpack_from("<I", data, 12)[0]
    size = struct.unpack_from("<I", data, pos + 4)[0]
    ids = struct.unpack_from(f"<{(size - 8) // 4}I", data, pos + 8)
    pos += size
    while pos < len(data):
        kind, _, length = struct.unpack_from("<HHI", data, pos)
        if kind == 0x0102:
            for i in range(struct.unpack_from("<H", data, pos + 28)[0]):
                off = pos + 36 + 20 * i
                name = struct.unpack_from("<I", data, off + 4)[0]
                if name < len(ids) and ids[name] == 0x0101021B:
                    struct.pack_into("<I", out, off + 16, max(1, number))
        pos += length
    return bytes(out)

def landscape(data):
    """Lock a game to landscape and hide the status bar (edits Android binary XML)."""
    size, count = struct.unpack_from("<I", data, 12)[0], struct.unpack_from("<I", data, 16)[0]
    strings_end = 8 + size
    map_size = struct.unpack_from("<I", data, strings_end + 4)[0]
    ids = list(struct.unpack_from(f"<{(map_size - 8) // 4}I", data, strings_end + 8))
    at = len(ids)       # the new attribute name goes right after the last resource-mapped string
    offsets = list(struct.unpack_from(f"<{count}I", data, 36))
    pool = data[36 + 4 * count:strings_end]          # UTF-16, as patch_manifest writes it
    name = "screenOrientation"
    offsets.insert(at, len(pool))
    pool += struct.pack("<H", len(name)) + name.encode("utf-16le") + b"\0\0"
    pool += b"\0" * (-len(pool) % 4)
    start = 28 + 4 * (count + 1)
    out = struct.pack("<HHIIIIII", 1, 28, start + len(pool), count + 1, 0, 0, start, 0)
    out += struct.pack(f"<{count + 1}I", *offsets) + pool
    ids.append(0x0101001E)
    out += struct.pack(f"<HHI{len(ids)}I", 0x0180, 8, 8 + 4 * len(ids), *ids)

    def moved(i):
        return i + 1 if i != 0xFFFFFFFF and i >= at else i

    pos = strings_end + map_size
    while pos < len(data):
        kind, _, length = struct.unpack_from("<HHI", data, pos)
        chunk = bytearray(data[pos:pos + length])

        def shift(off):
            struct.pack_into("<I", chunk, off, moved(struct.unpack_from("<I", chunk, off)[0]))

        shift(12)                                     # comment
        shift(16)
        if kind in (0x0100, 0x0101, 0x0103):
            shift(20)
        if kind == 0x0102:                            # start of an element
            shift(20)
            tag = struct.unpack_from("<I", data, pos + 20)[0]
            n = struct.unpack_from("<H", chunk, 28)[0]
            attrs = []
            for i in range(n):
                off = 36 + 20 * i
                for field in (0, 4, 8):
                    shift(off + field)
                typ = chunk[off + 15]
                if typ == 3:
                    shift(off + 16)
                a_name, value = struct.unpack_from("<I", chunk, off + 4)[0], struct.unpack_from("<I", chunk, off + 16)[0]
                if a_name < len(ids) and ids[a_name] == 0x01010000 and typ == 1:    # android:theme
                    struct.pack_into("<I", chunk, off + 16, 0x0103000A)    # Theme.Black.NoTitleBar.Fullscreen
                attrs.append(bytes(chunk[off:off + 20]))
            tag_at = offsets[moved(tag)]
            chars = struct.unpack_from("<H", pool, tag_at)[0]
            if pool[tag_at + 2:tag_at + 2 + chars * 2].decode("utf-16le") == "activity":
                uri = struct.unpack_from("<I", attrs[0], 0)[0]
                new = struct.pack("<IIIHBBI", uri, at, 0xFFFFFFFF, 8, 0, 0x10, 6)    # sensorLandscape
                rid = lambda a: (lambda i: ids[i] if i < len(ids) else 0xFFFFFFFF)(struct.unpack_from("<I", a, 4)[0])
                attrs.insert(sum(rid(a) < 0x0101001E for a in attrs), new)
                chunk = chunk[:36] + b"".join(attrs)
                struct.pack_into("<I", chunk, 4, len(chunk))
                struct.pack_into("<H", chunk, 28, len(attrs))
        out += bytes(chunk)
        pos += length
    return struct.pack("<HHI", 3, 8, 8 + len(out)) + out

def signing_identity(label=""):
    """label="" is the shared key; "p<id>" gives a project its own key."""
    """Same key and certificate after every restart, so app updates install over old ones."""
    order = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
    seed = int.from_bytes(hashlib.sha512(b"apk-sign:" + config.MASTER_KEY + label.encode()).digest(), "big")
    key = ec.derive_private_key(seed % (order - 1) + 1, ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "App Builder")])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(datetime.datetime(2025, 1, 1))
            .not_valid_after(datetime.datetime(2055, 1, 1))
            .sign(key, hashes.SHA256(), ecdsa_deterministic=True))
    return key, cert

def lp(data):
    return struct.pack("<I", len(data)) + data

def sign_v2(apk, label=""):
    """APK Signature Scheme v2 with ECDSA P-256 / SHA-256."""
    end = apk.rfind(b"PK\x05\x06")
    cd = struct.unpack_from("<I", apk, end + 16)[0]
    chunks = []
    for section in (apk[:cd], apk[cd:end], apk[end:]):
        for i in range(0, len(section), 1 << 20):
            part = section[i:i + (1 << 20)]
            chunks.append(hashlib.sha256(b"\xa5" + lp(part)).digest())
    digest = hashlib.sha256(b"\x5a" + struct.pack("<I", len(chunks)) + b"".join(chunks)).digest()
    key, cert = signing_identity(label)
    alg = struct.pack("<I", 0x0201)
    signed = (lp(lp(alg + lp(digest))) + lp(lp(cert.public_bytes(serialization.Encoding.DER))) + lp(b""))
    signature = key.sign(signed, ec.ECDSA(hashes.SHA256()))
    public = key.public_key().public_bytes(serialization.Encoding.DER,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    value = lp(lp(lp(signed) + lp(lp(alg + lp(signature))) + lp(public)))
    pair = struct.pack("<QI", len(value) + 4, 0x7109871A) + value
    total = struct.pack("<Q", len(pair) + 24)
    block = total + pair + total + b"APK Sig Block 42"
    tail = apk[end:end + 16] + struct.pack("<I", cd + len(block)) + apk[end + 20:]
    return apk[:cd] + block + apk[cd:end] + tail

def build(assets, name, pid, package=None, own_key=False, version=""):
    if "index.html" not in assets:
        raise ValueError("index.html নেই")
    assets = appwriter.add_saver(appwriter.vendor(assets))
    page = assets["index.html"].decode("utf-8", "ignore")
    refs = re.findall(r"""<(?:script[^>]*?\ssrc|link[^>]*?\shref)=["']([^"'?#:]+\.(?:js|css))["']""", page)
    missing = [r for r in refs if r.removeprefix("./").lstrip("/") not in assets]
    if missing:
        raise ValueError("APK বানানো হয়নি, এই ফাইল নেই: " + ", ".join(missing[:5]))
    if errors := appwriter.js_errors(assets):
        raise ValueError("APK বানানো হয়নি, কোডে ভুল আছে: " + "; ".join(f"{p}: {e}" for p, e in errors[:3]))
    label = "".join(c for c in name if c.isalnum() or c.isspace() or "\u0980" <= c <= "\u09ff").strip()[:30]
    manifest = patch_manifest(base64.b64decode(apktemplate.MANIFEST),
                              {"com.appbuilder.template": package or f"com.appbuilder.p{pid}", "APPLABEL": label or "My App", "1.0": version or "1.0"})
    if str(version).isdigit():
        manifest = version_code(manifest, int(version))
    if apkbuild.is_game(assets, name):
        manifest = landscape(manifest)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        # resources.arsc: first and uncompressed, so its data is 4-byte aligned
        z.writestr(zipfile.ZipInfo("resources.arsc"), base64.b64decode(apktemplate.ARSC), zipfile.ZIP_STORED)
        z.writestr(apktemplate.ICON_PATH, assets.get("app-icon.png") or base64.b64decode(apktemplate.ICON))
        z.writestr("AndroidManifest.xml", manifest)
        z.writestr("classes.dex", base64.b64decode(apktemplate.DEX))
        for path, body in assets.items():
            z.writestr(f"assets/{path}", body)
    return sign_v2(buf.getvalue(), f"p{pid}" if own_key else "")
