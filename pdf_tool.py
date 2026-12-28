"""ضغط ملفات PDF وتقسيمها قبل رفعها. الملف الأصلي لا يتغير.

التثبيت:  pip install "pymupdf>=1.25"
الاستخدام:
  python pdf_tool.py ملف.pdf              ملف واحد
  python pdf_tool.py مجلد                 كل ملفات PDF في المجلد
خيارات:
  --pages 100    أقصى عدد صفحات لكل جزء
  --max-mb 30    أقصى حجم لكل جزء بالميجابايت
  --dpi 150      دقة الصور بعد الضغط (أقل = أصغر حجمًا)
  --quality 70   جودة الصور من 1 إلى 100
  --text         استخراج النص أيضًا إلى ملف txt
"""
import argparse
import sys
import unicodedata
from pathlib import Path

import pymupdf

MB = 1024 * 1024
SAVE = dict(garbage=4, deflate=True, use_objstms=1)


def new_folder(pdf):
    """مجلد جديد دائمًا، حتى لا تُستبدل نتائج سابقة."""
    n = 1
    while True:
        folder = pdf.with_name(f"{pdf.stem}_مضغوط" + (f"_{n}" if n > 1 else ""))
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            n += 1


def compress(pdf, dpi, quality):
    original = pdf.read_bytes()
    with pymupdf.open(stream=original, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("الملف محمي بكلمة مرور")
        doc.rewrite_images(dpi_threshold=dpi + 10, dpi_target=dpi, quality=quality)
        smaller = doc.tobytes(**SAVE)
    return min(original, smaller, key=len)


def split(doc, first, last, max_pages, max_bytes):
    """يعيد (أول صفحة، آخر صفحة، المحتوى) لكل جزء."""
    count = last - first + 1
    if count > max_pages:
        for start in range(first, last + 1, max_pages):
            yield from split(doc, start, min(start + max_pages - 1, last), max_pages, max_bytes)
        return
    with pymupdf.open() as part:
        part.insert_pdf(doc, from_page=first, to_page=last)
        data = part.tobytes(**SAVE)
    if len(data) > max_bytes and count > 1:
        middle = first + count // 2
        yield from split(doc, first, middle - 1, max_pages, max_bytes)
        yield from split(doc, middle, last, max_pages, max_bytes)
    else:
        yield first, last, data


def process(pdf, args):
    print(f"\n{pdf.name}")
    data = compress(pdf, args.dpi, args.quality)
    print(f"  الحجم: {pdf.stat().st_size / MB:.1f} ← {len(data) / MB:.1f} MB")
    max_bytes = args.max_mb * MB
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        folder = new_folder(pdf)
        if len(doc) <= args.pages and len(data) <= max_bytes:
            parts = [(0, len(doc) - 1, data)]
        else:
            parts = split(doc, 0, len(doc) - 1, args.pages, max_bytes)
        for first, last, content in parts:
            out = folder / f"{pdf.stem}_ص{first + 1:04d}-{last + 1:04d}.pdf"
            out.write_bytes(content)
            print(f"  {out.name}  ({len(content) / MB:.1f} MB)")
            if len(content) > max_bytes:
                print("  تنبيه: صفحة واحدة أكبر من الحد. جرّب --dpi أو --quality أقل")
        if args.text:
            text = "\n".join(f"--- صفحة {i} ---\n{page.get_text()}" for i, page in enumerate(doc, 1))
            text = unicodedata.normalize("NFKC", text)  # توحيد أشكال الحروف العربية
            (folder / f"{pdf.stem}.txt").write_text(text, encoding="utf-8")
            if not any(page.get_text().strip() for page in doc):
                print("  تنبيه: لا يوجد نص؛ الملف صور ممسوحة ويحتاج إلى OCR")
    print(f"  النتيجة في: {folder}")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("path", type=Path)
    p.add_argument("--pages", type=int, default=100)
    p.add_argument("--max-mb", type=float, default=30)
    p.add_argument("--dpi", type=int, default=150)
    p.add_argument("--quality", type=int, default=70)
    p.add_argument("--text", action="store_true")
    args = p.parse_args()
    if args.pages < 1 or args.max_mb <= 0 or args.dpi < 1 or not 1 <= args.quality <= 100:
        p.error("قيمة غير صالحة في الخيارات")

    if args.path.is_dir():
        files = sorted(f for f in args.path.iterdir() if f.suffix.lower() == ".pdf")
    else:
        files = [args.path]
    if not files:
        p.error("لا توجد ملفات PDF في المجلد")
    failed = 0
    for pdf in files:
        try:
            process(pdf, args)
        except Exception as error:
            failed += 1
            print(f"  تعذرت معالجة {pdf.name}: {error}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
