from __future__ import annotations

from pathlib import Path
from typing import Any


def extract_text_from_file(path: Path) -> dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".csv"}:
        return {"text": path.read_text(encoding="utf-8").strip(), "engine": "plain-text", "warnings": []}
    if suffix == ".pdf":
        return _extract_pdf_text(path)
    if suffix in {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}:
        return _extract_image_text(path)
    return {"text": "", "engine": "unsupported", "warnings": [f"暂不支持 {suffix} 文件"]}


def _extract_pdf_text(path: Path) -> dict[str, Any]:
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
        return {"text": text, "engine": "pypdf", "warnings": [] if text else ["PDF 未提取到文本"]}
    except Exception as exc:
        return {"text": "", "engine": "pypdf", "warnings": [f"PDF 文本提取失败: {exc}"]}


def _extract_image_text(path: Path) -> dict[str, Any]:
    try:
        from rapidocr_onnxruntime import RapidOCR

        engine = RapidOCR()
        result, _ = engine(str(path))
        lines = [item[1] for item in result or [] if len(item) >= 2]
        return {"text": "\n".join(lines), "engine": "RapidOCR", "warnings": []}
    except Exception as exc:
        return {
            "text": "",
            "engine": "RapidOCR unavailable",
            "warnings": [f"图片 OCR 不可用，请安装 rapidocr_onnxruntime 或上传文本/PDF 样例: {exc}"],
        }
