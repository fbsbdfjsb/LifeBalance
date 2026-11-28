from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QDate, QEvent, QLocale, Qt
from PyQt6.QtWidgets import (QButtonGroup, QCalendarWidget, QCheckBox, QComboBox, QDateEdit, QDialog,
                             QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                             QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton, QScrollArea,
                             QStackedWidget, QVBoxLayout, QWidget, QWidgetAction)

from .diary_icons import diary_icon
from .dialogs import Form, Record, Settings, minute_label
from .health import MEALS, METRICS, aggregate, goal_progress, nutrition, observations, period_ranges, plan


def label(text, role=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    widget.setObjectName(role)
    return widget


def button(text, callback, style=""):
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(callback)
    return widget


def panel(layout, role="card"):
    widget = QFrame()
    widget.setObjectName(role)
    box = QVBoxLayout(widget)
    box.setContentsMargins(16, 14, 16, 14)
    box.setSpacing(8)
    layout.addWidget(widget, 1 if isinstance(layout, QHBoxLayout) else 0)
    return box


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def rows(layout):
    row = QHBoxLayout()
    row.setSpacing(12)
    layout.addLayout(row)
    return row


def number(value):
    return f"{value:,}".replace(",", " ").replace(".", ",")


def formatted(kind, value):
    if kind == "sleep":
        hours, minutes = divmod(round(value), 60)
        return f"{hours} ч {minutes:02d} мин" if minutes else f"{hours} ч"
    if kind in ("energy", "mood"):
        return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " из 10"
    return f"{number(round(value))} {METRICS[kind][1]}"


def calorie_status(value, goal):
    remaining = goal - round(value or 0)
    if remaining > 0:
        return f"Осталось {formatted('food', remaining)}"
    if remaining < 0:
        return f"Выше цели на {formatted('food', -remaining)}"
    return "Цель достигнута"


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.today = date.today()
        self.day = self.today
        self.days = 7
        self.metric = "steps"
        self.dynamics_open = False
        self.calendar_metric = "sleep"
        self.ru = QLocale(QLocale.Language.Russian)
        self.setWindowTitle("LifeBalance — Интеллектуальный дневник ЗОЖ")
        self.resize(1280, 800)
        self.setMinimumSize(960, 640)
        root = QWidget()
        root.setObjectName("canvas")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(22)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(205)
        layout.addWidget(side)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(15, 19, 15, 16)
        nav.addWidget(label("LifeBalance", "brand"))
        nav.addWidget(label("Дневник ЗОЖ", "muted"))
        nav.addSpacing(15)
        self.stack = QStackedWidget()
        self.navgroup = QButtonGroup(self)
        self.pages = []
        for index, title in enumerate(("Мой день", "Дневник здоровья", "Аналитика")):
            link = button(title, lambda checked, i=index: self.show_page(i), "nav")
            link.setCheckable(True)
            self.navgroup.addButton(link, index)
            nav.addWidget(link)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            canvas = QWidget()
            canvas.setObjectName("canvas")
            page = QVBoxLayout(canvas)
            page.setContentsMargins(0, 0, 8, 0)
            page.setSpacing(12)
            scroll.setWidget(canvas)
            self.stack.addWidget(scroll)
            self.pages.append(page)
        nav.addSpacing(10)
        nav.addWidget(button("Настройки", self.settings, "nav"))
        nav.addStretch()
        self.mode = button("Загрузить демоданные", self.switch_mode, "demoMode")
        nav.addWidget(self.mode)
        layout.addWidget(self.stack, 1)
        self.show_page(0)

    def event(self, event):
        if event.type() == QEvent.Type.WindowActivate and hasattr(self, "stack"):
            today = date.today()
            if today != self.today:
                if self.day == self.today:
                    self.day = today
                self.today = today
                self.refresh()
        return super().event(event)

    def show_page(self, index):
        self.stack.setCurrentIndex(index)
        self.navgroup.button(index).setChecked(True)
        self.refresh()
        self.stack.currentWidget().verticalScrollBar().setValue(0)

    def refresh(self):
        index = self.stack.currentIndex()
        scroll = self.stack.currentWidget().verticalScrollBar()
        position = scroll.value()
        page = self.pages[index]
        clear(page)
        page.addWidget(label(("Мой день", "Дневник здоровья", "Аналитика")[index], "title"))
        self.mode.setText("Личный дневник" if self.store.demo else "Загрузить демоданные")
        if self.store.demo:
            panel(page, "banner").addWidget(label("Демонстрационный режим · синтетические данные"))
        (self.dashboard, self.diary, self.analytics)[index](page)
        page.addStretch()
        page.activate()
        scroll.setValue(position)

    def settings(self):
        dialog = Settings(self.store.settings(), self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.save_settings(dialog.data())
            self.refresh()

    def switch_mode(self):
        if self.store.demo:
            self.store.demo = False
        else:
            self.store.load_demo(self.today)
        self.day = self.today
        self.refresh()

    def record(self, kind, day):
        entries = self.store.entries(day)
        existing = next((data for _, key, data in entries if kind == key), None)
        catalog = self.store.catalog(kind) if kind in ("food", "training") else None
        food = [(entry_id, data) for entry_id, key, data in entries if key == "food"] if kind == "food" else []
        dialog = Record(kind, self, existing, catalog=catalog, save_custom_food=self.store.add_custom_food,
                        food_entries=[data for _, data in food])
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if kind == "food":
            try:
                self.store.save_meals(day, food, dialog.payload)
            except ValueError as error:
                QMessageBox.warning(self, "Питание", str(error))
        else:
            self.store.add(day, kind, dialog.payload)
        self.refresh()

    def quick(self):
        actions = [(title, lambda k=key: self.record(k, self.today)) for key, (title, _) in METRICS.items()]
        name, ok = QInputDialog.getItem(self, "Быстрая запись", "Что записать", [a[0] for a in actions], editable=False)
        if ok:
            dict(actions)[name]()

    def mark_sleep(self):
        now = datetime.now()
        self.today = now.date()
        if self.store.sleep_started() is None:
            self.store.start_sleep(now)
            self.statusBar().showMessage("Время начала сна сохранено", 4000)
            self.refresh()
            return
        try:
            try:
                minutes = self.store.finish_sleep(now)
            except FileExistsError:
                answer = QMessageBox.question(self, "Запись сна",
                                              "За сегодня уже есть запись сна. Заменить её?")
                if answer != QMessageBox.StandardButton.Yes:
                    return
                minutes = self.store.finish_sleep(now, replace=True)
        except ValueError as error:
            QMessageBox.information(self, "Запись сна", str(error))
            return
        self.statusBar().showMessage(f"Сон записан · {formatted('sleep', minutes)}", 4000)
        self.refresh()

    def cancel_sleep_mark(self):
        self.store.cancel_sleep()
        self.refresh()

    def dashboard_actions(self, page):
        card = panel(page)
        actions = rows(card)
        actions.addWidget(button("Открыть питание", lambda: self.record("food", self.today), "diaryAccent"), 1)
        started = self.store.sleep_started()
        sleep = button("Проснулся" if started else "Лёг спать", self.mark_sleep)
        actions.addWidget(sleep, 1)
        if started:
            actions.addWidget(button("Сбросить отметку", self.cancel_sleep_mark))
        breakfast = self.store.previous(self.today, "food", "Завтрак")
        breakfast_today = any(kind == "food" and data["meal"] == "Завтрак"
                              for _, kind, data in self.store.entries(self.today))
        if breakfast and not breakfast_today:
            actions.addWidget(button("Повторить завтрак", lambda: self.add_breakfast(breakfast)), 1)
        if started:
            card.addWidget(label(f"Начало сна отмечено {started:%d.%m в %H:%M}", "muted"))

    def add_breakfast(self, breakfast):
        self.store.add(self.today, "food", breakfast)
        self.statusBar().showMessage("Завтрак записан", 4000)
        self.refresh()

    def date_text(self, day, pattern="dddd, d MMMM"):
        raw = self.ru.toString(QDate(day.year, day.month, day.day), pattern)
        return raw[:1].upper() + raw[1:]

    def dashboard(self, page):
        page.addWidget(label(self.date_text(self.today), "muted"))
        settings = self.store.settings()
        data = self.store.series(self.today, self.today).get(self.today, {})
        row = rows(page)
        for key, color in (("steps", "#16865B"), ("food", "#B77927"), ("sleep", "#8059BD")):
            card = panel(row)
            goal = settings[key]
            value = data.get(key)
            card.addWidget(label(METRICS[key][0]))
            card.addWidget(label(formatted(key, value or 0), "value"))
            if value is None:
                card.addWidget(label("Нет записи", "muted"))
            if not goal:
                card.addWidget(button("Задать цель по калориям", self.settings, "diaryAction"))
                continue
            card.addWidget(label(f"Цель · {formatted(key, goal)}", "muted"))
            if key == "food":
                card.addWidget(label(calorie_status(value, goal), "diaryMetric"))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(min(100, round((value or 0) / goal * 100)))
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; }}")
            card.addWidget(bar)
        self.dashboard_actions(page)
        states = self.store.states(self.today)
        tasks = plan(self.today, settings)
        tasks += [(key, "Перенесённая тренировка", settings["training_time"])
                  for key in states if key.startswith("training:")]
        tasks.sort(key=lambda task: task[2])
        hints = []
        if "steps" in data and data["steps"] < settings["steps"]:
            hints.append(f"До цели осталось {formatted('steps', settings['steps'] - data['steps'])}.")
        if "sleep" in data and data["sleep"] < settings["sleep"]:
            hints.append("Продолжительность сна сегодня ниже вашей цели.")
        if any(key.startswith("training") and states.get(key) not in ("done", "moved")
               for key, _, _ in tasks) and "training" not in data:
            hints.append("Сегодня в плане есть тренировка.")
        missing = [METRICS[key][0].lower() for key in ("steps", "sleep") if key not in data]
        if missing:
            hints.append("Пока нет записей: " + ", ".join(missing) + ".")
        hint = panel(page, "hint")
        hint.addWidget(label("Персональные подсказки", "section"))
        hint.addWidget(label(" ".join(hints) or "Цели по шагам и сну достигнуты."))
        page.addWidget(label("План на сегодня", "section"))
        for key, name, time in tasks:
            if states.get(key) == "moved":
                continue
            task = rows(panel(page))
            check = QCheckBox(name)
            check.setChecked(states.get(key) == "done" or (key == "training" and "training" in data and key not in states))
            check.toggled.connect(lambda done, k=key: self.store.set_task(self.today, k, "done" if done else "pending"))
            task.addWidget(check, 1)
            task.addWidget(label(time, "muted"))
        missed = list(self.store.missed(self.today, settings["weekdays"]))
        if missed:
            card = panel(page)
            card.addWidget(button(f"Перенести пропущенную тренировку · {len(missed)}", lambda: self.move(missed)))
        page.addWidget(button("+ Добавить запись", self.quick, "primary"))

    def move(self, missed):
        options = {f"{self.date_text(day, 'd MMMM yyyy')} · {'по расписанию' if key == 'training' else 'перенесена с ' + key.split(':')[1]}": (day, key)
                   for day, key in missed}
        selected, ok = QInputDialog.getItem(self, "Перенос тренировки", "Пропущенная тренировка", list(options), editable=False)
        if not ok:
            return
        dialog = Form("Новая дата тренировки", self)
        new_date = QDateEdit(QDate.currentDate().addDays(1))
        new_date.setCalendarPopup(True)
        new_date.setMinimumDate(QDate.currentDate())
        dialog.form.addRow("Перенести на", new_date)
        dialog.buttons(dialog.accept)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            day, key = options[selected]
            try:
                self.store.reschedule(day, new_date.date().toPyDate(), key)
            except ValueError as error:
                QMessageBox.warning(self, "Перенос тренировки", str(error))
                return
            self.statusBar().showMessage("Тренировка перенесена", 4000)
            self.refresh()

    def change_date(self, day):
        self.day = day
        self.refresh()

    def diary(self, page):
        day = self.day
        entries = [entry for entry in self.store.entries(day) if entry[1] in METRICS]
        data = aggregate((kind, payload) for _, kind, payload in entries)

        dates = rows(panel(page))
        previous = button("‹", lambda: self.change_date(day - timedelta(days=1)), "dateArrow")
        previous.setAccessibleName("Предыдущий день")
        dates.addWidget(previous)
        dates.addWidget(self.diary_date_button(day))
        following = button("›", lambda: self.change_date(day + timedelta(days=1)), "dateArrow")
        following.setAccessibleName("Следующий день")
        dates.addWidget(following)
        if day == self.today:
            dates.addWidget(label("Сегодня", "diaryBadge"))
        else:
            dates.addWidget(button("Сегодня", lambda: self.change_date(self.today), "diaryAction"))
        dates.addStretch()
        dates.addWidget(button("Записи за день", lambda: self.details(entries), "diaryAction"))

        row = rows(page)
        for key in ("food", "sleep"):
            self.diary_card(row, key, day, entries, data)

        page.addWidget(label("Активность и самочувствие", "diarySection"))
        for group in (("steps", "training"), ("energy", "mood")):
            row = rows(page)
            for key in group:
                self.diary_card(row, key, day, entries, data, compact=True)

        page.addWidget(label("Быстрые действия", "diarySection"))
        quick = rows(page)
        for title, action in (
            ("Повторить завтрак", lambda: self.repeat("food", "Завтрак")),
            ("Повторить тренировку", lambda: self.repeat("training")),
            ("Другой приём", self.repeat_meal),
            ("Из шаблона", self.apply_template),
        ):
            quick.addWidget(button(title, action, "diaryAction"), 1)

    def diary_date_button(self, day):
        picker = QPushButton(f"{self.date_text(day, 'ddd, d MMMM yyyy')}   ▾")
        picker.setObjectName("diaryDate")
        picker.setCursor(Qt.CursorShape.PointingHandCursor)
        picker.setAccessibleName(f"Открыть календарь. {self.date_text(day, 'd MMMM yyyy')}")
        menu = QMenu(picker)
        calendar = QCalendarWidget(menu)
        calendar.setLocale(self.ru)
        calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        calendar.setSelectedDate(QDate(day.year, day.month, day.day))
        widget = QWidgetAction(menu)
        widget.setDefaultWidget(calendar)
        menu.addAction(widget)
        picker.setMenu(menu)

        def choose(selected):
            menu.hide()
            self.change_date(selected.toPyDate())

        calendar.clicked.connect(choose)
        calendar.activated.connect(choose)
        return picker

    def diary_card(self, row, key, day, entries, data, *, compact=False):
        card = panel(row)
        card.setSpacing(7)
        title = rows(card)
        icon = QLabel()
        icon.setPixmap(diary_icon(key))
        title.addWidget(icon)
        title.addWidget(label(METRICS[key][0], "diaryMetric"), 1)
        value = data.get(key)
        edit_text = "Изменить" if value is not None and key != "training" else "Добавить"
        edit = lambda: self.record(key, day)
        if compact:
            edit_button = button("✎" if edit_text == "Изменить" else "+", edit, "diaryEdit")
            edit_button.setFixedWidth(32)
            edit_button.setToolTip(edit_text)
            edit_button.setAccessibleName(f"{edit_text} · {METRICS[key][0]}")
            title.addWidget(edit_button)
        matches = [payload for _, kind, payload in entries if kind == key]
        detail = "Нет записи" if value is None else ""
        if key == "training" and matches:
            heading = matches[-1]["name"]
            detail = f"{len(matches)} записей · {value} мин" if len(matches) > 1 else f"{value} мин"
        elif key == "sleep" and matches:
            heading = formatted(key, value)
            entry = matches[-1]
            detail = f"{minute_label(entry['start'])} – {minute_label(entry['end'])}"
        elif value is None and key in ("training", "energy", "mood"):
            heading = ""
        else:
            heading = formatted(key, value or 0)

        if heading:
            role = "diaryValueSmall" if compact or key == "training" else "diaryValue"
            card.addWidget(label(heading, role if value is not None else "diaryZero"))
        if key == "food" and value is not None:
            macros = rows(card)
            for title, grams in zip(("Белки", "Жиры", "Углеводы"), data["macros"][1:]):
                macros.addWidget(label(f"{title}  {number(round(grams, 1))} г", "diaryMacro"))
            macros.addStretch()
        elif detail:
            card.addWidget(label(detail, "diaryDetail"))
        if key == "food":
            goal = self.store.settings()["food"]
            if goal:
                card.addWidget(label(f"{calorie_status(value, goal)} · цель {formatted('food', goal)}", "diaryDetail"))
        card.addStretch()
        if compact:
            return
        actions = rows(card)
        if key == "food":
            actions.addWidget(button("Открыть питание", edit, "diaryAccent"))
            if not goal:
                actions.addWidget(button("Задать цель", self.settings, "diaryAction"))
        else:
            actions.addWidget(button("Записать сон" if value is None else "Изменить сон", edit, "diaryAction"))
        actions.addStretch()

    def repeat(self, kind, meal=None):
        data = self.store.previous(self.day, kind, meal)
        if data is None:
            QMessageBox.information(self, "Повтор записи", "Для выбранной даты более ранней записи этого вида нет.")
            return
        self.store.add(self.day, kind, data)
        self.statusBar().showMessage("Запись добавлена", 3500)
        self.refresh()

    def repeat_meal(self):
        meal, ok = QInputDialog.getItem(self, "Повторить приём пищи", "Приём пищи", MEALS, editable=False)
        if ok:
            self.repeat("food", meal)

    def apply_template(self):
        options = {f"{METRICS[kind][0]} · {name}": (kind, payload)
                   for kind in ("food", "training") for name, payload in self.store.templates(kind).items()}
        if not options:
            QMessageBox.information(self, "Шаблоны", "Откройте записи за день и сохраните питание или тренировку как шаблон.")
            return
        name, ok = QInputDialog.getItem(self, "Шаблоны", "Какой шаблон добавить", list(options), editable=False)
        if ok:
            self.store.add(self.day, *options[name])
            self.refresh()

    def details(self, entries):
        dialog = QDialog(self)
        dialog.setWindowTitle("Записи за день")
        dialog.resize(650, 500)
        outer = QVBoxLayout(dialog)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        widget = QWidget()
        widget.setObjectName("canvas")
        scroll.setWidget(widget)
        body = QVBoxLayout(widget)
        if not entries:
            body.addWidget(label("За этот день записей пока нет."))
        for entry_id, kind, payload in entries:
            box = panel(body)
            if kind == "food":
                value = payload["meal"] + " · " + formatted(kind, nutrition(payload["items"])[0])
                summary = "\n".join(f"{name} · {grams} г" for name, grams, *_ in payload["items"])
            elif kind == "training":
                value = payload["name"] + " · " + formatted(kind, payload["value"])
                summary = "\n".join(f"{name} · {sets} × {reps}" for name, sets, reps in payload["exercises"])
            else:
                value = formatted(kind, payload["value"])
                summary = ""
            box.addWidget(label(f"{METRICS[kind][0]} · {value}"))
            if summary:
                box.addWidget(label(summary, "muted"))
            row = rows(box)
            if kind in ("food", "training"):
                row.addWidget(button("Сохранить как шаблон", lambda checked, k=kind, p=payload:
                                     self.save_template(dialog, k, p)))
            row.addWidget(button("Удалить", lambda checked, i=entry_id: self.delete_entry(dialog, i)))
            row.addStretch()
        body.addStretch()
        outer.addWidget(button("Закрыть", dialog.accept))
        dialog.exec()

    def delete_entry(self, dialog, entry_id):
        if QMessageBox.question(dialog, "Удаление записи", "Удалить выбранную запись?") == QMessageBox.StandardButton.Yes:
            self.store.remove(entry_id)
            dialog.accept()
            self.refresh()

    def save_template(self, dialog, kind, payload):
        name, ok = QInputDialog.getText(dialog, "Новый шаблон", "Название", text=payload.get("meal", payload.get("name", "")))
        if not ok or not name.strip():
            return
        name = name.strip()[:100]
        if name in self.store.templates(kind):
            if QMessageBox.question(dialog, "Замена шаблона", "Обновить существующий шаблон?") != QMessageBox.StandardButton.Yes:
                return
        self.store.save_template(kind, name, payload)
        self.statusBar().showMessage("Шаблон сохранён", 3500)
        dialog.accept()

    def select_period(self, days):
        self.days = days
        self.refresh()

    def select_metric(self, metric):
        self.metric = metric
        self.refresh()

    def analytics(self, page):
        current, previous = period_ranges(self.today, self.days)
        series, baseline = (
            {day: data for day, data in self.store.series(*period).items() if METRICS.keys() & data.keys()}
            for period in (current, previous)
        )
        goals = self.store.settings()
        controls = rows(page)
        for days, name in ((7, "Неделя"), (30, "Месяц"), (365, "Год")):
            controls.addWidget(button(name, lambda checked, n=days: self.select_period(n),
                                      "primary" if days == self.days else ""))
        controls.addStretch()
        page.addWidget(label(f"{current[0]:%d.%m.%Y} – {current[1]:%d.%m.%Y} · Дней с записями: {len(series)} из {self.days}", "muted"))
        progress, count = goal_progress(series, goals)
        old, old_count = goal_progress(baseline, goals)
        progress_text = f"{progress:.0f}%" if progress is not None else "Нет данных"
        difference = f"{progress - old:+.1f} п. п. к предыдущему периоду ({old_count} измерений)" if None not in (progress, old) else "Для сравнения нужны записи в обоих периодах"
        trainings = sum(kind == "training" for offset in range(7)
                        for _, kind, _ in self.store.entries(self.today - timedelta(days=offset)))
        row = rows(page)
        card = panel(row)
        card.addWidget(label("Выполнение целей"))
        card.addWidget(label(progress_text, "value"))
        card.addWidget(label(f"Шаги и сон · измерений: {count}\n{difference}", "muted"))
        card = panel(row)
        card.addWidget(label("Тренировки за последние 7 дней"))
        card.addWidget(label(f"{trainings} из {goals['training']}", "value"))
        card.addWidget(label("По записям в дневнике", "muted"))
        missed = list(self.store.missed(self.today, goals["weekdays"]))
        if missed:
            card.addWidget(button("Перенести пропущенную", lambda: self.move(missed)))
        card = panel(row, "hint")
        card.addWidget(label("Калории в день"))
        meals_now, meals_before = ([data["food"] for data in values.values() if "food" in data]
                                   for values in (series, baseline))
        card.addWidget(label(formatted("food", mean(meals_now)) if meals_now else "Нет записей", "value"))
        before = f"Раньше · {formatted('food', mean(meals_before))} в день" if meals_before else "За предыдущий период записей о питании нет"
        card.addWidget(label(f"Среднее по дням с записями · {len(meals_now)}\n{before}" if meals_now else before, "muted"))
        self.analytics_calendar(page, current, series, goals)

        comparison = []
        for key, (name, _) in METRICS.items():
            now = [data[key] for data in series.values() if key in data]
            before = [data[key] for data in baseline.values() if key in data]
            if now and before:
                a, b = mean(now), mean(before)
                comparison.append(f"{name} · {formatted(key, a)} против {formatted(key, b)} (дней: {len(now)} и {len(before)})")
        page.addWidget(label("Персональные наблюдения", "section"))
        findings = observations(series)
        for finding in findings:
            panel(page, "hint").addWidget(label(finding))
        toggle = button("Скрыть динамику" if self.dynamics_open else "Посмотреть динамику", self.toggle_dynamics)
        page.addWidget(toggle)
        if self.dynamics_open:
            chart_box = panel(page)
            self.analytics_chart(chart_box, current, series, goals)
            chart_box.addWidget(label("Средние за два периода", "section"))
            chart_box.addWidget(label("\n".join(comparison) or "Для сравнения нужны записи по одному показателю в обоих периодах."))
        report = ["LifeBalance — отчёт дневника здоровья",
                  "Демонстрационный режим · синтетические данные" if self.store.demo else "Личные данные",
                  f"Период {current[0]:%d.%m.%Y} – {current[1]:%d.%m.%Y}",
                  f"Предыдущий период {previous[0]:%d.%m.%Y} – {previous[1]:%d.%m.%Y}",
                  f"Дней с записями: {len(series)} из {self.days}",
                  f"Выполнение целей (шаги и сон): {progress_text} · измерений: {count}", difference,
                  f"Тренировки за последние 7 дней: {trainings} из {goals['training']}",
                  "", "Сравнение средних по дням с записями", *(comparison or ["Недостаточно данных."]),
                  "", "Персональные наблюдения", *findings]
        page.addWidget(button("Сформировать отчёт", lambda: self.export(report), "primary"))

    def toggle_dynamics(self):
        self.dynamics_open = not self.dynamics_open
        self.refresh()
        if self.dynamics_open:
            scroll = self.stack.currentWidget()
            scroll.widget().layout().activate()
            anchor = scroll.widget().findChild(QLabel, "dynamicsTitle")
            if anchor:
                scroll.ensureWidgetVisible(anchor, 0, 24)

    def open_diary_day(self, day):
        self.day = day
        self.show_page(1)

    def select_calendar_metric(self, metric):
        self.calendar_metric = metric
        self.refresh()

    def analytics_calendar(self, page, current, series, goals):
        card = panel(page)
        header = rows(card)
        title = "Последние 7 дней" if self.days == 365 else "По дням"
        header.addWidget(label(title, "section"), 1)
        metrics = ("sleep", "steps")
        selector = QComboBox()
        for metric in metrics:
            selector.addItem(METRICS[metric][0], metric)
        selector.setCurrentIndex(metrics.index(self.calendar_metric))
        selector.currentIndexChanged.connect(lambda index: self.select_calendar_metric(metrics[index]))
        header.addWidget(selector)

        start = self.today - timedelta(days=6) if self.days == 365 else current[0]
        grid = QGridLayout()
        grid.setSpacing(6)
        card.addLayout(grid)
        count = (self.today - start).days + 1
        if self.days == 30:
            for column, weekday in enumerate(("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")):
                heading = label(weekday, "muted")
                heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
                grid.addWidget(heading, 0, column)
        for column in range(7):
            grid.setColumnStretch(column, 1)
        for offset in range(count):
            day = start + timedelta(days=offset)
            value = series.get(day, {}).get(self.calendar_metric)
            if value is None:
                symbol, role, status = "—", "dayEmpty", "Нет записи"
            elif value >= goals[self.calendar_metric]:
                symbol, role, status = "✓", "dayMet", "Цель достигнута"
            else:
                symbol, role, status = "◐", "dayBelow", "Ниже цели"
            date_label = day.strftime("%d.%m") if self.days == 30 else self.date_text(day, "ddd d.MM")
            tile = button(f"{symbol}  {date_label}", lambda checked, d=day: self.open_diary_day(d), role)
            detail = formatted(self.calendar_metric, value) if value is not None else status
            title = f"{self.date_text(day, 'd MMMM yyyy')} · {detail}"
            tile.setToolTip(title + "\nОткрыть день в дневнике")
            tile.setAccessibleName(f"{title}. {status}" if value is not None else title)
            position = offset + start.weekday() if self.days == 30 else offset
            grid.addWidget(tile, position // 7 + int(self.days == 30), position % 7)
        card.addWidget(label("✓ Цель достигнута    ◐ Ниже цели    — Нет записи · Нажмите на день, чтобы открыть дневник", "muted"))

    def analytics_chart(self, chart, current, series, goals):
        control = rows(chart)
        control.addWidget(label("Динамика", "dynamicsTitle"))
        combo = QComboBox()
        keys = list(METRICS)
        for key in keys:
            combo.addItem(METRICS[key][0], key)
        combo.setCurrentIndex(keys.index(self.metric))
        combo.currentIndexChanged.connect(lambda i: self.select_metric(keys[i]))
        control.addWidget(combo)
        control.addStretch()
        metric = self.metric
        values = [(day, data[metric]) for day, data in series.items() if metric in data]
        if values:
            points = np.array([(day - current[0]).days for day, _ in values])
            y = np.array([value for _, value in values])
            axis = pg.AxisItem("bottom")
            ticks = np.linspace(0, self.days - 1, min(7, self.days), dtype=int)
            axis.setTicks([[(int(i), (current[0] + timedelta(days=int(i))).strftime("%d.%m")) for i in ticks]])
            graph = pg.PlotWidget(background="#FFFFFF", axisItems={"bottom": axis})
            graph.setFixedHeight(280)
            graph.showGrid(x=False, y=True, alpha=.22)
            graph.setMouseEnabled(x=False, y=False)
            graph.getPlotItem().setMenuEnabled(False)
            graph.hideButtons()
            for side in ("left", "bottom"):
                graph.getAxis(side).setTextPen("#526273")
            graph.setLabel("left", METRICS[metric][1])
            goal = (goals.get(metric) or None) if metric != "training" else None
            colors = ["#16865B" if goal is None or metric == "food" or value >= goal else "#9DD5B9" for value in y]
            graph.addItem(pg.BarGraphItem(x=points, height=y, width=.64, brushes=colors, pen=None))
            if goal is not None:
                graph.addLine(y=goal, pen=pg.mkPen("#B47A20", width=1, style=Qt.PenStyle.DashLine))
            graph.setXRange(-.6, self.days - .4, padding=0)
            graph.setYRange(0, max(1, y.max(), goal or 0) * 1.12, padding=0)
            chart.addWidget(graph)
            if goal is not None:
                chart.addWidget(label(f"Пунктир · личная цель ({formatted(metric, goal)})", "muted"))
        else:
            chart.addWidget(label("За выбранный период записей по этому показателю нет.", "muted"))
    def export(self, report):
        suffix = "-демо" if self.store.demo else ""
        name, _ = QFileDialog.getSaveFileName(self, "Сохранить отчёт", f"LifeBalance-{self.today}{suffix}.txt",
                                             "Текстовый отчёт (*.txt)")
        if name:
            path = Path(name)
            if not path.suffix:
                path = path.with_suffix(".txt")
            try:
                path.write_text("\n".join(report) + "\n", encoding="utf-8")
            except OSError as error:
                QMessageBox.warning(self, "Ошибка сохранения отчёта", str(error))
                return
            self.statusBar().showMessage("Отчёт сохранён", 4000)
