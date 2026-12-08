"""把 PDF 的文字层和页面截图导出来，便于在没有 OCR 的情况下"看"说明书。

用法：
    py tools/pdf_extract.py "firmware\\voice-snr991x\\中文声控使用说明 副本.pdf"
    py tools/pdf_extract.py xxx.pdf --out docs/_pdf

输出：
    <out>\\text.txt            每页文字层（扫描页显示 [无文本层]）
    <out>\\page03_img01.png    每页内嵌图片
"""
import argparse
import pathlib
import sys

from pypdf import PdfReader


def main() -> int:
    ap = argparse.ArgumentParser(description="导出 PDF 文字层与内嵌图片")
    ap.add_argument("pdf", help="PDF 路径")
    ap.add_argument("--out", default=None, help="输出目录，默认 <pdf同名>_extract")
    args = ap.parse_args()

    pdf = pathlib.Path(args.pdf).expanduser().resolve()
    if not pdf.is_file():
        print(f"找不到文件：{pdf}")
        return 1

    out = pathlib.Path(args.out) if args.out else pdf.with_name(pdf.stem + "_extract")
    out.mkdir(parents=True, exist_ok=True)

    reader = PdfReader(str(pdf))
    lines: list[str] = []
    images = 0
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        lines.append(f"===== PAGE {i} =====")
        lines.append(text if text else "[无文本层]")
        for j, img in enumerate(page.images, start=1):
            name = out / f"page{i:02d}_img{j:02d}{pathlib.Path(img.name).suffix or '.png'}"
            name.write_bytes(img.data)
            images += 1
            lines.append(f"[图片] {name.name}")
        lines.append("")

    text_file = out / "text.txt"
    text_file.write_text("\n".join(lines), encoding="utf-8")
    print(f"共 {len(reader.pages)} 页 / {images} 张图片")
    print(f"文字：{text_file}")
    print(f"图片目录：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
