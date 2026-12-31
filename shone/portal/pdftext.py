"""PDF text helpers: Amharic/Tigrinya (Ethiopic) letters get the Noto Sans Ethiopic font."""
import os
import re
from xml.sax.saxutils import escape

_HERE = os.path.dirname(os.path.abspath(__file__))
_ETH = re.compile(r"([\u1200-\u139F\u2D80-\u2DDF\uAB00-\uAB2F]+(?:[\s\u1360-\u1368]*[\u1200-\u139F\u2D80-\u2DDF\uAB00-\uAB2F]+)*)")
_ready = False


def register():
    global _ready
    if _ready:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pdfmetrics.registerFont(TTFont("Ethiopic", os.path.join(_HERE, "fonts", "NotoSansEthiopic-400.ttf")))
    pdfmetrics.registerFont(TTFont("Ethiopic-Bold", os.path.join(_HERE, "fonts", "NotoSansEthiopic-600.ttf")))
    _ready = True


def eth(text):
    """Escape text for a Paragraph and switch font for Ethiopic runs."""
    register()
    return _ETH.sub(r'<font name="Ethiopic">\1</font>', escape("" if text is None else str(text)))


def cells(rows, style):
    """Turn every plain string cell into a wrapping Paragraph (handles Ethiopic too)."""
    from reportlab.platypus import Paragraph
    return [[Paragraph(eth(c), style) if isinstance(c, str) else c for c in r] for r in rows]
