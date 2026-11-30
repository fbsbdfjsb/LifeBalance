from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox, QFrame, QLabel, QLineEdit, QMessageBox, QVBoxLayout

from .dialogs import Form


class Registration(Form):
    def __init__(self, store, parent=None):
        super().__init__("Регистрация в LifeBalance", parent)
        self.store = store
        self.setMinimumWidth(520)
        self.outer.setContentsMargins(24, 24, 24, 24)
        self.outer.setSpacing(16)
        self.form.setSpacing(12)
        brand = QLabel("LifeBalance")
        brand.setObjectName("brand")
        self.outer.insertWidget(0, brand)
        title = QLabel("Регистрация")
        title.setObjectName("section")
        self.outer.insertWidget(1, title)
        description = QLabel("Создайте личный профиль для своего дневника здоровья.")
        description.setWordWrap(True)
        description.setObjectName("muted")
        self.outer.insertWidget(2, description)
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
            self.form.addRow(text, field)
        self.show_password = QCheckBox("Показать пароли")
        self.show_password.toggled.connect(self.toggle_passwords)
        self.form.addRow("", self.show_password)
        note = QLabel("Профиль сохраняется только на этом компьютере. "
                      "Письмо с подтверждением не отправляется.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        self.outer.addWidget(note)
        self.buttons(self.submit, auto_default=False, save_text="Зарегистрироваться")
        self.name.setFocus()

    def toggle_passwords(self, visible):
        mode = QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        self.password.setEchoMode(mode)
        self.confirmation.setEchoMode(mode)

    def submit(self):
        try:
            self.store.register_user(self.name.text(), self.email.text(),
                                     self.password.text(), self.confirmation.text())
        except ValueError as error:
            QMessageBox.warning(self, "Проверьте данные", str(error))
            return
        self.password.clear()
        self.confirmation.clear()
        self.accept()


class Profile(QFrame):
    def __init__(self, user, parent):
        super().__init__(parent)
        self.setObjectName("hint")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(6)
        self.fields = {}
        for key, title in (("name", "Имя"), ("email", "Электронная почта")):
            caption = QLabel(title)
            caption.setObjectName("muted")
            caption.setWordWrap(True)
            layout.addWidget(caption)
            value = QLabel()
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            value.setMinimumWidth(0)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(value)
            self.fields[key] = value
        self.set_user(user)

    def set_user(self, user):
        for key, field in self.fields.items():
            field.setText(user.get(key, ""))
