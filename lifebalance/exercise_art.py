from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen, QPixmap


# Each illustration is a side view with torso, arm and leg traced separately.
POSES = {
    "squat": ((110, 27), ((105, 45), (85, 77)), ((105, 45), (132, 51), (151, 50)),
              ((85, 77), (118, 78), (110, 115), (127, 115))),
    "lunge": ((105, 26), ((105, 44), (105, 76)), ((105, 44), (97, 65), (111, 76)),
              ((105, 76), (135, 78), (135, 115), (152, 115)),
              ((105, 76), (87, 109), (57, 105), (52, 115))),
    "bridge": ((56, 106), ((71, 106), (121, 78)), ((71, 106), (103, 114), (122, 114)),
               ((121, 78), (146, 75), (154, 115), (169, 115))),
    "calf": ((112, 25), ((112, 43), (112, 76)), ((112, 43), (108, 62), (113, 78)),
             ((112, 76), (112, 94), (113, 106), (127, 115))),
    "pushup": ((151, 68), ((135, 75), (101, 83)), ((135, 75), (116, 95), (139, 115)),
               ((101, 83), (74, 96), (54, 109), (54, 115))),
    "pullup": ((110, 34), ((110, 51), (110, 81)), ((110, 51), (89, 56), (82, 32), (82, 22)),
               ((110, 81), (115, 100), (108, 112)), ((110, 51), (130, 56), (138, 22))),
    "bench": ((62, 79), ((80, 82), (119, 83)), ((80, 82), (84, 60), (85, 36)),
              ((119, 83), (139, 87), (145, 115), (160, 115))),
    "press": ((110, 43), ((110, 59), (110, 83)), ((110, 59), (130, 49), (132, 24)),
              ((110, 83), (110, 99), (108, 115), (125, 115)),
              ((110, 59), (90, 49), (88, 24))),
    "row": ((144, 43), ((125, 48), (89, 74)), ((125, 48), (101, 44), (107, 69)),
            ((89, 74), (102, 91), (99, 115), (116, 115))),
    "curl": ((106, 26), ((106, 44), (106, 76)), ((106, 44), (107, 69), (129, 52)),
             ((106, 76), (107, 94), (107, 115), (125, 115))),
    "crunch": ((68, 77), ((76, 94), (109, 108)), ((76, 94), (85, 72), (74, 69)),
               ((109, 108), (141, 79), (151, 115), (166, 115))),
    "deadlift": ((147, 53), ((129, 57), (88, 76)), ((129, 57), (131, 76), (132, 94)),
                 ((88, 76), (98, 95), (96, 115), (114, 115))),
}
EQUIPMENT = {
    "pullup": (((60, 21), (159, 21)),),
    "bench": (((54, 91), (127, 91)), ((65, 91), (65, 115)), ((116, 91), (116, 115)), ((74, 35), (95, 35))),
    "press": (((78, 22), (98, 22)), ((122, 22), (142, 22))),
    "row": (((98, 70), (116, 70)),), "curl": (((121, 52), (137, 52)),),
    "deadlift": (((123, 94), (141, 94)),),
}


def illustration(key):
    result = QPixmap(220, 128)
    result.fill(QColor("#EAF5EF"))
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#BCD6C7"), 2))
    painter.drawLine(35, 118, 185, 118)
    painter.setPen(QPen(QColor("#526273"), 5, cap=Qt.PenCapStyle.RoundCap))
    for start, end in EQUIPMENT.get(key, ()):
        painter.drawLine(QPointF(*start), QPointF(*end))
    head, *segments = POSES[key]
    painter.setPen(QPen(QColor("#187552"), 6, cap=Qt.PenCapStyle.RoundCap))
    for segment in segments:
        for start, end in zip(segment, segment[1:]):
            painter.drawLine(QPointF(*start), QPointF(*end))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#187552"))
    painter.drawEllipse(QPointF(*head), 10, 10)
    painter.end()
    return result
