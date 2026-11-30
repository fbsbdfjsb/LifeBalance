from PyQt6.QtCore import QTime, Qt
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                             QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMessageBox, QPushButton, QSlider, QSpinBox, QTabWidget, QTimeEdit, QVBoxLayout, QWidget)

from .catalog import CATALOGS
from .catalog_dialog import CatalogDialog, CatalogPicker
from .health import MEALS, METRICS, nutrition, sleep_minutes
from .storage import START_PAGES


def spin(low, high, value, suffix=""):
    widget = QSpinBox()
    widget.setRange(low, high)
    widget.setValue(value)
    widget.setSuffix(suffix)
    return widget


def clock(value):
    widget = QTimeEdit(QTime.fromString(value, "HH:mm"))
    widget.setDisplayFormat("HH:mm")
    return widget


def minute_label(value):
    return f"{value//60:02d}:{value%60:02d}"


class Form(QDialog):
    def __init__(self, title, parent):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(20, 20, 20, 20)
        self.outer.setSpacing(12)
        self.form = QFormLayout()
        self.form.setSpacing(9)
        self.outer.addLayout(self.form)

    def buttons(self, callback, *, auto_default=True, save_text="Сохранить"):
        box = QDialogButtonBox()
        save = box.addButton(save_text, QDialogButtonBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        for control in (save, cancel):
            control.setAutoDefault(auto_default)
        save.setObjectName("primary")
        box.accepted.connect(callback)
        box.rejected.connect(self.reject)
        self.outer.addWidget(box)


class Settings(Form):
    def __init__(self, data, parent, *, focus=None):
        super().__init__("Настройки и личные цели", parent)
        self.setMinimumWidth(570)
        title = QLabel("Настройки")
        title.setObjectName("section")
        self.outer.insertWidget(0, title)
        tabs = QTabWidget()
        self.outer.addWidget(tabs)
        goals, schedule, view = (QWidget() for _ in range(3))
        goals_form, schedule_form, view_form = (QFormLayout(page) for page in (goals, schedule, view))
        for tab, name in ((goals, "Цели"), (schedule, "Расписание"), (view, "Интерфейс")):
            tabs.addTab(tab, name)
        self.widgets = {}
        for key, label, low, high in (
            ("steps", "Шагов в день", 1, 100000), ("food", "Калорий в день, ккал", 0, 20000),
            ("sleep", "Сна в день, мин", 1, 1439), ("training", "Тренировок в неделю", 1, 21)
        ):
            widget = spin(low, high, data[key])
            if key == "food":
                widget.setSpecialValueText("Без цели")
            self.widgets[key] = widget
            goals_form.addRow(label, widget)
        for key, label in (("walk_time", "Прогулка"), ("training_time", "Тренировка"),
                           ("sleep_time", "Подготовка ко сну")):
            self.widgets[key] = clock(data[key])
            schedule_form.addRow(label, self.widgets[key])
        row = QHBoxLayout()
        self.days = []
        for index, name in enumerate(("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")):
            check = QCheckBox(name)
            check.setChecked(index in data["weekdays"])
            row.addWidget(check)
            self.days.append(check)
        schedule_form.addRow("Дни тренировок", row)
        self.start_page = QComboBox()
        self.start_page.addItems(START_PAGES)
        page = data.get("start_page")
        self.start_page.setCurrentIndex(page if page in range(len(START_PAGES)) else 0)
        view_form.addRow("Экран при запуске", self.start_page)
        self.buttons(self.accept)
        if focus in self.widgets:
            self.widgets[focus].setFocus()
            if isinstance(self.widgets[focus], QSpinBox):
                self.widgets[focus].selectAll()

    def data(self):
        data = {key: widget.value() if isinstance(widget, QSpinBox) else widget.time().toString("HH:mm")
                for key, widget in self.widgets.items()}
        data["weekdays"] = [i for i, check in enumerate(self.days) if check.isChecked()]
        data["start_page"] = self.start_page.currentIndex()
        return data


class CustomFood(Form):
    def __init__(self, save, parent):
        super().__init__("Свой продукт или блюдо", parent)
        self.save = save
        self.name = QLineEdit()
        self.name.setMaxLength(100)
        self.name.setPlaceholderText("Например, домашние сырники")
        self.form.addRow("Название", self.name)
        self.dish = QCheckBox("Готовое блюдо")
        self.form.addRow("Категория", self.dish)
        self.portion = spin(1, 10000, 100, " г")
        self.form.addRow("Размер порции", self.portion)
        self.form.addRow(QLabel("КБЖУ на 100 г"))
        self.values = []
        for text, limit, unit in (("Калории", 900, " ккал"), ("Белки", 100, " г"),
                                  ("Жиры", 100, " г"), ("Углеводы", 100, " г")):
            field = QDoubleSpinBox()
            field.setRange(0, limit)
            field.setDecimals(2)
            field.setSuffix(unit)
            self.form.addRow(text, field)
            self.values.append(field)
        self.buttons(self.submit, save_text="Сохранить в каталог и добавить")
        self.name.setFocus()

    def submit(self):
        category = "Блюда" if self.dish.isChecked() else "Продукты"
        try:
            self.item = self.save(self.name.text(), category, self.portion.value(),
                                  [field.value() for field in self.values])
        except ValueError as error:
            QMessageBox.warning(self, "Проверьте продукт", str(error))
            return
        self.accept()


class Record(Form):
    def __init__(self, kind, parent, existing=None, *, catalog=None, save_custom_food=None, food_entries=()):
        super().__init__(METRICS[kind][0], parent)
        self.kind = kind
        self.catalog = dict(CATALOGS.get(kind, {}) if catalog is None else catalog)
        self.save_custom_food = save_custom_food
        self.items = []
        existing = existing or {}
        if kind == "sleep":
            self.start = clock(minute_label(existing.get("start", 1380)))
            self.end = clock(minute_label(existing.get("end", 420)))
            self.form.addRow("Засыпание", self.start)
            self.form.addRow("Пробуждение", self.end)
            self.duration = QLabel()
            self.form.addRow("Продолжительность", self.duration)
            self.start.timeChanged.connect(self.update_sleep)
            self.end.timeChanged.connect(self.update_sleep)
            self.update_sleep()
        elif kind == "food":
            self.food_form(food_entries)
        elif kind == "training":
            self.name = QLineEdit()
            self.name.setMaxLength(100)
            self.form.addRow("Название", self.name)
            self.value = spin(1, 1440, 45, " мин")
            self.form.addRow("Продолжительность", self.value)
            self.list = QListWidget()
            self.outer.addWidget(self.list)
            self.total = QLabel()
            self.outer.addWidget(self.total)
            row = QHBoxLayout()
            for text, action in (("Открыть каталог", self.add_exercise),
                                 ("Своё упражнение", self.add_custom_exercise),
                                 ("Убрать выбранное", self.remove_item)):
                button = QPushButton(text)
                button.clicked.connect(action)
                row.addWidget(button)
            self.outer.addLayout(row)
            self.update_items()
        elif kind in ("energy", "mood"):
            self.value = QSlider(Qt.Orientation.Horizontal)
            self.value.setRange(1, 10)
            self.value.setValue(existing.get("value", 7))
            label = QLabel(f"{self.value.value()} / 10")
            self.value.valueChanged.connect(lambda value: label.setText(f"{value} / 10"))
            self.form.addRow(label, self.value)
        else:
            self.value = spin(0, 200000, existing.get("value", 0))
            self.form.addRow("Количество", self.value)
        self.buttons(self.submit, auto_default=kind != "food")
        if kind == "food":
            self.picker.search.setFocus()

    def food_form(self, food_entries):
        self.original_meals = {meal: [] for meal in MEALS}
        for entry in food_entries:
            self.original_meals[entry["meal"]].extend(entry["items"])
        self.meal_items = {meal: items.copy() for meal, items in self.original_meals.items()}
        current_meal = food_entries[-1]["meal"] if food_entries else MEALS[0]
        self.items = self.meal_items[current_meal]
        self.resize(900, 470)
        self.form.addRow(QLabel("Приём пищи"))
        options = QHBoxLayout()
        self.meals = QButtonGroup(self)
        for meal in MEALS:
            choice = QPushButton(meal)
            choice.setObjectName("mealChoice")
            choice.setCheckable(True)
            choice.setAutoDefault(False)
            self.meals.addButton(choice)
            options.addWidget(choice, 1)
            choice.setChecked(meal == current_meal)
        self.form.addRow(options)

        columns = QHBoxLayout()
        columns.setSpacing(20)
        self.picker = CatalogPicker("food", self.catalog, self)
        self.picker.prefer_meal(current_meal)
        self.picker.item_chosen.connect(self.append_item)
        self.meals.buttonClicked.connect(lambda choice: self.show_meal(choice.text()))
        ingredients = QVBoxLayout()
        ingredients.addWidget(self.picker, 1)
        if self.save_custom_food is not None:
            custom = QPushButton("+ Свой продукт или блюдо")
            custom.setAutoDefault(False)
            custom.clicked.connect(self.new_food)
            ingredients.addWidget(custom)
        columns.addLayout(ingredients, 6)

        selected = QVBoxLayout()
        selected.addWidget(QLabel("Позиции приёма пищи"))
        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.list.setSpacing(4)
        selected.addWidget(self.list, 1)
        self.total = QLabel()
        self.total.setWordWrap(True)
        selected.addWidget(self.total)
        columns.addLayout(selected, 4)
        self.outer.addLayout(columns, 1)
        self.update_items()

    def show_meal(self, meal):
        self.items = self.meal_items[meal]
        self.picker.prefer_meal(meal)
        self.update_items()

    def new_food(self):
        dialog = CustomFood(self.save_custom_food, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name, data = dialog.item
            self.catalog[name] = data
            self.picker.filter_items()
            self.append_item([name, data[1], data[2]])

    def sleep_times(self):
        return tuple(w.time().hour()*60 + w.time().minute() for w in (self.start, self.end))

    def update_sleep(self):
        try:
            value = sleep_minutes(*self.sleep_times())
            self.duration.setText(f"{value//60} ч {value%60} мин")
        except ValueError:
            self.duration.setText("Укажите разное время")

    def add_exercise(self):
        dialog = CatalogDialog("training", self.catalog, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.append_item(dialog.payload)

    def append_item(self, payload):
        self.items.append(payload)
        self.update_items()
        if self.kind == "food":
            self.list.scrollToBottom()
        else:
            self.list.setCurrentRow(len(self.items) - 1)

    def add_custom_exercise(self):
        name, ok = QInputDialog.getText(self, "Упражнение", "Название упражнения")
        if not ok or not name.strip():
            return
        sets, ok = QInputDialog.getInt(self, "Подходы", "Количество подходов", 3, 1, 100)
        if not ok:
            return
        reps, ok = QInputDialog.getInt(self, "Повторения", "Повторений в подходе", 12, 1, 500)
        if ok:
            self.items.append([name.strip()[:100], sets, reps])
            self.update_items()

    def remove_item(self):
        if self.list.currentRow() >= 0:
            self.items.pop(self.list.currentRow())
            self.update_items()

    def remove_food_item(self, index):
        self.items.pop(index)
        self.update_items()

    def food_row(self, index, name, grams):
        item = QListWidgetItem()
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(6, 2, 4, 2)
        title = QLabel(f"{name} · {grams} г")
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        row.addWidget(title, 1)
        remove = QPushButton("−")
        remove.setObjectName("removeFood")
        remove.setFixedWidth(32)
        remove.setAutoDefault(False)
        remove.setAccessibleName(f"Убрать {name}")
        remove.setToolTip(f"Убрать {name}")
        remove.clicked.connect(lambda checked: self.remove_food_item(index))
        row.addWidget(remove)
        item.setSizeHint(widget.sizeHint())
        self.list.addItem(item)
        self.list.setItemWidget(item, widget)

    def update_items(self):
        self.list.clear()
        if self.kind == "food":
            for index, (name, grams, *_) in enumerate(self.items):
                self.food_row(index, name, grams)
            if not self.items:
                self.list.addItem("Пока ничего не записано")
            k, p, f, c = nutrition(self.items)
            self.total.setText(f"{k:.0f} ккал · Б {p:.1f} г · Ж {f:.1f} г · У {c:.1f} г")
        else:
            self.list.addItems([f"{name} · {sets} × {reps}" for name, sets, reps in self.items])
            self.total.setText(f"Упражнений: {len(self.items)}")

    def submit(self):
        try:
            if self.kind == "sleep":
                start, end = self.sleep_times()
                self.payload = dict(start=start, end=end, value=sleep_minutes(start, end))
            elif self.kind == "food":
                self.payload = {meal: items for meal, items in self.meal_items.items()
                                if items != self.original_meals[meal]}
            elif self.kind == "training":
                if not self.items:
                    raise ValueError("Добавьте хотя бы одно упражнение.")
                if not self.name.text().strip():
                    raise ValueError("Введите название тренировки.")
                self.payload = dict(name=self.name.text().strip(), value=self.value.value(), exercises=self.items)
            else:
                self.payload = {"value": self.value.value()}
        except ValueError as error:
            QMessageBox.warning(self, "Проверьте запись", str(error))
            return
        self.accept()
