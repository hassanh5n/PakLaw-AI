"""Install pinned Tesseract language files separately from ingestion."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / ".tessdata"
REVISION = "88169441a5a6de8aa40939d709b3db1ab4270774"
CHECKSUMS = {
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
    "urd": "62e8250ce2a994106e313a82e26a516a39e2cf159d0ce3c5b5008387fd0d555f",
}


def install():
    ROOT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as temp:
        for lang, digest in CHECKSUMS.items():
            target = ROOT / f"{lang}.traineddata"
            if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
                continue
            url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{REVISION}/{target.name}"
            with urlopen(url, timeout=45) as response:
                data = response.read(10_000_000)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Unexpected checksum for {target.name}")
            staged = Path(temp) / target.name
            staged.write_bytes(data)
            staged.replace(target)
    print("Verified English and Urdu OCR models.")


if __name__ == "__main__":
    install()
