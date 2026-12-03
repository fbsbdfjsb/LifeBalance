from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QVBoxLayout)

from .dialogs import Form, NutritionPlan, Settings, preference_hero


class AuthCard(QFrame):
    error_shown = pyqtSignal()

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumWidth(390)
        self.setMaximumWidth(460)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(26, 22, 26, 22)
        self.body.setSpacing(9)
        brand = QLabel("LifeBalance")
        brand.setObjectName("brand")
        logo = QPixmap(str(Path(__file__).with_name("assets") / "lifebalance-logo.png"))
        if not logo.isNull():
            brand.setPixmap(logo.scaledToWidth(180, Qt.TransformationMode.SmoothTransformation))
            brand.setAccessibleName("LifeBalance")
        self.body.addWidget(brand)
        heading = QLabel(title)
        heading.setObjectName("section")
        self.body.addWidget(heading)
        self.body.addSpacing(5)

    def add_field(self, caption, field):
        label = QLabel(caption)
        label.setBuddy(field)
        field.setAccessibleName(caption)
        self.body.addWidget(label)
        self.body.addWidget(field)

    def add_actions(self, caption, submit, question, link, switch):
        self.error = QLabel()
        self.error.setObjectName("signInError")
        self.error.setWordWrap(True)
        self.error.hide()
        self.body.addWidget(self.error)
        primary = QPushButton(caption)
        primary.setObjectName("primary")
        primary.clicked.connect(submit)
        self.body.addWidget(primary)
        footer = QHBoxLayout()
        footer.addStretch()
        footer.addWidget(QLabel(question))
        action = QPushButton(link)
        action.setObjectName("signInLink")
        action.setCursor(Qt.CursorShape.PointingHandCursor)
        action.clicked.connect(switch)
        footer.addWidget(action)
        footer.addStretch()
        self.body.addLayout(footer)

    def show_error(self, message):
        self.error.setText(message)
        self.error.show()
        self.error_shown.emit()


class Registration(AuthCard):
    registered = pyqtSignal()
    back_to_sign_in = pyqtSignal()

    def __init__(self, store, parent=None):
        super().__init__("Создание аккаунта", parent)
        self.store = store
        self.name = QLineEdit()
        self.name.setMaxLength(100)
        self.name.setPlaceholderText("Как к вам обращаться")
        self.email = QLineEdit()
        self.email.setMaxLength(254)
        self.email.setPlaceholderText("name@example.com")
        self.password = QLineEdit()
        self.confirmation = QLineEdit()
        for field in (self.password, self.confirmation):
            field.setMaxLength(128)
            field.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("От 8 до 128 символов")
        self.confirmation.setPlaceholderText("Введите пароль ещё раз")
        for text, field in (("Имя", self.name), ("Электронная почта", self.email),
                            ("Пароль", self.password), ("Повтор пароля", self.confirmation)):
            self.add_field(text, field)
        self.show_password = QCheckBox("Показать пароли")
        self.show_password.toggled.connect(self.toggle_passwords)
        self.body.addWidget(self.show_password)
        self.add_actions("Далее", self.submit, "Уже есть аккаунт?", "Войти",
                         lambda: self.back_to_sign_in.emit())
        self.confirmation.returnPressed.connect(self.submit)

    def toggle_passwords(self, visible):
        mode = QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        self.password.setEchoMode(mode)
        self.confirmation.setEchoMode(mode)

    def submit(self):
        credentials = (self.name.text(), self.email.text(), self.password.text(), self.confirmation.text())
        try:
            self.store.validate_registration(*credentials)
        except ValueError as error:
            self.show_error(str(error))
            return
        self.error.hide()
        preferences = self.store.registration_settings()
        nutrition = NutritionPlan(self, onboarding=True)
        if nutrition.exec() == QDialog.DialogCode.Accepted:
            preferences.update(food=nutrition.plan["calories"], macro_targets=nutrition.plan)
        dialog = Settings(preferences, self, onboarding=True)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self.store.register_user(*credentials, preferences=dialog.data())
        except ValueError as error:
            self.show_error(str(error))
            return
        self.password.clear()
        self.confirmation.clear()
        self.registered.emit()


class SignIn(AuthCard):
    signed_in = pyqtSignal()
    create_account = pyqtSignal()
    demo_requested = pyqtSignal()

    def __init__(self, store, parent=None):
        super().__init__("Вход в аккаунт", parent)
        self.store = store
        self.email = QLineEdit()
        self.email.setMaxLength(254)
        self.email.setPlaceholderText("name@example.com")
        self.password = QLineEdit()
        self.password.setMaxLength(128)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        for caption, field in (("Электронная почта", self.email), ("Пароль", self.password)):
            self.add_field(caption, field)
        show = QCheckBox("Показать пароль")
        show.toggled.connect(lambda visible: self.password.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password))
        self.body.addWidget(show)
        self.email.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self.submit)
        self.add_actions("Войти", self.submit, "Нет аккаунта?", "Зарегистрироваться",
                         lambda: self.create_account.emit())
        demo = QPushButton("Открыть демо без аккаунта")
        demo.setObjectName("diaryAccent")
        demo.clicked.connect(self.demo_requested.emit)
        self.body.addWidget(demo)

    def submit(self):
        if not self.email.text().strip() or not self.password.text():
            self.show_error("Введите электронную почту и пароль.")
            return
        try:
            self.store.sign_in(self.email.text(), self.password.text())
        except ValueError as error:
            self.show_error(str(error))
            self.password.selectAll()
            return
        self.password.clear()
        self.signed_in.emit()


class EditProfile(Form):
    def __init__(self, store, user, parent=None):
        super().__init__("Редактирование профиля", parent)
        self.store = store
        self.name = QLineEdit(user["name"])
        self.name.setMaxLength(100)
        self.email = QLineEdit(user["email"])
        self.email.setMaxLength(254)
        self.password = QLineEdit()
        self.password.setMaxLength(128)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.form.addRow("Имя", self.name)
        self.form.addRow("Электронная почта", self.email)
        self.form.addRow("Пароль профиля", self.password)
        self.buttons(self.submit)

    def submit(self):
        try:
            self.store.update_profile(self.name.text(), self.email.text(), self.password.text())
        except ValueError as error:
            QMessageBox.warning(self, "Проверьте данные", str(error))
            return
        self.password.clear()
        self.accept()
