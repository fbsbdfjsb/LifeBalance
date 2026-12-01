from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QPushButton, QSpinBox, QTabBar, QVBoxLayout, QWidget)

from .catalog import FOOD_ALIASES, searchable
from .exercise_art import illustration
from .health import nutrition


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
        self.matches = QListWidget()
        if food:
            self.matches.setMinimumHeight(190)
        body.addWidget(self.matches, 1)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        body.addWidget(self.info)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(self.picture)
        form = QFormLayout()
        self.amount = QSpinBox()
        self.amount.setRange(1, 10000 if food else 100)
        self.amount.valueChanged.connect(self.update_info)
        form.addRow("Порция, г" if food else "Подходы", self.amount)
        if not food:
            self.reps = QSpinBox()
            self.reps.setRange(1, 500)
            form.addRow("Повторения", self.reps)
        body.addLayout(form)
        controls = QHBoxLayout()
        controls.addStretch()
        self.add_button = QPushButton("Добавить")
        self.add_button.setObjectName("primary")
        self.add_button.setAutoDefault(False)
        self.add_button.clicked.connect(self.submit)
        controls.addWidget(self.add_button)
        body.addLayout(controls)
        self.search.textChanged.connect(self.filter_items)
        self.category.currentChanged.connect(self.filter_items)
        self.matches.currentItemChanged.connect(self.select_item)
        self.matches.itemDoubleClicked.connect(self.submit)
        self.filter_items()

    def prefer_meal(self, meal):
        self.preferred_meal = meal
        self.filter_items()

    def filter_items(self):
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
        self.amount.setEnabled(item is not None)
        if self.kind == "training":
            self.reps.setEnabled(item is not None)
        if item is not None:
            data = self.items[self.selection]
            self.amount.setValue(data[1])
            if self.kind == "training":
                self.reps.setValue(data[2])
                self.picture.setPixmap(illustration(data[3]))
                self.picture.setAccessibleName("Схема упражнения: " + self.selection)
        self.picture.setVisible(item is not None and self.kind == "training")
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
        self.resize(640, 505)
        body = QVBoxLayout(self)
        picker = CatalogPicker(kind, items, self)
        picker.item_chosen.connect(self.choose)
        body.addWidget(picker, 1)
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(self.reject)
        body.addWidget(cancel, alignment=Qt.AlignmentFlag.AlignRight)
        picker.search.setFocus()

    def choose(self, payload):
        self.payload = payload
        self.accept()
