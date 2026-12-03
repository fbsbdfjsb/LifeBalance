from PyQt6.QtCore import QPointF, QRectF, QRegularExpression, QTime, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegularExpressionValidator
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                             QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QMessageBox, QPushButton, QSlider, QSpinBox, QTabWidget, QTimeEdit, QVBoxLayout, QWidget)

from .catalog import CATALOGS
from .catalog_dialog import CatalogDialog, CatalogPicker, ExerciseResults
from .controls import stepper
from .diary_icons import diary_icon
from .health import MEALS, METRICS, nutrition, sleep_minutes
from .nutrition_plan import (ACTIVITY_LEVELS, MACRO_LABELS, MAX_AGE, MIN_AGE, WEIGHT_GOALS,
                             build_plan, saved_macro_targets)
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
    widget.setCurrentSection(QTimeEdit.Section.MinuteSection)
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


class BalanceArt(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(168, 106)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#326B59"))
        painter.drawEllipse(QRectF(70, 7, 91, 91))
        painter.setBrush(QColor("#D7ED9B"))
        painter.drawEllipse(QRectF(104, 22, 23, 23))
        for points, color in (
            ([(2, 82), (40, 49), (69, 86), (113, 62), (163, 84)], "#9FD9BB"),
            ([(28, 96), (64, 78), (90, 100), (126, 63), (168, 37)], "#E5F4DD"),
        ):
            path = QPainterPath(QPointF(*points[0]))
            path.cubicTo(*(coordinate for point in points[1:4] for coordinate in point))
            path.quadTo(141, 60, *points[4])
            pen = QPen(QColor(color), 3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawPath(path)


def preference_label(text, role):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setObjectName(role)
    return label


def preference_hero(title, description):
    hero = QFrame()
    hero.setObjectName("preferencesHero")
    row = QHBoxLayout(hero)
    row.setContentsMargins(22, 12, 17, 12)
    copy = QVBoxLayout()
    copy.setSpacing(5)
    copy.addStretch()
    copy.addWidget(preference_label(title, "preferencesTitle"))
    copy.addWidget(preference_label(description, "preferencesIntro"))
    copy.addStretch()
    row.addLayout(copy, 1)
    row.addWidget(BalanceArt())
    return hero


class NutritionPlan(Form):
    def __init__(self, parent, *, onboarding=False, goal=None):
        super().__init__("Дневная цель по КБЖУ", parent)
        self.setObjectName("preferences")
        self.setMinimumWidth(570)
        self.outer.insertWidget(0, preference_hero(
            "План питания", "Рассчитайте дневные калории и БЖУ под свой уровень активности и цель."))
        self.age, self.height, self.weight = (QLineEdit() for _ in range(3))
        for field, example, pattern in (
            (self.age, "Например, 21", r"[0-9]{1,3}"),
            (self.height, "Например, 170", r"[0-9]{1,3}"),
            (self.weight, "Например, 62,5", r"[0-9]{1,3}(?:[.,][0-9])?"),
        ):
            field.setPlaceholderText(example)
            field.setValidator(QRegularExpressionValidator(QRegularExpression(pattern), field))
        self.sex = QComboBox()
        self.sex.addItem("Выберите вариант")
        self.sex.addItem("Женский", -161)
        self.sex.addItem("Мужской", 5)
        self.activity = QComboBox()
        self.activity.addItem("Выберите уровень")
        for caption, factor, _ in ACTIVITY_LEVELS:
            self.activity.addItem(caption, factor)
        self.goal = QComboBox()
        for key, (caption, _) in WEIGHT_GOALS.items():
            self.goal.addItem(caption, key)
        if goal in WEIGHT_GOALS:
            self.goal.setCurrentIndex(self.goal.findData(goal))
        for field in (self.age, self.height, self.weight):
            field.textChanged.connect(self.update_preview)
        for field in (self.sex, self.activity, self.goal):
            field.currentIndexChanged.connect(self.update_preview)
        for title, field in (("Возраст, лет", self.age), ("Рост, см", self.height), ("Вес, кг", self.weight),
                             ("Пол", self.sex), ("Обычная активность", self.activity),
                             ("Цель", self.goal)):
            self.form.addRow(title, field)
        self.preview = preference_label("", "goalTitle")
        self.outer.addWidget(self.preview)
        self.explanation = preference_label("", "goalDetail")
        self.outer.addWidget(self.explanation)
        self.outer.addWidget(preference_label(
            f"Для взрослых {MIN_AGE}–{MAX_AGE} лет. При беременности и грудном вскармливании "
            "пропустите расчёт. В настройках сохранятся цели по КБЖУ, а исходные значения останутся в этой форме.",
            "goalDetail"))
        controls = QDialogButtonBox()
        self.apply_plan = controls.addButton("Использовать план", QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_plan.setObjectName("primary")
        controls.addButton("Пропустить" if onboarding else "Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        controls.accepted.connect(self.accept)
        controls.rejected.connect(self.reject)
        self.outer.addWidget(controls)
        self.update_preview()
        self.age.setFocus()

    def update_preview(self):
        self.plan = None
        self.explanation.hide()
        complete = all(field.hasAcceptableInput() for field in (self.age, self.height, self.weight))
        if not complete or self.sex.currentData() is None or self.activity.currentData() is None:
            message = "Заполните все поля, чтобы увидеть расчёт."
        else:
            try:
                age = int(self.age.text())
                height = int(self.height.text())
                weight = float(self.weight.text().replace(",", "."))
                plan = build_plan(age, height, weight, self.sex.currentData(),
                                  self.activity.currentData(), self.goal.currentData())
            except ValueError as error:
                message = str(error)
            else:
                self.plan = plan
                calories = plan["calories"]
                maintenance = plan["maintenance_calories"]
                macros = "  ·  ".join(f"{name} {amount} г" for name, amount in zip(MACRO_LABELS, plan["grams"]))
                message = f"Около {calories} ккал в день\n{macros}"
                energy = f"Для поддержания веса · около {maintenance} ккал"
                if calories != maintenance:
                    energy += f", поправка под цель {calories - maintenance:+} ккал"
                protein = str(plan["protein_per_kg"]).replace(".", ",")
                self.explanation.setText(f"{energy}. Ориентир по белку · от {protein} г/кг.")
                self.explanation.show()
        self.preview.setText(message)
        self.apply_plan.setEnabled(self.plan is not None)


class Settings(Form):
    def __init__(self, data, parent, *, focus=None, onboarding=False):
        super().__init__("Выбор целей" if onboarding else "Настройки LifeBalance", parent)
        self.setObjectName("preferences")
        self.setMinimumWidth(670)
        self.outer.setContentsMargins(18, 18, 18, 18)
        self.outer.setSpacing(14)
        self.outer.insertWidget(0, preference_hero(
            "Выберите свои цели" if onboarding else "Ваш ритм",
            "Задайте ориентиры для дневника. Их можно менять в настройках."
            if onboarding else "Управляйте целями, расписанием и стартовым экраном.",
        ))
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        self.outer.addWidget(tabs)
        goals, schedule, view = (QWidget(tabs) for _ in range(3))
        goals_grid = QGridLayout(goals)
        goals_grid.setContentsMargins(0, 10, 0, 0)
        goals_grid.setSpacing(10)
        schedule_form, view_form = (QFormLayout(page) for page in (schedule, view))
        for form in (schedule_form, view_form):
            form.setContentsMargins(12, 16, 12, 12)
            form.setSpacing(14)
        tabs.addTab(goals, "Личные цели")
        tabs.addTab(schedule, "Расписание")
        tabs.addTab(view, "Интерфейс")
        tabs.setTabVisible(2, not onboarding)
        self.widgets = {}
        self.nutrition_plan = data.get("macro_targets")
        for index, (key, title, detail, low, high, unit, options) in enumerate((
            ("steps", "Активность", "Цель по шагам на день", 1, 100000, " шагов",
             ((4000, "4 000"), (6000, "6 000"), (8000, "8 000"))),
            ("sleep", "Сон", "Цель по длительности сна", 1, 1439, " мин",
             ((420, "7 ч"), (450, "7,5 ч"), (480, "8 ч"))),
            ("training", "Тренировки", "Количество в неделю", 1, 21, "",
             ((2, "2"), (3, "3"), (4, "4"))),
            ("food", "Питание", "Дневная цель по калориям", 0, 20000, " ккал",
             ((0, "Без цели"),)),
        )):
            field = spin(low, high, data[key], unit)
            field.setAccessibleName(title)
            field.setGroupSeparatorShown(True)
            if key == "food":
                field.setSpecialValueText("Без цели")
            self.widgets[key] = field
            card = self.goal_card(key, title, detail, field, options)
            goals_grid.addWidget(card, index // 2, index % 2)
            if key == "food":
                calculate = QPushButton("Рассчитать КБЖУ")
                calculate.setAutoDefault(False)
                calculate.setObjectName("diaryAccent")
                calculate.clicked.connect(self.calculate_nutrition)
                card.layout().addWidget(calculate)
                self.macro_summary = preference_label("", "goalDetail")
                card.layout().addWidget(self.macro_summary)
                field.valueChanged.connect(self.update_macro_summary)
                self.update_macro_summary()
        for key, label in (("walk_time", "Прогулка"), ("training_time", "Тренировка"),
                           ("sleep_time", "Подготовка ко сну")):
            field = clock(data[key])
            self.widgets[key] = field
            schedule_form.addRow(label, stepper(field, label))
        row = QHBoxLayout()
        self.days = []
        for index, name in enumerate(("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")):
            check = QPushButton(name)
            check.setObjectName("weekDay")
            check.setCheckable(True)
            check.setAutoDefault(False)
            check.setChecked(index in data["weekdays"])
            row.addWidget(check)
            self.days.append(check)
        schedule_form.addRow("Дни тренировок", row)
        self.start_page = QComboBox(view)
        self.start_page.addItems(START_PAGES)
        page = data.get("start_page")
        self.start_page.setCurrentIndex(page if page in range(len(START_PAGES)) else 0)
        view_form.addRow("Экран при запуске", self.start_page)
        self.buttons(self.accept, save_text="Создать профиль" if onboarding else "Сохранить настройки")
        if focus in self.widgets:
            widget = self.widgets[focus]
            tabs.setCurrentWidget(goals if isinstance(widget, QSpinBox) else schedule)
            widget.setFocus()
            if isinstance(widget, QSpinBox):
                widget.selectAll()

    @staticmethod
    def goal_card(key, title, detail, field, options):
        card = QFrame()
        card.setObjectName("goalTile")
        card.setProperty("metric", key)
        box = QVBoxLayout(card)
        box.setContentsMargins(13, 11, 13, 11)
        box.setSpacing(7)
        heading = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(diary_icon(key))
        heading.addWidget(icon)
        captions = QVBoxLayout()
        captions.setSpacing(1)
        captions.addWidget(preference_label(title, "goalTitle"))
        captions.addWidget(preference_label(detail, "goalDetail"))
        heading.addLayout(captions, 1)
        box.addLayout(heading)
        box.addWidget(stepper(field, title))
        presets = QHBoxLayout()
        presets.setSpacing(5)
        for value, caption in options:
            button = QPushButton(caption)
            button.setObjectName("goalPreset")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setChecked(field.value() == value)
            button.clicked.connect(lambda _, preset=value: field.setValue(preset))
            button.clicked.connect(lambda _, control=button, preset=value: control.setChecked(field.value() == preset))
            field.valueChanged.connect(lambda current, control=button, preset=value: control.setChecked(current == preset))
            presets.addWidget(button, 1)
        box.addLayout(presets)
        return card

    def calculate_nutrition(self):
        goal = self.nutrition_plan.get("goal") if isinstance(self.nutrition_plan, dict) else None
        dialog = NutritionPlan(self, goal=goal)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.nutrition_plan = dialog.plan
            self.widgets["food"].setValue(dialog.plan["calories"])
            self.update_macro_summary()

    def update_macro_summary(self):
        calories = self.widgets["food"].value()
        grams = saved_macro_targets({"food": calories, "macro_targets": self.nutrition_plan})
        self.macro_summary.setVisible(bool(calories and self.nutrition_plan))
        if grams:
            goal = self.nutrition_plan.get("goal")
            title = WEIGHT_GOALS[goal][0] if goal in WEIGHT_GOALS else "Цели на день"
            amounts = " · ".join(f"{name} {amount} г" for name, amount in zip(MACRO_LABELS, grams))
            self.macro_summary.setText(f"{title}\n{amounts}")
        else:
            self.macro_summary.setText("Рассчитайте БЖУ заново для этой цели.")

    def data(self):
        data = {key: widget.value() if isinstance(widget, QSpinBox) else widget.time().toString("HH:mm")
                for key, widget in self.widgets.items()}
        data["weekdays"] = [i for i, check in enumerate(self.days) if check.isChecked()]
        data["start_page"] = self.start_page.currentIndex()
        data["macro_targets"] = self.nutrition_plan if data["food"] else None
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
        self.form.addRow("Размер порции", stepper(self.portion, "Размер порции"))
        self.form.addRow(QLabel("КБЖУ на 100 г"))
        self.values = []
        for text, limit, unit in (("Калории", 900, " ккал"), ("Белки", 100, " г"),
                                  ("Жиры", 100, " г"), ("Углеводы", 100, " г")):
            field = QDoubleSpinBox()
            field.setRange(0, limit)
            field.setDecimals(2)
            field.setSuffix(unit)
            self.form.addRow(text, stepper(field, text))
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
            self.form.addRow("Засыпание", stepper(self.start, "Засыпание"))
            self.form.addRow("Пробуждение", stepper(self.end, "Пробуждение"))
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
            self.name.setPlaceholderText("Например, тренировка на ноги")
            self.form.addRow("Название", self.name)
            self.value = spin(1, 1440, 45, " мин")
            self.form.addRow("Продолжительность", stepper(self.value, "Продолжительность"))
            self.resize(850, 500)
            training_columns = QHBoxLayout()
            search_column = QVBoxLayout()
            search_column.addWidget(QLabel("Каталог упражнений"))
            search = QLineEdit()
            search.setPlaceholderText("Найти упражнение")
            search.setAccessibleName("Поиск упражнения")
            search.setClearButtonEnabled(True)
            search_column.addWidget(search)
            self.exercise_results = ExerciseResults(self.catalog)
            self.exercise_results.search("")
            search.textChanged.connect(self.exercise_results.search)
            search_column.addWidget(self.exercise_results, 1)
            quick_add = QPushButton("Добавить из списка")
            quick_add.setAutoDefault(False)
            quick_add.clicked.connect(self.add_suggested_exercise)
            self.exercise_results.itemDoubleClicked.connect(self.add_suggested_exercise)
            self.exercise_results.currentItemChanged.connect(lambda item: quick_add.setEnabled(item is not None))
            quick_add.setEnabled(self.exercise_results.currentItem() is not None)
            search_column.addWidget(quick_add)
            training_columns.addLayout(search_column, 1)

            chosen_column = QVBoxLayout()
            chosen_column.addWidget(QLabel("В тренировке"))
            self.list = QListWidget()
            chosen_column.addWidget(self.list, 1)
            self.total = QLabel()
            chosen_column.addWidget(self.total)
            training_columns.addLayout(chosen_column, 1)
            self.outer.addLayout(training_columns, 1)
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
        elif kind == "water":
            self.value = spin(1, 10000, 250, " мл")
            self.form.addRow("Сколько выпили", stepper(self.value, "Сколько выпили"))
            portions = QHBoxLayout()
            for ml in (150, 250, 500):
                preset = QPushButton(f"{ml} мл")
                preset.setAutoDefault(False)
                preset.clicked.connect(lambda checked, amount=ml: self.value.setValue(amount))
                portions.addWidget(preset)
            self.form.addRow("", portions)
        else:
            self.value = spin(0, 200000, existing.get("value", 0))
            self.form.addRow("Шагов за день", stepper(self.value, "Шагов за день"))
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
        self.resize(900, 590)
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

    def add_suggested_exercise(self):
        current = self.exercise_results.currentItem()
        if current is not None:
            name = current.text()
            _, sets, reps, _ = self.catalog[name]
            self.append_item([name, sets, reps])

    def add_custom_exercise(self):
        editor = Form("Своё упражнение", self)
        name = QLineEdit()
        name.setMaxLength(100)
        name.setPlaceholderText("Название упражнения")
        sets = spin(1, 100, 3)
        reps = spin(1, 500, 12)
        editor.form.addRow("Название", name)
        editor.form.addRow("Подходы", stepper(sets, "Подходы"))
        editor.form.addRow("Повторения", stepper(reps, "Повторения"))

        def submit():
            if name.text().strip():
                editor.accept()
            else:
                QMessageBox.warning(editor, "Упражнение", "Введите название упражнения.")

        editor.buttons(submit, save_text="Добавить")
        if editor.exec() == QDialog.DialogCode.Accepted:
            self.append_item([name.text().strip(), sets.value(), reps.value()])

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
        title = QLabel(name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        row.addWidget(title, 1)
        portion = spin(1, 10000, grams, " г")
        portion.setAccessibleName(f"Порция · {name}")
        portion.valueChanged.connect(lambda value: self.change_portion(index, value))
        row.addWidget(stepper(portion, f"Порция · {name}"))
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

    def change_portion(self, index, grams):
        name, _, *values = self.items[index]
        self.items[index] = [name, grams, *values]
        self.update_food_total()

    def update_food_total(self):
        k, p, f, c = nutrition(self.items)
        self.total.setText(f"{k:.0f} ккал · Б {p:.1f} г · Ж {f:.1f} г · У {c:.1f} г")

    def reject(self):
        if self.kind == "food" and self.meal_items != self.original_meals:
            answer = QMessageBox.question(self, "Выйти без сохранения?",
                                          "Изменения приёмов пищи за этот день будут потеряны.",
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                          QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        super().reject()

    def update_items(self):
        self.list.clear()
        if self.kind == "food":
            for index, (name, grams, *_) in enumerate(self.items):
                self.food_row(index, name, grams)
            if not self.items:
                self.list.addItem("Пока ничего не записано")
            self.update_food_total()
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
