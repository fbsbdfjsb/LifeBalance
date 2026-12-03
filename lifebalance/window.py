from base64 import b64encode
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QBuffer, QDate, QIODevice, QEvent, QLocale, QSize, Qt
from PyQt6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QCalendarWidget, QCheckBox, QComboBox, QDateEdit, QDialog,
                             QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                             QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton, QScrollArea,
                             QStackedWidget, QVBoxLayout, QWidget, QWidgetAction)

from .analytics import feedback, formatted, number, report_html, summarize
from .diary_icons import diary_icon
from .dialogs import Form, Record, Settings, minute_label
from .registration import EditProfile, Registration, SignIn
from .health import METRICS, aggregate, nutrition, observations, period_ranges, plan
from .nutrition_plan import MACRO_LABELS, saved_macro_targets
from .rating import DAILY_MAX, POINTS_PER_GOAL, WEEKLY_MAX, diary_rating, week_start
from .storage import START_PAGES
from .streaks import Streak, diary_streak

PROFILE_PAGE = len(START_PAGES)
FRIENDS_PAGE = PROFILE_PAGE + 1


def day_count(value):
    if 11 <= value % 100 <= 14:
        unit = "дней"
    elif value % 10 == 1:
        unit = "день"
    elif 2 <= value % 10 <= 4:
        unit = "дня"
    else:
        unit = "дней"
    return f"{number(value)} {unit}"


def profile_initials(user):
    return "".join(part[0] for part in user["name"].split()[:2]).upper() if user else "Я"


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


class DiaryCard(QFrame):
    def __init__(self, action):
        super().__init__()
        self.action = action
        self.press_position = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_position = event.position().toPoint()
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.press_position is not None:
            start = self.press_position
            self.press_position = None
            point = event.position().toPoint()
            event.accept()
            if self.rect().contains(point) and (point - start).manhattanLength() < QApplication.startDragDistance():
                self.action()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            event.accept()
            if not event.isAutoRepeat():
                self.action()
        else:
            super().keyPressEvent(event)


def panel(layout, role="card", *, action=None):
    widget = DiaryCard(action) if action is not None else QFrame()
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


def calorie_status(value, goal):
    remaining = goal - round(value or 0)
    if remaining > 0:
        return f"Осталось {formatted('food', remaining)}"
    if remaining < 0:
        return f"Выше цели на {formatted('food', -remaining)}"
    return "Цель достигнута"


class Window(QMainWindow):
    def __init__(self, accounts):
        super().__init__()
        self.accounts = accounts
        self.store = accounts.active
        self.signed_out = True
        self.guest_demo = False
        self.show_registration = False
        self.today = date.today()
        self.day = self.today
        self.days = 7
        self.metric = "steps"
        self.calendar_metric = "sleep"
        self.rank_by_streak = False
        self.ru = QLocale(QLocale.Language.Russian)
        self.setWindowTitle("LifeBalance — Интеллектуальный дневник ЗОЖ")
        self.setWindowIcon(QApplication.windowIcon())
        self.diary_size = QSize(1280, 840)
        root = QWidget()
        root.setObjectName("canvas")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        self.shell_layout = layout
        layout.setSpacing(20)
        side = QFrame()
        self.sidebar = side
        side.setObjectName("sidebar")
        side.setFixedWidth(214)
        layout.addWidget(side)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(15, 19, 15, 16)
        brand = QLabel("LifeBalance")
        brand.setObjectName("brand")
        logo = QPixmap(str(Path(__file__).with_name("assets") / "lifebalance-logo.png"))
        if not logo.isNull():
            brand.setPixmap(logo.scaledToWidth(180, Qt.TransformationMode.SmoothTransformation))
            brand.setAccessibleName("LifeBalance")
        nav.addWidget(brand)
        nav.addWidget(label("Дневник здоровья", "muted"))
        nav.addSpacing(18)
        self.add_record = button("+  Новая запись", self.quick, "primary")
        self.add_record.setToolTip("Новая запись (Ctrl+N)")
        nav.addWidget(self.add_record)
        nav.addSpacing(12)
        self.add_shortcut = QShortcut(QKeySequence("Ctrl+N"), self)
        self.add_shortcut.activated.connect(self.quick)
        self.stack = QStackedWidget()
        self.navgroup = QButtonGroup(self)
        self.pages = []
        for index in range(FRIENDS_PAGE + 1):
            if index < PROFILE_PAGE:
                link = button(START_PAGES[index], lambda checked, i=index: self.show_page(i), "nav")
                link.setCheckable(True)
                self.navgroup.addButton(link, index)
                nav.addWidget(link)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            canvas = QWidget()
            canvas.setObjectName("canvas")
            page = QVBoxLayout(canvas)
            page.setContentsMargins(0, 0, 8, 8)
            page.setSpacing(14)
            scroll.setWidget(canvas)
            self.stack.addWidget(scroll)
            self.pages.append(page)
        self.friends_button = button("Друзья", lambda: self.show_page(FRIENDS_PAGE), "nav")
        self.friends_button.setCheckable(True)
        self.navgroup.addButton(self.friends_button, FRIENDS_PAGE)
        nav.addWidget(self.friends_button)
        nav.addSpacing(10)
        self.settings_button = button("Настройки", self.settings, "nav")
        nav.addWidget(self.settings_button)
        nav.addStretch()
        self.mode = button("Загрузить демоданные", self.switch_mode, "demoMode")
        nav.addWidget(self.mode)
        nav.addSpacing(12)
        profile_row = QHBoxLayout()
        profile_row.setSpacing(10)
        self.profile_button = button("", self.open_profile, "profileAvatar")
        self.profile_button.setFixedSize(42, 42)
        profile_row.addWidget(self.profile_button)
        self.profile_caption = button("Профиль", self.open_profile, "nav")
        self.profile_caption.setCheckable(True)
        self.navgroup.addButton(self.profile_caption, PROFILE_PAGE)
        profile_row.addWidget(self.profile_caption, 1)
        nav.addLayout(profile_row)
        self.update_profile_button()
        layout.addWidget(self.stack, 1)
        self.open_profile()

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
        if self.signed_out:
            index = PROFILE_PAGE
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
        if index == 1:
            page.addWidget(label(START_PAGES[index], "title"))
        self.mode.setText("Выйти из деморежима" if self.store.demo else "Демо-режим")
        if self.store.demo:
            panel(page, "banner").addWidget(label("Демонстрационный режим"))
        (self.dashboard, self.diary, self.analytics, self.profile, self.friends_page)[index](page)
        page.addStretch()
        page.activate()
        scroll.setValue(position)

    def update_profile_button(self):
        self.sidebar.setVisible(not self.signed_out)
        if self.signed_out:
            self.shell_layout.setContentsMargins(14, 14, 14, 14)
            self.pages[PROFILE_PAGE].setContentsMargins(0, 0, 0, 0)
        else:
            self.shell_layout.setContentsMargins(20, 18, 20, 18)
            self.pages[PROFILE_PAGE].setContentsMargins(0, 0, 8, 8)
        self.profile_button.setText("Д" if self.store.demo else profile_initials(
            None if self.signed_out else self.store.user()))
        self.profile_caption.setText("Демо-профиль" if self.store.demo else "Профиль")
        self.profile_button.setAccessibleName("Открыть профиль")
        self.profile_button.setToolTip("Открыть профиль")
        for control in (self.add_record, self.add_shortcut, self.settings_button, self.mode, self.friends_button,
                        *(self.navgroup.button(index) for index in range(PROFILE_PAGE))):
            control.setEnabled(not self.signed_out)

    def open_profile(self):
        self.show_page(PROFILE_PAGE)

    def friends_page(self, page):
        page.addWidget(label("Друзья", "title"))
        if self.store.demo:
            panel(page).addWidget(label("Пример соревнования. Добавлять друзей можно в личном аккаунте."))
            days = self.today.weekday() + 1
            self.friends_board(page, [
                ("Саша", None, Streak(12, 18, True), 93 * days),
                ("Маша", None, Streak(5, 9, True), 78 * days),
            ])
            return

        intro = panel(page)
        intro.addWidget(label("Соревнование с друзьями", "section"))
        intro.addWidget(label("Добавьте друга по почте аккаунта. После принятия запроса вы увидите "
                              "имя, баллы и серии друг друга. Здесь доступны аккаунты этой копии LifeBalance.", "muted"))
        actions = rows(intro)
        actions.addWidget(button("+ Добавить друга", self.invite_friend, "primary"))
        actions.addWidget(button("Обновить", self.refresh, "diaryAction"))
        actions.addStretch()

        friends = self.accounts.friends.list(self.today)
        requests = [friend for friend in friends if friend.state != "friend"]
        if requests:
            inbox = panel(page)
            inbox.addWidget(label("Запросы в друзья", "section"))
            for friend in sorted(requests, key=lambda item: (item.state, item.name.casefold())):
                incoming = friend.state == "incoming"
                row = rows(inbox)
                status = "Входящий запрос" if incoming else "Ожидает ответа"
                row.addWidget(label(f"{friend.name} · {status}"), 1)
                if incoming:
                    row.addWidget(button("Принять", lambda _, key=friend.key: self.friend_action(
                        self.accounts.friends.accept, key), "diaryAccent"))
                row.addWidget(button("Отклонить" if incoming else "Отозвать",
                                     lambda _, key=friend.key: self.friend_action(
                                         self.accounts.friends.remove, key), "diaryAction"))

        self.friends_board(page, [(friend.name, friend.key, friend.streak, friend.weekly_points)
                                  for friend in friends if friend.weekly_points is not None])

    def friends_board(self, page, competitors):
        board = panel(page)
        heading = rows(board)
        heading.addWidget(label("Серии друзей" if self.rank_by_streak else "Рейтинг недели", "section"), 1)
        heading.addWidget(button("По баллам" if self.rank_by_streak else "По огоньку",
                                 self.toggle_friend_ranking, "diaryAction"))
        monday = week_start(self.today)
        sunday = monday + timedelta(days=6)
        board.addWidget(label(f"{monday:%d.%m} – {sunday:%d.%m} · До {WEEKLY_MAX} баллов за неделю", "muted"))
        rules = (f"Каждый день можно набрать до {POINTS_PER_GOAL} баллов за шаги и столько же за сон. "
                 "Баллы пропорциональны выполнению личных целей.")
        if not self.store.demo:
            rules += " Цели для рейтинга фиксируются при первой записи шагов или сна за день."
        board.addWidget(label(rules, "muted"))
        own_rating = diary_rating(self.store.db, self.today, demo=self.store.demo)
        own_streak = diary_streak(self.store.db, self.today, demo=self.store.demo)
        ranked = [*competitors, ("Вы", None, own_streak, own_rating.weekly)]
        scores = [(streak.current if self.rank_by_streak else points, name, key, streak, points)
                  for name, key, streak, points in ranked]
        scores.sort(key=lambda item: (-item[0], item[1].casefold()))
        place = 0
        previous = None
        for index, (score, name, key, streak, points) in enumerate(scores, 1):
            if score != previous:
                place = index
                previous = score
            row = rows(board)
            row.addWidget(label(f"{place}. {name}", "diaryMetric"), 1)
            row.addWidget(label(f"{number(points)} / {WEEKLY_MAX} баллов", "ratingValue"))
            row.addWidget(label(f"🔥 {day_count(streak.current)} подряд", "streakValue"))
            row.addWidget(label(f"Рекорд: {day_count(streak.best)}", "muted"))
            if key is not None:
                row.addWidget(button("Удалить", lambda _, friend_key=key, friend_name=name:
                                     self.remove_friend(friend_key, friend_name), "diaryAction"))

    def toggle_friend_ranking(self):
        self.rank_by_streak = not self.rank_by_streak
        self.refresh()

    def invite_friend(self):
        email, ok = QInputDialog.getText(self, "Добавить друга", "Почта аккаунта LifeBalance")
        if ok:
            self.friend_action(self.accounts.friends.invite, email)

    def friend_action(self, action, value):
        try:
            action(value)
        except ValueError as error:
            QMessageBox.warning(self, "Друзья", str(error))
        self.refresh()

    def remove_friend(self, key, name):
        if QMessageBox.question(self, "Удалить друга", f"Удалить из друзей: {name}?") == QMessageBox.StandardButton.Yes:
            self.friend_action(self.accounts.friends.remove, key)

    def switch_auth_form(self, registration):
        self.show_registration = registration
        self.open_profile()

    def edit_profile(self, user):
        if EditProfile(self.accounts, user, self).exec() == QDialog.DialogCode.Accepted:
            self.update_profile_button()
            self.refresh()
            self.statusBar().showMessage("Профиль обновлён", 3500)

    def sign_out(self):
        self.diary_size = self.normalGeometry().size()
        if self.isMaximized():
            self.showNormal()
        self.statusBar().hide()
        self.accounts.sign_out()
        self.store = self.accounts.active
        self.signed_out = True
        self.guest_demo = False
        self.show_registration = False
        self.store.demo = False
        self.day = self.today
        self.update_profile_button()
        self.open_profile()
        for page in self.pages[:PROFILE_PAGE]:
            clear(page)
        clear(self.pages[FRIENDS_PAGE])

    def activate_profile(self, page=None):
        self.store = self.accounts.active
        self.enter_workspace(page)

    def enter_workspace(self, page=None):
        self.signed_out = False
        self.show_registration = False
        self.day = self.today
        self.update_profile_button()
        self.setMinimumSize(960, 640)
        self.resize(self.diary_size.boundedTo(self.screen().availableGeometry().size() - QSize(12, 48)))
        self.center_window()
        self.statusBar().show()
        if page is None:
            configured = self.store.settings().get("start_page")
            page = configured if configured in range(PROFILE_PAGE) else 0
        self.show_page(page)

    def center_window(self):
        frame = self.frameGeometry()
        frame.moveCenter(self.screen().availableGeometry().center())
        self.move(frame.topLeft())

    def fit_auth_window(self, form):
        form.ensurePolished()
        form.layout().activate()
        available = self.screen().availableGeometry().size() - QSize(12, 48)
        width = max(form.minimumWidth(), form.sizeHint().width())
        height = form.sizeHint().height() + 28
        self.setMinimumSize(QSize(430, 290).boundedTo(available))
        self.resize(QSize(width + 42, height).boundedTo(available))
        self.center_window()

    def profile(self, page):
        if self.store.demo:
            card = panel(page)
            card.addWidget(label("Демо-профиль", "title"))
            card.addWidget(label("Здесь можно попробовать дневник, цели и рейтинг. Изменения сохраняются "
                                 "до выхода из деморежима.", "muted"))
            card.addWidget(button("Выйти из деморежима", self.switch_mode, "diaryAction"),
                           alignment=Qt.AlignmentFlag.AlignLeft)
            return
        user = None if self.signed_out else self.store.user()
        if not user:
            if self.show_registration:
                form = Registration(self.accounts)
                form.registered.connect(lambda: self.activate_profile(PROFILE_PAGE))
                form.back_to_sign_in.connect(lambda: self.switch_auth_form(False))
                first = form.name
            else:
                form = SignIn(self.accounts)
                form.signed_in.connect(self.activate_profile)
                form.create_account.connect(lambda: self.switch_auth_form(True))
                form.demo_requested.connect(self.open_guest_demo)
                first = form.email
            page.addWidget(form, alignment=Qt.AlignmentFlag.AlignHCenter)
            form.error_shown.connect(lambda: self.fit_auth_window(form))
            self.fit_auth_window(form)
            first.setFocus()
            return
        hero = panel(page, "profileHero")
        hero.setContentsMargins(26, 22, 26, 22)
        top = rows(hero)
        avatar = label(profile_initials(user), "profileHeroAvatar")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setFixedSize(76, 76)
        top.addWidget(avatar, alignment=Qt.AlignmentFlag.AlignVCenter)
        identity = QVBoxLayout()
        identity.setSpacing(3)
        identity.addWidget(label("Личный профиль", "profileOverline"))
        identity.addWidget(label(user["name"], "profileTitle"))
        top.addLayout(identity, 1)

        columns = rows(page)
        personal = panel(columns)
        personal.addWidget(label("Личные данные", "section"))
        for name, value in (("Имя", user["name"]), ("Электронная почта", user["email"])):
            personal.addWidget(label(name, "muted"))
            field = label(value, "profileField")
            field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            personal.addWidget(field)
        personal.addStretch()
        personal.addWidget(button("Редактировать профиль", lambda: self.edit_profile(user), "diaryAction"),
                           alignment=Qt.AlignmentFlag.AlignLeft)

        goals = panel(columns)
        goals.addWidget(label("Мои цели", "section"))
        settings = self.store.settings()
        for key in ("steps", "sleep", "training", "food"):
            goal = settings[key]
            row = rows(goals)
            icon = QLabel()
            icon.setPixmap(diary_icon(key))
            row.addWidget(icon)
            row.addWidget(label(METRICS[key][0]), 1)
            if key == "training":
                value = f"{goal} в неделю"
            else:
                value = formatted(key, goal) if goal else "Без цели"
            row.addWidget(label(value, "profileGoal"))
        amounts = saved_macro_targets(settings)
        if amounts:
            goals.addWidget(label(" · ".join(f"{name} {amount} г" for name, amount in zip(MACRO_LABELS, amounts)),
                                  "muted"))
        goals.addStretch()
        goals.addWidget(button("Настроить цели", self.settings, "diaryAccent"),
                        alignment=Qt.AlignmentFlag.AlignLeft)
        page.addWidget(button("Выйти из аккаунта", self.sign_out, "profileSignOut"),
                       alignment=Qt.AlignmentFlag.AlignLeft)

    def settings(self, *, focus=None):
        dialog = Settings(self.store.settings(), self, focus=focus)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.store.save_settings(dialog.data())
            self.refresh()

    def switch_mode(self):
        if self.store.demo:
            if self.guest_demo:
                self.sign_out()
                return
            self.accounts.end_demo()
            self.store = self.accounts.active
        else:
            self.store = self.accounts.start_demo(date.today())
        self.day = self.today
        self.update_profile_button()
        self.refresh()

    def open_guest_demo(self):
        self.store = self.accounts.start_demo(date.today())
        self.guest_demo = True
        self.enter_workspace(0)

    def record(self, kind, day):
        entries = self.store.entries(day)
        existing = next((data for _, key, data in entries if kind == key), None)
        catalog = self.store.catalog(kind) if kind in ("food", "training") else None
        food = [(entry_id, data) for entry_id, key, data in entries if key == "food"] if kind == "food" else []
        dialog = Record(kind, self, existing, catalog=catalog, save_custom_food=self.store.add_custom_food,
                        food_entries=[data for _, data in food])
        dialog.setWindowTitle(f"{METRICS[kind][0]} · {self.date_text(day, 'd MMMM yyyy')}")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if kind == "food":
            if not dialog.payload:
                return
            try:
                self.store.save_meals(day, food, dialog.payload)
            except ValueError as error:
                QMessageBox.warning(self, "Питание", str(error))
                self.refresh()
                return
        else:
            self.store.add(day, kind, dialog.payload)
        self.refresh()
        self.statusBar().showMessage(f"{METRICS[kind][0]} · запись сохранена", 3500)

    def quick(self):
        day = self.day if self.stack.currentIndex() == 1 else self.today
        metrics = ("food", "water", "sleep", "steps", "training", "energy", "mood")
        dialog = Form("Новая запись", self)
        dialog.outer.insertWidget(0, label("Что записать?", "section"))
        dialog.outer.insertWidget(1, label(self.date_text(day, "dddd, d MMMM yyyy"), "muted"))
        grid = QGridLayout()
        grid.setSpacing(8)
        for index, key in enumerate(metrics):
            choice = button(METRICS[key][0], lambda checked, i=index: dialog.done(i + 1), "quickTile")
            choice.setIcon(QIcon(diary_icon(key)))
            choice.setIconSize(QSize(28, 28))
            grid.addWidget(choice, index // 2, index % 2)
        dialog.outer.addLayout(grid)
        cancel = button("Отмена", dialog.reject)
        cancel.setAutoDefault(False)
        dialog.outer.addWidget(cancel, alignment=Qt.AlignmentFlag.AlignRight)
        selection = dialog.exec()
        if 1 <= selection <= len(metrics):
            self.record(metrics[selection - 1], day)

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
        started = self.store.sleep_started()
        sleep = button("Проснулся" if started else "Лёг спать", self.mark_sleep, "diaryAccent")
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

    def dashboard_streak(self, page):
        streak = diary_streak(self.store.db, self.today, demo=self.store.demo)
        card = panel(page, "streakCard")
        top = rows(card)
        top.addWidget(label(f"🔥 {day_count(streak.current)} подряд", "streakValue"), 1)
        top.addWidget(button("Сравнить с друзьями  ›", lambda: self.show_page(FRIENDS_PAGE), "diaryAction"))
        if streak.logged_today:
            message = "Запись за сегодня есть. Продолжайте завтра!"
        elif streak.current:
            message = "Добавьте запись за сегодня, чтобы сохранить огонёк."
        else:
            message = "Добавьте запись за сегодня, чтобы начать серию."
        card.addWidget(label(f"{message}  Личный рекорд: {day_count(streak.best)}.", "muted"))
        rating = diary_rating(self.store.db, self.today, demo=self.store.demo)
        card.addWidget(label(f"Рейтинг сегодня · {rating.today} / {DAILY_MAX}", "ratingValue"))
        card.addWidget(label(f"Шаги {rating.steps}/{POINTS_PER_GOAL} · Сон {rating.sleep}/{POINTS_PER_GOAL}"
                             f" · За неделю {rating.weekly}/{WEEKLY_MAX}", "muted"))

    def dashboard(self, page):
        hero = rows(panel(page, "hero"))
        heading = QVBoxLayout()
        heading.setSpacing(4)
        heading.addWidget(label(self.date_text(self.today), "heroDate"))
        heading.addWidget(label("Мой день", "title"))
        user = self.store.user()
        if self.store.demo:
            heading.addWidget(label("Привет, Ксюша!", "muted"))
        elif user:
            heading.addWidget(label(f"Привет, {user['name'].split()[0]}!", "muted"))
        hero.addLayout(heading, 1)
        hero.addWidget(button("Открыть дневник  ›", lambda: self.open_diary_day(self.today), "diaryAction"),
                       alignment=Qt.AlignmentFlag.AlignVCenter)
        self.dashboard_streak(page)
        settings = self.store.settings()
        data = self.store.series(self.today, self.today).get(self.today, {})
        page.addWidget(label("Показатели за сегодня", "section"))
        row = rows(page)
        for key, color in (("steps", "#86C5AE"), ("food", "#E6BB81"), ("sleep", "#BAA5DE")):
            card = panel(row, f"metric_{key}", action=lambda k=key: self.record(k, self.today))
            card.parentWidget().setAccessibleName(f"Открыть запись · {METRICS[key][0]}")
            goal = settings[key]
            value = data.get(key)
            header = rows(card)
            icon = QLabel()
            icon.setPixmap(diary_icon(key))
            header.addWidget(icon)
            header.addWidget(label(METRICS[key][0], "diaryMetric"), 1)
            header.addWidget(label("›", "cardArrow"))
            headline = "—" if value is None else number(round(value)) if key == "steps" else formatted(key, value)
            card.addWidget(label(headline, "value"))
            if value is None:
                card.addWidget(label("Нет записи", "muted"))
            if not goal:
                card.addWidget(button("Задать цель по калориям", lambda: self.settings(focus="food"), "diaryAction"))
                card.addStretch()
                continue
            card.addWidget(label(calorie_status(value, goal) if key == "food" and value is not None
                                 else f"Цель · {formatted(key, goal)}", "muted"))
            card.addStretch()
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(min(100, round((value or 0) / goal * 100)))
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; }}")
            card.addWidget(bar)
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
        bottom = rows(page)
        schedule = panel(bottom)
        heading = rows(schedule)
        heading.addWidget(label("План на сегодня", "section"), 1)
        summary = label("", "diaryBadge")
        heading.addWidget(summary)
        checks = []

        def update_summary():
            summary.setText(f"{sum(check.isChecked() for check in checks)} из {len(checks)}")

        for key, name, time in tasks:
            if states.get(key) == "moved":
                continue
            task = rows(schedule)
            check = QCheckBox(name)
            check.setChecked(states.get(key) == "done" or (key == "training" and "training" in data and key not in states))
            checks.append(check)
            check.toggled.connect(lambda done, k=key: self.store.set_task(self.today, k, "done" if done else "pending"))
            check.toggled.connect(update_summary)
            task.addWidget(check, 1)
            task.addWidget(label(time, "muted"))
        update_summary()
        missed = list(self.store.missed(self.today, settings["weekdays"]))
        if missed:
            schedule.addWidget(button(f"Перенести тренировку · {len(missed)}", lambda: self.reschedule_training(missed)))
        schedule.addStretch()
        hint = panel(bottom, "hint")
        hint.addWidget(label("Подсказки на сегодня", "section"))
        hint.addWidget(label(" ".join(hints) or "Цели по шагам и сну достигнуты."))
        hint.addStretch()
        self.dashboard_actions(page)

    def reschedule_training(self, missed):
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

        calendar = panel(page)
        dates = rows(calendar)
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
        dates.addWidget(button(f"Записи за день · {len(entries)}", lambda: self.details(entries), "diaryAction"))

        week = rows(calendar)
        monday = day - timedelta(days=day.weekday())
        sunday = monday + timedelta(days=6)
        recorded_days = self.store.series(monday, sunday)
        for offset in range(7):
            current = monday + timedelta(days=offset)
            has_records = bool(METRICS.keys() & recorded_days.get(current, {}).keys())
            marker = " •" if has_records else ""
            caption = self.date_text(current, "ddd")
            tile = button(f"{caption}\n{current.day}{marker}",
                          lambda checked, picked=current: self.change_date(picked), "weekDay")
            tile.setCheckable(True)
            tile.setChecked(current == day)
            status = "Есть записи" if has_records else "Нет записей"
            date_label = self.date_text(current, "dddd, d MMMM yyyy")
            tile.setToolTip(f"{date_label} · {status}")
            tile.setAccessibleName(f"{date_label}. {status}")
            week.addWidget(tile, 1)

        row = rows(page)
        for key in ("food", "sleep"):
            self.diary_card(row, key, day, entries, data)

        page.addWidget(label("Активность и самочувствие", "diarySection"))
        for group in (("steps", "training", "water"), ("energy", "mood")):
            row = rows(page)
            for key in group:
                self.diary_card(row, key, day, entries, data, compact=True)

        meals = self.store.previous_meals(day)
        actions = []
        if "Завтрак" in meals:
            actions.append(("Повторить завтрак", lambda: self.repeat("food", "Завтрак")))
            meals.remove("Завтрак")
        if meals:
            actions.append(("Повторить приём пищи", lambda: self.repeat_meal(meals)))
        if self.store.previous(day, "training"):
            actions.append(("Повторить тренировку", lambda: self.repeat("training")))
        if any(self.store.templates(kind) for kind in ("food", "training")):
            actions.append(("Из шаблона", self.apply_template))
        if actions:
            page.addWidget(label("Быстрые действия", "diarySection"))
            quick = rows(page)
            for title, action in actions:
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
        edit = lambda: self.record(key, day)
        card = panel(row, action=edit)
        card.parentWidget().setAccessibleName(f"Открыть запись · {METRICS[key][0]}")
        card.setSpacing(7)
        title = rows(card)
        icon = QLabel()
        icon.setPixmap(diary_icon(key))
        title.addWidget(icon)
        title.addWidget(label(METRICS[key][0], "diaryMetric"), 1)
        title.addWidget(label("›", "cardArrow"))
        value = data.get(key)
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
            heading = formatted(key, value) if value is not None else "—"

        if heading:
            role = "diaryValueSmall" if compact or key == "training" else "diaryValue"
            card.addWidget(label(heading, role if value is not None else "diaryZero"))
        targets = None
        if key == "food":
            settings = self.store.settings()
            goal = settings["food"]
            targets = saved_macro_targets(settings)
        if key == "food" and (value is not None or targets):
            macros = rows(card)
            actual = data["macros"][1:] if value is not None else (None,) * len(MACRO_LABELS)
            for index, (title, grams) in enumerate(zip(MACRO_LABELS, actual)):
                text = number(round(grams, 1)) if grams is not None else "—"
                if targets:
                    text += f" / {number(targets[index])}"
                macros.addWidget(label(f"{title}\n{text} г", "diaryMacro"), 1)
        elif detail:
            card.addWidget(label(detail, "diaryDetail"))
        if key == "food":
            if goal:
                goal_text = f"Цель · {formatted('food', goal)}"
                if value is not None:
                    goal_text = f"{calorie_status(value, goal)} · {goal_text.lower()}"
                card.addWidget(label(goal_text, "diaryDetail"))
            if targets:
                card.addWidget(label("Записано за день / дневная цель", "diaryDetail"))
        card.addStretch()
        if compact:
            return
        actions = rows(card)
        if key == "food":
            actions.addWidget(button("Открыть питание", edit, "diaryAccent"))
            actions.addWidget(button("Цель питания" if goal else "Задать цель",
                                     lambda: self.settings(focus="food"), "diaryAction"))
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

    def repeat_meal(self, meals):
        meal, ok = QInputDialog.getItem(self, "Повторить приём пищи", "Приём пищи", meals, editable=False)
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
        series, baseline = (self.store.series(*period) for period in (current, previous))
        goals = self.store.settings()
        summaries = summarize(series, baseline, goals)
        trainings = sum(kind == "training" for offset in range(7)
                        for _, kind, _ in self.store.entries(self.today - timedelta(days=offset)))
        coverage = f"{len(series)} из {self.days} дней с записями"
        insight = feedback(summaries, trainings, goals["training"], self.days)
        findings = observations(series)

        hero = panel(page, "analyticsHero")
        header = rows(hero)
        header.addWidget(label("Аналитика", "analyticsTitle"), 1)
        export_button = QPushButton("Сохранить отчёт")
        export_button.setObjectName("analyticsExport")
        export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(export_button, alignment=Qt.AlignmentFlag.AlignTop)
        hero.addWidget(label(
            f"{self.date_text(current[0], 'd MMM')} — {self.date_text(current[1], 'd MMM yyyy')} · {coverage}",
            "analyticsPeriod",
        ))
        controls = rows(hero)
        for days, name in ((7, "7 дней"), (30, "30 дней"), (90, "90 дней"), (365, "Год")):
            option = button(name, lambda checked, n=days: self.select_period(n), "analyticsRange")
            option.setCheckable(True)
            option.setChecked(days == self.days)
            controls.addWidget(option)
        controls.addStretch()

        cards = []
        for key in ("steps", "sleep"):
            item = summaries[key]
            value = f"{item.hits} из {item.count}" if item.count else "Нет записей"
            title = "Цель по шагам" if key == "steps" else "Цель по сну"
            target = formatted(key, goals[key])
            detail = f"Дней с результатом от {target} среди дней с записями"
            cards.append((title, value, detail if item.count else f"Личная цель · {target}"))
        cards.extend([
            ("Тренировки · 7 дней", f"{trainings} из {goals['training']}", "Записано в дневнике"),
            ("Калории в день", summaries["food"].value,
             f"Среднее по дням с записями · {summaries['food'].count}" if summaries["food"].count else "Нет записей о питании"),
        ])
        for index, (key, (title, value, detail)) in enumerate(zip(("steps", "sleep", "training", "food"), cards)):
            if index % 2 == 0:
                metrics = rows(page)
            card = panel(metrics, f"metric_{key}")
            heading = rows(card)
            icon = QLabel()
            icon.setPixmap(diary_icon(key))
            heading.addWidget(icon)
            heading.addWidget(label(title, "analyticsCardTitle"), 1)
            card.addWidget(label(value, "analyticsValue"))
            card.addWidget(label(detail, "muted"))
            card.addStretch()
        coach = panel(page, "analyticsCoach")
        heading = rows(coach)
        icon = QLabel()
        icon.setPixmap(diary_icon("energy"))
        heading.addWidget(icon)
        heading.addWidget(label(insight[0], "section"), 1)
        coach.addWidget(label(insight[1]))
        missed = list(self.store.missed(self.today, goals["weekdays"]))
        if missed:
            coach.addWidget(button("Перенести пропущенную тренировку", lambda: self.reschedule_training(missed), "diaryAccent"),
                            alignment=Qt.AlignmentFlag.AlignLeft)

        chart_box = panel(page)
        graph = self.analytics_chart(chart_box, current, series, goals, summaries[self.metric])
        self.analytics_calendar(page, current, series, goals)
        self.analytics_comparison(page, previous, summaries)
        notes = panel(page)
        notes.addWidget(label("Что заметно по записям", "section"))
        for finding in findings:
            notes.addWidget(label(finding, "muted"))
        export_button.clicked.connect(lambda: self.export_analytics(
            current, previous, coverage, cards, insight, summaries, findings, self.metric, graph,
        ))

    def analytics_comparison(self, page, previous, summaries):
        card = panel(page)
        card.addWidget(label("Сравнение периодов", "section"))
        card.addWidget(label(
            f"Предыдущий период · {previous[0]:%d.%m.%Y} — {previous[1]:%d.%m.%Y}", "muted"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(5)
        card.addLayout(grid)
        for column, title in enumerate(("Показатель", "Сейчас", "Раньше", "Разница")):
            grid.setColumnStretch(column, 1)
            grid.addWidget(label(title, "analyticsTableHead"), 0, column)
        for index, item in enumerate(summaries.values(), 1):
            for column, value in enumerate((item.title, item.value, item.previous, item.change)):
                cell = label(value, "analyticsTableCell" if index % 2 else "analyticsTableCellAlt")
                if column in (1, 2):
                    count = item.count if column == 1 else item.previous_count
                    cell.setToolTip(f"Дней с записями: {count}")
                grid.addWidget(cell, index, column)
        card.addWidget(label("Средние по дням с записями. Пропуски не входят в расчёт.", "muted"))

    def open_diary_day(self, day):
        self.day = day
        self.show_page(1)

    def select_calendar_metric(self, metric):
        self.calendar_metric = metric
        self.refresh()

    def analytics_calendar(self, page, current, series, goals):
        card = panel(page)
        header = rows(card)
        title = "Последние 7 дней" if self.days > 30 else "По дням"
        header.addWidget(label(title, "section"), 1)
        metrics = ("sleep", "steps")
        selector = QComboBox()
        for metric in metrics:
            selector.addItem(METRICS[metric][0], metric)
        selector.setCurrentIndex(metrics.index(self.calendar_metric))
        selector.currentIndexChanged.connect(lambda index: self.select_calendar_metric(metrics[index]))
        header.addWidget(selector)

        start = self.today - timedelta(days=6) if self.days > 30 else current[0]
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
            date_label = day.strftime("%d.%m")
            tile = button(f"{symbol}  {date_label}", lambda checked, d=day: self.open_diary_day(d), role)
            detail = formatted(self.calendar_metric, value) if value is not None else status
            title = f"{self.date_text(day, 'd MMMM yyyy')} · {detail}"
            tile.setToolTip(title + "\nОткрыть день в дневнике")
            tile.setAccessibleName(f"{title}. {status}" if value is not None else title)
            position = offset + start.weekday() if self.days == 30 else offset
            grid.addWidget(tile, position // 7 + int(self.days == 30), position % 7)
        card.addWidget(label("✓ Цель достигнута    ◐ Ниже цели    — Нет записи · Нажмите на день, чтобы открыть дневник", "muted"))

    def analytics_chart(self, chart, current, series, goals, summary):
        control = rows(chart)
        control.addWidget(label("Динамика", "section"), 1)
        combo = QComboBox()
        combo.setAccessibleName("Показатель на графике")
        keys = list(METRICS)
        for key in keys:
            combo.addItem(METRICS[key][0], key)
        combo.setCurrentIndex(keys.index(self.metric))
        combo.currentIndexChanged.connect(lambda i: self.select_metric(keys[i]))
        control.addWidget(combo)
        if not summary.count:
            chart.addWidget(label("За выбранный период по этому показателю записей нет.", "muted"))
            return None

        metric = self.metric
        metric_colors = {"steps": "#16865B", "sleep": "#795AB6", "training": "#227F91",
                         "food": "#B4762D", "energy": "#895D2B", "mood": "#AF537C", "water": "#277493"}
        color = metric_colors[metric]
        chart.addWidget(label(f"{summary.value} в среднем · дней с записями: {summary.count}", "muted"))
        values = [(day, data[metric]) for day, data in series.items() if metric in data]
        points = np.array([(day - current[0]).days for day, _ in values])
        heights = np.array([value for _, value in values])
        axis = pg.AxisItem("bottom")
        ticks = np.linspace(0, self.days - 1, min(7, self.days), dtype=int)
        axis.setTicks([[(int(i), (current[0] + timedelta(days=int(i))).strftime("%d.%m")) for i in ticks]])
        graph = pg.PlotWidget(background="#FFFFFF", axisItems={"bottom": axis})
        graph.setFixedHeight(270)
        graph.showGrid(x=False, y=True, alpha=.16)
        graph.setMouseEnabled(x=False, y=False)
        graph.getPlotItem().setMenuEnabled(False)
        graph.hideButtons()
        for side in ("left", "bottom"):
            graph.getAxis(side).setTextPen("#526273")
            graph.getAxis(side).setPen("#C7D9D1")
        graph.setLabel("left", METRICS[metric][1])
        goal = (goals.get(metric) or None) if metric != "training" else None
        muted = "#D5C6EA" if metric == "sleep" else "#A5D4BE"
        colors = [muted if metric in ("steps", "sleep") and value < goal else color for value in heights]
        graph.addItem(pg.BarGraphItem(x=points, height=heights, width=.68, brushes=colors, pen=None))
        graph.addItem(pg.ScatterPlotItem(
            x=points, y=heights, size=8, brush=color, pen=None, hoverable=True,
            hoverSize=12, hoverBrush=color, hoverPen=pg.mkPen("#FFFFFF", width=2),
            data=[f"{day:%d.%m.%Y} · {formatted(metric, value)}" for day, value in values],
            tip=lambda x, y, info: info,
        ))
        if goal is not None:
            graph.addLine(y=goal, pen=pg.mkPen("#A57436", width=1, style=Qt.PenStyle.DashLine))
        graph.setXRange(-.6, self.days - .4, padding=0)
        graph.setYRange(0, max(1, heights.max(), goal or 0) * 1.14, padding=0)
        chart.addWidget(graph)
        if goal is not None:
            note = f"Пунктир · личная цель ({formatted(metric, goal)})"
            graph.setToolTip(note)
            chart.addWidget(label(note, "muted"))
        return graph

    def export_analytics(self, current, previous, coverage, cards, insight, summaries, findings, metric, graph):
        suffix = "-демо" if self.store.demo else ""
        name, _ = QFileDialog.getSaveFileName(self, "Сохранить отчёт", f"LifeBalance-{self.today}{suffix}.html",
                                             "Отчёт для браузера (*.html)")
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() not in (".html", ".htm"):
            path = path.with_suffix(".html")
        chart_base64 = ""
        if graph is not None:
            buffer = QBuffer()
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            if graph.grab().save(buffer, "PNG"):
                chart_base64 = b64encode(bytes(buffer.data())).decode("ascii")
            buffer.close()
        document = report_html(current, previous, coverage, self.store.demo, cards,
                               insight, summaries, findings, METRICS[metric][0], chart_base64,
                               graph.toolTip() if graph is not None else "")
        try:
            path.write_text(document, encoding="utf-8")
        except OSError as error:
            QMessageBox.warning(self, "Ошибка сохранения отчёта", str(error))
            return
        self.statusBar().showMessage(f"Отчёт сохранён · {path.name}", 5000)
