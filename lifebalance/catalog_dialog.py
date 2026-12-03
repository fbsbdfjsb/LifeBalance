from html import escape

from PyQt6.QtCore import QBuffer, QIODevice, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QPushButton, QSpinBox, QTabBar, QVBoxLayout, QWidget)

from .catalog import FOOD_ALIASES, searchable
from .controls import stepper
from .exercise_art import illustration
from .health import nutrition


class CatalogHeader(QFrame):
    def mousePressEvent(self, event):
        handle = self.window().windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and handle and handle.startSystemMove():
            event.accept()
            return
        super().mousePressEvent(event)


POSE_CAPTIONS = ("Старт", "Крайняя точка")


class ExerciseResults(QListWidget):
    def __init__(self, exercises):
        super().__init__()
        self.exercises = exercises
        self.setObjectName("catalogMatches")
        self.setIconSize(QSize(98, 30))
        self.previews = {}

    def search(self, query):
        self.clear()
        terms = searchable(query).split()
        for name in sorted(self.exercises, key=searchable):
            group, _, _, key = self.exercises[name]
            if all(term in searchable(f"{name} {group}") for term in terms):
                self.add_exercise(name, key)
        self.setCurrentRow(0)

    def add_exercise(self, name, key):
        if key not in self.previews:
            first = illustration(key, initial=True)
            last = illustration(key)
            pair = QPixmap(first.width() * 2 + 8, first.height())
            pair.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pair)
            painter.drawPixmap(0, 0, first)
            painter.drawPixmap(first.width() + 8, 0, last)
            painter.end()
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            pair.save(buffer, "PNG")
            self.previews[key] = QIcon(pair), bytes(buffer.data().toBase64()).decode("ascii")
        icon, encoded = self.previews[key]
        item = QListWidgetItem(icon, name)
        item.setData(Qt.ItemDataRole.UserRole, name)
        first, second = POSE_CAPTIONS
        item.setToolTip(
            f'<b>{escape(name)}</b>'
            '<table width="448" cellspacing="0" cellpadding="0">'
            f'<tr><td colspan="2"><img src="data:image/png;base64,{encoded}"></td></tr>'
            f'<tr><td width="224" align="center">{first}</td>'
            f'<td width="224" align="center">{second}</td></tr></table>'
        )
        self.addItem(item)


class CatalogPicker(QWidget):
    item_chosen = pyqtSignal(list)

    def __init__(self, kind, items, parent):
        super().__init__(parent)
        self.kind = kind
        self.items = items
        self.selection = None
        food = kind == "food"
        self.preferred_meal = None
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по названию")
        self.search.setClearButtonEnabled(True)
        body.addWidget(self.search)
        self.category = QTabBar()
        categories = ("Всё", "Готовые приёмы", "Блюда", "Продукты") if food else ("Всё",)
        for category in categories:
            self.category.addTab(category)
        self.category.setExpanding(False)
        if food:
            body.addWidget(self.category)
        else:
            self.category.hide()
        self.matches = QListWidget() if food else ExerciseResults(items)
        self.matches.setObjectName("catalogMatches")
        if food:
            self.matches.setMinimumHeight(190)
        body.addWidget(self.matches, 1)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.info.setObjectName("catalogMuscles" if not food else "catalogNutrition")
        body.addWidget(self.info, alignment=Qt.AlignmentFlag.AlignLeft if not food else Qt.AlignmentFlag(0))
        self.poses = QWidget()
        pose_row = QHBoxLayout(self.poses)
        pose_row.setContentsMargins(0, 0, 0, 0)
        pose_row.addStretch()
        self.pictures = []
        if not food:
            for caption in POSE_CAPTIONS:
                pose = QVBoxLayout()
                picture = QLabel()
                picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
                pose.addWidget(picture)
                label = QLabel(caption)
                label.setObjectName("catalogPoseCaption")
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                pose.addWidget(label)
                pose_row.addLayout(pose)
                self.pictures.append((picture, caption))
        pose_row.addStretch()
        self.poses.setVisible(not food)
        body.addWidget(self.poses)
        form = QFormLayout()
        self.amount = QSpinBox()
        self.amount.setRange(1, 10000 if food else 100)
        self.amount.valueChanged.connect(self.update_info)
        if food:
            form.addRow("Порция, г", stepper(self.amount, "Порция, г"))
        else:
            form.addRow("Подходы", stepper(self.amount, "Подходы", width=68))
        if not food:
            self.reps = QSpinBox()
            self.reps.setRange(1, 500)
            form.addRow("Повторения", stepper(self.reps, "Повторения", width=68))
        body.addLayout(form)
        self.actions = QHBoxLayout()
        self.actions.addStretch()
        self.add_button = QPushButton("Добавить")
        self.add_button.setObjectName("primary")
        self.add_button.setAutoDefault(False)
        self.add_button.clicked.connect(self.submit)
        self.actions.addWidget(self.add_button)
        body.addLayout(self.actions)
        self.search.textChanged.connect(self.filter_items)
        self.category.currentChanged.connect(self.filter_items)
        self.matches.currentItemChanged.connect(self.select_item)
        self.matches.itemDoubleClicked.connect(self.submit)
        self.filter_items()

    def prefer_meal(self, meal):
        self.preferred_meal = meal
        self.filter_items()

    def filter_items(self):
        if self.kind == "training":
            self.matches.search(self.search.text())
            if not self.matches.count():
                self.select_item(None)
            return
        terms = searchable(self.search.text()).split()
        category = self.category.tabText(self.category.currentIndex())
        self.matches.clear()
        ordered = sorted(self.items, key=lambda name: (
            not (self.preferred_meal and name.startswith(self.preferred_meal + " · ")),
            self.items[name][0] == "Продукты", searchable(name)))
        for name in ordered:
            data = self.items[name]
            search_text = searchable(f"{name} {data[0]} {FOOD_ALIASES.get(name, '')}")
            if category not in ("Всё", data[0]) or not all(term in search_text for term in terms):
                continue
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.matches.addItem(item)
        self.matches.setCurrentRow(0)
        if not self.matches.count():
            self.select_item(None)

    def select_item(self, item, _previous=None):
        self.selection = item.data(Qt.ItemDataRole.UserRole) if item else None
        self.add_button.setEnabled(item is not None)
        if self.kind == "training":
            for field in (self.amount, self.reps):
                field.parentWidget().setEnabled(item is not None)
        else:
            self.amount.parentWidget().setEnabled(item is not None)
        if item is not None:
            data = self.items[self.selection]
            self.amount.setValue(data[1])
            if self.kind == "training":
                self.reps.setValue(data[2])
                for index, (picture, caption) in enumerate(self.pictures):
                    picture.setPixmap(illustration(data[3], initial=index == 0))
                    picture.setAccessibleName(f"{self.selection} · {caption}")
        self.poses.setVisible(item is not None and self.kind == "training")
        self.update_info()

    def update_info(self):
        if not self.selection:
            self.info.setText("Ничего не найдено.")
        elif self.kind == "food":
            k, p, f, c = nutrition([self.food_portion()])
            self.info.setText(f"≈ {k:.0f} ккал · Б {p:.1f} г · Ж {f:.1f} г · У {c:.1f} г")
        else:
            self.info.setText(self.items[self.selection][0])

    def food_portion(self):
        _, _, *values = self.items[self.selection]
        return [self.selection, self.amount.value(), *values]

    def submit(self):
        if self.selection is None:
            return
        payload = (self.food_portion() if self.kind == "food" else
                   [self.selection, self.amount.value(), self.reps.value()])
        self.item_chosen.emit(payload)


class CatalogDialog(QDialog):
    def __init__(self, kind, items, parent):
        super().__init__(parent)
        self.setWindowTitle("Каталог упражнений")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setObjectName("exerciseCatalog")
        self.resize(640, 522)
        body = QVBoxLayout(self)
        body.setContentsMargins(16, 16, 16, 16)
        body.setSpacing(12)
        header = CatalogHeader()
        header.setObjectName("catalogHeader")
        top = QHBoxLayout(header)
        top.setContentsMargins(16, 9, 10, 9)
        title = QLabel(self.windowTitle())
        title.setObjectName("catalogTitle")
        top.addWidget(title, 1)
        close = QPushButton("×")
        close.setObjectName("catalogClose")
        close.setAccessibleName("Закрыть каталог")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        top.addWidget(close)
        body.addWidget(header)
        picker = CatalogPicker(kind, items, self)
        picker.item_chosen.connect(self.choose)
        body.addWidget(picker, 1)
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        cancel.setAutoDefault(False)
        picker.actions.insertWidget(1, cancel)
        picker.search.setFocus()

    def choose(self, payload):
        self.payload = payload
        self.accept()
