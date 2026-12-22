"""解密加密的 Excel 记账文件。

用法（在你自己的终端运行，密码只在本机输入，不会显示也不会保存）：
    cd /Users/ethan/.gemini/antigravity/scratch/pizza-report-agent
    .venv/bin/python decrypt.py

会把 data/raw/ 下所有加密的 .xlsx 解密到 data/decrypted/（解密副本仅存于本机）。
"""
import getpass
import io
import sys
from pathlib import Path

import msoffcrypto

ROOT = Path(__file__).parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "decrypted"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files = sorted(RAW.glob("*.xlsx"))
    if not files:
        sys.exit(f"未在 {RAW} 找到 .xlsx 文件")

    password = getpass.getpass("请输入 Excel 文件密码（输入时不显示）：")
    for f in files:
        with f.open("rb") as fh:
            office = msoffcrypto.OfficeFile(fh)
            if not office.is_encrypted():
                (OUT / f.name).write_bytes(f.read_bytes())
                print(f"[未加密，已复制] {f.name}")
                continue
            buf = io.BytesIO()
            try:
                office.load_key(password=password)
                office.decrypt(buf)
            except Exception as e:  # 密码错误等
                print(f"[失败] {f.name}：{e}（请确认密码是否正确）")
                continue
        (OUT / f.name).write_bytes(buf.getvalue())
        print(f"[成功] {f.name} → data/decrypted/{f.name}")


if __name__ == "__main__":
    main()
