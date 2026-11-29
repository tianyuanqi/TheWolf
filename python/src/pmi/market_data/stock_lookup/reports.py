"""在本项目的 macOS 宿主用系统 PDF 读取器核验原件，不执行文档内容。"""

import ctypes as C
from ctypes.util import find_library
from functools import lru_cache
import re
from typing import NamedTuple


class CellText(NamedTuple):
    """PDFKit 印刷行中的一个文字段，坐标以该页 PDF 点为单位。"""

    left: float
    right: float
    text: str

    @property
    def center(self) -> float:
        return (self.left + self.right) / 2


def _cell_rows(parts: list) -> list[tuple[CellText, ...]]:
    rows = []
    for y, cell in sorted(parts, key=lambda item: (-item[0], item[1].left)):
        if not rows or rows[-1][0] - y > 3:
            rows.append((y, []))
        rows[-1][1].append(cell)
    return [tuple(sorted(cells)) for _, cells in rows]


@lru_cache(maxsize=1)
def _reader():
    core = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    graphics = C.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")

    def function(lib, name, result, *arguments):
        method = getattr(lib, name)
        method.restype, method.argtypes = result, arguments
        return method

    pointer = C.c_void_p
    return (
        function(core, "CFDataCreate", pointer, pointer, C.c_char_p, C.c_long),
        function(graphics, "CGDataProviderCreateWithCFData", pointer, pointer),
        function(graphics, "CGPDFDocumentCreateWithProvider", pointer, pointer),
        function(graphics, "CGPDFDocumentGetNumberOfPages", C.c_size_t, pointer),
        function(graphics, "CGPDFDocumentIsUnlocked", C.c_bool, pointer),
        function(graphics, "CGPDFDocumentGetPage", pointer, pointer, C.c_size_t),
        function(graphics, "CGPDFDocumentRelease", None, pointer),
        function(graphics, "CGDataProviderRelease", None, pointer),
        function(core, "CFRelease", None, pointer),
    )


def readable_pdf(raw: bytes) -> bool:
    if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-1024:]:
        return False
    data_create, provider_create, open_pdf, pages, unlocked, page, close, release, free = _reader()
    data = data_create(None, raw, len(raw))
    if not data:
        return False
    try:
        provider = provider_create(data)
        if not provider:
            return False
        try:
            document = open_pdf(provider)
            if not document:
                return False
            try:
                return bool(unlocked(document) and pages(document) and page(document, 1))
            finally:
                close(document)
        finally:
            release(provider)
    finally:
        free(data)


class _Rect(C.Structure):
    _fields_ = [(k, C.c_double) for k in ("x", "y", "width", "height")]


def _visual_lines(parts):
    """PDFKit 给出同一文字行的各段，以印刷坐标恢复列顺序。"""
    rows = []
    for y, x, text in sorted(parts, key=lambda p: (-p[0], p[1])):
        if not rows or rows[-1][0] - y > 3:
            rows.append((y, []))
        rows[-1][1].append((x, text))
    return "\n".join(" ".join(t.strip() for _, t in sorted(row)) for _, row in rows)


def _has_quarter_columns(parts):
    """按横坐标验证四个季名、对应月份和营业收入数值列。换行的表头仍归其印刷列。"""
    headings = [y for y, _, t in parts if "年分季度主要财务数据" in "".join(t.split())]
    if len(headings) != 1:
        return False
    below = [(y, x, "".join(t.split())) for y, x, t in parts if y < headings[0]]
    sales = [y for y, _, label in below if label == "营业收入"]
    if not sales:
        return False
    line = max(sales)
    header = [(x, label) for y, x, label in below if y > line + 3]
    columns = sorted((x, label) for x, label in header if re.fullmatch(r"第[一二三四]季度", label))
    if [label for _, label in columns] != ["第一季度", "第二季度", "第三季度", "第四季度"]:
        return False
    months = sorted((x, m[1]) for x, label in header
                    if (m := re.fullmatch(r"[（(](\d{1,2}-\d{1,2})月(?:份?[）)]?)?", label)))
    if [span for _, span in months] != ["1-3", "4-6", "7-9", "10-12"]:
        return False
    amounts = sorted(x for y, x, label in below if abs(y - line) <= 3
                     and re.fullmatch(r"-?[\d,]+(?:\.\d+)?", label))
    if len(amounts) != 4:
        return False
    xs = [x for x, _ in columns]
    return all(min(range(4), key=lambda j: abs(x - xs[j])) == i
               for i in range(4) for x in (months[i][0], amounts[i]))


@lru_cache(maxsize=1)
def _text_reader():
    """使用宿主已有 PDFKit 的只读文本层，在工作线程独立管理 Objective-C 对象。"""
    C.CDLL(find_library("PDFKit"))
    objc = C.CDLL(find_library("objc"))
    ptr = C.c_void_p
    msg = C.CFUNCTYPE(ptr, ptr, ptr)(("objc_msgSend", objc))
    at_index = C.CFUNCTYPE(ptr, ptr, ptr, C.c_size_t)(("objc_msgSend", objc))
    with_data = C.CFUNCTYPE(ptr, ptr, ptr, ptr)(("objc_msgSend", objc))
    page_count = C.CFUNCTYPE(C.c_size_t, ptr, ptr)(("objc_msgSend", objc))
    string_bytes = C.CFUNCTYPE(C.c_char_p, ptr, ptr)(("objc_msgSend", objc))
    release = C.CFUNCTYPE(None, ptr, ptr)(("objc_msgSend", objc))
    get_class = C.CFUNCTYPE(ptr, C.c_char_p)(("objc_getClass", objc))
    selector = C.CFUNCTYPE(ptr, C.c_char_p)(("sel_registerName", objc))
    push = C.CFUNCTYPE(ptr)(("objc_autoreleasePoolPush", objc))
    pop = C.CFUNCTYPE(None, ptr)(("objc_autoreleasePoolPop", objc))
    document_class = get_class(b"PDFDocument")

    import platform
    if platform.machine() == "x86_64":
        get_bounds = C.CFUNCTYPE(None, C.POINTER(_Rect), ptr, ptr, ptr)(("objc_msgSend_stret", objc))
        def bounds(obj, sel, page):
            rect = _Rect()
            get_bounds(C.byref(rect), obj, sel, page)
            return rect
    else:
        bounds = C.CFUNCTYPE(_Rect, ptr, ptr, ptr)(("objc_msgSend", objc))
    select_rect = C.CFUNCTYPE(ptr, ptr, ptr, _Rect)(("objc_msgSend", objc))

    def pages(raw: bytes, visual=None, quarter_headers=None, coordinates=None) -> list[str]:
        from .sources import invalid

        pool = push()
        data = _reader()[0](None, raw, len(raw))
        document = None
        try:
            if not data or not document_class:
                raise invalid("报告文本层无法打开")
            document = with_data(msg(document_class, selector(b"alloc")), selector(b"initWithData:"), data)
            count = page_count(document, selector(b"pageCount"))
            if not 0 < count <= 2500:
                raise invalid("报告页数无法核对")
            result = []
            for i in range(count):
                page = at_index(document, selector(b"pageAtIndex:"), i)
                value = msg(page, selector(b"string")) if visual is None else None
                text = string_bytes(value, selector(b"UTF8String")) if value else None
                contents = text.decode("utf8") if text else ""
                if visual is not None:
                    contents = ""
                    if i in visual:
                        whole = select_rect(page, selector(b"selectionForRect:"), _Rect(-100, -100, 3000, 3000))
                        parts = msg(whole, selector(b"selectionsByLine"))
                        runs = []
                        positioned = []
                        for j in range(page_count(parts, selector(b"count"))):
                            part = at_index(parts, selector(b"objectAtIndex:"), j)
                            box = bounds(part, selector(b"boundsForPage:"), page)
                            string = msg(part, selector(b"string"))
                            data_bytes = string_bytes(string, selector(b"UTF8String")) if string else None
                            if data_bytes:
                                y = box.y + box.height / 2
                                segment = data_bytes.decode("utf8").strip()
                                runs.append((y, box.x, segment))
                                if coordinates is not None and segment:
                                    positioned.append((y, CellText(box.x, box.x + box.width, segment)))
                        if coordinates is not None:
                            coordinates[i + 1] = _cell_rows(positioned)
                        contents = _visual_lines(runs)
                        if quarter_headers is not None and _has_quarter_columns(runs):
                            quarter_headers.add(i + 1)
                result.append(contents)
            return result
        finally:
            if document:
                release(document, selector(b"release"))
            if data:
                _reader()[-1](data)
            pop(pool)
    return pages


def text_pages(raw: bytes) -> list[str]:
    """保持页码，用系统 PDF 读取器提取可选中文本；扫描件和歧义栏留待核对。"""
    return _text_reader()(raw)


def table_pages(raw: bytes, indices: set[int], *, quarter_headers=None) -> list[str]:
    return _text_reader()(raw, indices, quarter_headers)


def positioned_pages(raw: bytes, indices: set[int]) -> dict[int, list[tuple[CellText, ...]]]:
    """仅读取候选页的行与横坐标，保留原件的一基页码。"""
    result = {}
    if indices:
        _text_reader()(raw, indices, coordinates=result)
    return result
