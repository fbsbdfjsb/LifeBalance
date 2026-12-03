from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap


COLORS = {
    "sleep": ("#F1EDFB", "#6D4CAA"),
    "food": ("#FFF3DE", "#966018"),
    "water": ("#E4F3FA", "#277493"),
    "training": ("#E6F5ED", "#16865B"),
    "steps": ("#E6F5ED", "#16865B"),
    "energy": ("#FFF3DE", "#966018"),
    "mood": ("#FBEAF1", "#A2446A"),
}


def diary_icon(kind):
    image = QPixmap(34, 34)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    background, accent = COLORS[kind]
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(background))
    painter.drawRoundedRect(QRectF(0, 0, 34, 34), 10, 10)
    painter.translate(7, 7)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(QColor(accent), 1.65)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    if kind == "sleep":
        moon = QPainterPath(QPointF(12, 2.5))
        moon.cubicTo(3, 1, 0, 12, 6.5, 16.5)
        moon.cubicTo(10.5, 19.5, 16, 17.5, 18, 13)
        moon.cubicTo(11, 16, 7, 8, 12, 2.5)
        painter.drawPath(moon)
    elif kind == "water":
        drop = QPainterPath(QPointF(10, 2))
        drop.cubicTo(8, 6, 4, 9, 4, 12)
        drop.cubicTo(4, 20, 16, 20, 16, 12)
        drop.cubicTo(16, 9, 12, 6, 10, 2)
        painter.drawPath(drop)
    elif kind == "food":
        painter.drawLine(5, 10, 5, 18)
        painter.drawLine(5, 2, 5, 8)
        for x in (2, 8):
            painter.drawLine(x, 2, x, 7)
        painter.drawArc(2, 4, 6, 6, 180 * 16, 180 * 16)
        painter.drawLine(16, 2, 16, 18)
        knife = QPainterPath(QPointF(16, 2))
        knife.quadTo(12, 5, 12, 11)
        knife.lineTo(16, 11)
        painter.drawPath(knife)
    elif kind == "training":
        painter.drawLine(6, 10, 14, 10)
        for x in (3, 14):
            painter.drawRoundedRect(QRectF(x, 4.5, 3, 11), 1.25, 1.25)
        painter.drawLine(1, 8, 1, 12)
        painter.drawLine(19, 8, 19, 12)
    elif kind == "steps":
        painter.drawEllipse(QRectF(4, 2.5, 4.5, 7))
        painter.drawEllipse(QRectF(11.5, 7, 4.5, 7))
        painter.drawLine(6, 12, 6, 14)
        painter.drawLine(14, 16, 14, 18)
    elif kind == "energy":
        ray = QPainterPath(QPointF(11, 2))
        for x, y in ((4, 11), (9, 11), (9, 18), (16, 9), (11, 9), (11, 2)):
            ray.lineTo(x, y)
        painter.drawPath(ray)
    else:
        painter.drawEllipse(QRectF(2, 2, 16, 16))
        painter.drawPoint(7, 8)
        painter.drawPoint(13, 8)
        painter.drawArc(6, 8, 8, 6, 195 * 16, 150 * 16)
    painter.end()
    return image
