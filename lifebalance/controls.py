from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QAbstractSpinBox, QHBoxLayout, QPushButton, QWidget


def stepper(field, title, *, width=104):
    field.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    field.setAlignment(Qt.AlignmentFlag.AlignCenter)
    field.setAccessibleName(title)
    field.setFixedWidth(width)
    controls = QWidget()
    row = QHBoxLayout(controls)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(5)
    for sign, action, name in (("−", field.stepDown, "Уменьшить"), ("+", field.stepUp, "Увеличить")):
        button = QPushButton(sign)
        button.setObjectName("catalogStep")
        button.setAccessibleName(f"{name} · {title}")
        button.setAutoDefault(False)
        button.setAutoRepeat(True)
        button.clicked.connect(action)
        row.addWidget(button)
        if sign == "−":
            row.addWidget(field)
    row.addStretch()
    return controls
