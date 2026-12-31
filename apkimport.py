"""New version of an APK that this bot built. Other people's APKs are refused: the signature must be ours."""
import io, struct, zipfile
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
import localapk
from db import q

def _lp(data, at=0):
    n = struct.unpack_from("<I", data, at)[0]
    return data[at + 4:at + 4 + n], at + 4 + n

def signed_by(apk, label=""):
    """True only if this exact file carries our signature."""
    try:
        end = apk.rfind(b"PK\x05\x06")
        cd = struct.unpack_from("<I", apk, end + 16)[0]
        if apk[cd - 16:cd] != b"APK Sig Block 42":
            return False
        start = cd - struct.unpack_from("<Q", apk, cd - 24)[0] - 8
        value = apk[start + 20:cd - 24]
        signer = _lp(_lp(value)[0])[0]
        signed, at = _lp(signer)
        signature = _lp(_lp(_lp(signer, at)[0])[0], 4)[0]
        unsigned = apk[:start] + apk[cd:end] + apk[end:end + 16] + struct.pack("<I", start) + apk[end + 20:]
        key = localapk.signing_identity(label)[0]
        key.public_key().verify(signature, signed, ec.ECDSA(hashes.SHA256()))
        # signing the same content again must give the same content digest
        again = localapk.sign_v2(unsigned, label)
        new_cd = struct.unpack_from("<I", again, again.rfind(b"PK\x05\x06") + 16)[0]
        new_start = new_cd - struct.unpack_from("<Q", again, new_cd - 24)[0] - 8
        digest = lambda block: _lp(_lp(_lp(_lp(block)[0])[0])[0])[0]
        return digest(value) == digest(again[new_start + 20:new_cd - 24])
    except Exception:
        return False

def read(apk):
    """Returns (project id or None, web files). Raises ValueError for anything not built here."""
    with zipfile.ZipFile(io.BytesIO(apk)) as z:
        if sum(i.file_size for i in z.infolist()) > 100_000_000:
            raise ValueError("APK অনেক বড়")
        manifest = z.read("AndroidManifest.xml")
        assets = {n[7:]: z.read(n) for n in z.namelist()
                  if n.startswith("assets/") and ".." not in n and n != "assets/three.min.js"}
    pid = next((int(k[4:]) for k, v in q("SELECT key,value FROM prefs WHERE key LIKE 'pkg:%'")
                if v and v.encode("utf-16le") in manifest), None)
    if "index.html" not in assets or not (signed_by(apk) or pid and signed_by(apk, f"p{pid}")):
        raise ValueError("এই APK এই বট দিয়ে বানানো নয় (অথবা BOT_TOKEN/MASTER_KEY বদলেছে)। অন্যের APK বদলে দেওয়া হয় না।")
    return pid, assets
