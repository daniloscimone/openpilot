import base64
import json
import sys

from PySide6.QtCore import QBuffer, QIODevice, QProcess, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPalette, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .design import TOKENS
from .desktop_visual import create_visual


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("openpilot.")
        self.resize(1020, 720)
        self.status = {}
        self._requests = {}
        self._buffer = b""
        self._id = 0
        self._confirmation = None
        self._closing = False
        self.visual_state = "IDLE"
        self.visual_steps = []
        self._step_id = 0
        self.dashboard_period = "today"
        self.current_action = {}
        self.last_context = {}
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.home_ui()
        self.workspace_ui()
        self.live_ui()
        self.provider_ui()
        self.history_ui()
        self.settings_ui()
        self.inspect_ui()
        self.attachments_ui()
        self.database_ui()
        self.setAcceptDrops(True)
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.errorOccurred.connect(lambda _: self.show_status("Connessione all’agente interrotta."))
        self.process.finished.connect(self.disconnected)
        worker_args = ["--ipc-worker"] if getattr(sys, "frozen", False) else ["-m", "openpilot.ipc"]
        self.process.start(sys.executable, worker_args)
        self.rpc("system.hello", callback=self.update_state)
        self.rpc("settings.get", callback=self.load_settings)
        self.stop_shortcut = QShortcut(QKeySequence("Escape"), self)
        self.stop_shortcut.activated.connect(lambda: self.rpc("agent.stop"))
        self.palette_shortcut = QShortcut(QKeySequence("Ctrl+P"), self)
        self.palette_shortcut.activated.connect(self.command_palette)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(900)
        self.refresh_timer.timeout.connect(self.preview_frame)

    def box(self, name):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        self.tabs.addTab(widget, name)
        return layout

    def button(self, name, callback, owner):
        button = QPushButton(name)
        button.clicked.connect(callback)
        owner.addWidget(button)
        return button

    def home_ui(self):
        layout = self.box("Home")
        self.visual = create_visual(self)
        if self.visual:
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self.visual)
            self.visual.bridge.period_selected.connect(self.set_period)
            self.visual.bridge.workspace_requested.connect(lambda: self.tabs.setCurrentIndex(1))
            self.visual.bridge.objective_submitted.connect(self.start_from_home)
            self.visual.bridge.stop_requested.connect(lambda: self.rpc("agent.stop"))
            self.visual.bridge.palette_requested.connect(self.command_palette)
        else:
            heading = QLabel("openpilot")
            heading.setStyleSheet("font-size: 40px; font-weight: 650;")
            layout.addWidget(heading)
            layout.addWidget(QLabel("Your computer. Your agent."))
            self.button("Area di lavoro", lambda: self.tabs.setCurrentIndex(1), layout)
            self.button("Aggiorna statistiche", self.refresh_dashboard, layout)
            self.dashboard_summary = QPlainTextEdit()
            self.dashboard_summary.setReadOnly(True)
            layout.addWidget(self.dashboard_summary, 1)

    def set_period(self, period):
        self.dashboard_period = period
        self.refresh_dashboard()

    def refresh_dashboard(self):
        self.rpc("dashboard.stats", {"period": self.dashboard_period}, self.show_dashboard)

    def show_dashboard(self, response):
        if response["period"] != self.dashboard_period:
            return
        if self.visual:
            self.visual.update_data({"stats": response})
        else:
            header = f"Sessioni  {response['sessions']}\nCompletate  {response['completed']}\nFallite  {response['failed']}"
            self.dashboard_summary.setPlainText(
                header + f"\nAzioni verificate  {response['verified']}\nToken riportati  {response['tokens']}"
            )

    def start_from_home(self, goal):
        if self.status.get("busy"):
            return
        self.goal.setPlainText(goal)
        self.start()

    def command_palette(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Comandi")
        dialog.resize(480, 360)
        layout = QVBoxLayout(dialog)
        query = QLineEdit()
        query.setPlaceholderText("Cerca un comando")
        items = QListWidget()
        layout.addWidget(query)
        layout.addWidget(items, 1)
        commands = {
            "/dashboard": lambda: (self.tabs.setCurrentIndex(0), self.refresh_dashboard()),
            "/app": lambda: (self.tabs.setCurrentIndex(1), self.rpc("desktop.windows", callback=self.show_windows)),
            "/screen": lambda: (self.tabs.setCurrentIndex(2), self.preview_toggle.setChecked(True)),
            "/model": lambda: self.tabs.setCurrentIndex(3),
            "/sessions": lambda: (self.tabs.setCurrentIndex(4), self.rpc("sessions.list", callback=self.show_history)),
            "/permissions": lambda: (self.tabs.setCurrentIndex(5), self.rpc("agent.status", callback=self.show_settings)),
            "/animations": lambda: self.tabs.setCurrentIndex(5),
            "/context": lambda: (self.tabs.setCurrentIndex(6), self.refresh_inspector("context.get")),
            "/skills": lambda: (self.tabs.setCurrentIndex(6), self.refresh_inspector("skills.list")),
            "/mcp": lambda: (self.tabs.setCurrentIndex(6), self.refresh_inspector("mcp.list")),
            "/terminal": lambda: (self.tabs.setCurrentIndex(6), self.refresh_inspector("terminal.status")),
            "/attach": lambda: (self.tabs.setCurrentIndex(7), self.choose_attachments()),
            "/database": lambda: self.tabs.setCurrentIndex(8),
            "/stop": lambda: self.rpc("agent.stop"),
        }
        descriptions = {
            "/dashboard": "Statistiche", "/app": "Seleziona una finestra", "/screen": "Vista live",
            "/model": "Modelli AI", "/sessions": "Sessioni", "/permissions": "Autorizzazioni",
            "/animations": "Impostazioni di movimento", "/context": "Contesto",
            "/skills": "Skill disponibili", "/mcp": "Server locali", "/terminal": "Processi",
            "/attach": "Allega file", "/database": "Database SQLite", "/stop": "Interrompi l’agente",
        }

        def filter_commands(value):
            items.clear()
            # Match typed characters in order against each name and description.
            for name, label in descriptions.items():
                haystack = iter((name + " " + label).casefold())
                if all(char in haystack for char in iter(value.casefold())):
                    items.addItem(f"{name}  {label}")
            items.setCurrentRow(0)

        def apply():
            chosen = items.currentItem()
            if chosen:
                dialog.accept()
                commands[chosen.text().split()[0]]()

        query.textChanged.connect(filter_commands)
        query.returnPressed.connect(apply)
        items.itemActivated.connect(lambda _: apply())
        down = QShortcut(QKeySequence("Down"), query)
        down.activated.connect(lambda: items.setCurrentRow(min(items.count() - 1, items.currentRow() + 1)))
        up = QShortcut(QKeySequence("Up"), query)
        up.activated.connect(lambda: items.setCurrentRow(max(0, items.currentRow() - 1)))
        filter_commands("")
        query.setFocus()
        dialog.exec()

    def workspace_ui(self):
        layout = self.box("Area di lavoro")
        heading = QLabel("openpilot.")
        heading.setStyleSheet("font-size: 27px; font-weight: 600;")
        layout.addWidget(heading)
        self.agent_state = QLabel("Connessione all’agente…")
        layout.addWidget(self.agent_state)
        targets = QFormLayout()
        self.mode = QComboBox()
        self.mode.addItems(["hybrid", "browser", "desktop", "coding"])
        targets.addRow("Modalità", self.mode)
        self.window_picker = QComboBox()
        row = QHBoxLayout()
        row.addWidget(self.window_picker, 1)
        self.button("Cerca finestre", lambda: self.rpc("desktop.windows", callback=self.show_windows), row)
        targets.addRow("Finestra autorizzata", row)
        self.monitor_picker = QComboBox()
        row = QHBoxLayout()
        row.addWidget(self.monitor_picker, 1)
        self.button("Cerca monitor", lambda: self.rpc("desktop.monitors", callback=self.show_monitors), row)
        targets.addRow("Monitor autorizzato", row)
        self.browser = QLineEdit()
        self.browser.setPlaceholderText("http://127.0.0.1:8000")
        row = QHBoxLayout()
        row.addWidget(self.browser, 1)
        self.button("Apri browser", lambda: self.rpc("browser.open", {"url": self.browser.text()}, self.update_state), row)
        targets.addRow("Browser dedicato", row)
        self.workspace = QLineEdit()
        self.workspace.setPlaceholderText("/percorso/assoluto")
        targets.addRow("Workspace autorizzato", self.workspace)
        layout.addLayout(targets)
        self.cloud = QCheckBox("Consenti al provider cloud di ricevere il contesto di questa sessione")
        layout.addWidget(self.cloud)
        self.auto = QCheckBox("Esecuzione automatica")
        self.auto.setChecked(True)
        layout.addWidget(self.auto)
        self.goal = QPlainTextEdit()
        self.goal.setPlaceholderText("Cosa vuoi fare con il computer?")
        self.goal.setMaximumHeight(78)
        layout.addWidget(self.goal)
        controls = QHBoxLayout()
        self.button("Avvia", self.start, controls)
        self.button("Pausa", lambda: self.rpc("agent.pause"), controls)
        self.button("Riprendi", lambda: self.rpc("agent.resume"), controls)
        self.button("Stop", lambda: self.rpc("agent.stop"), controls)
        self.preview_toggle = QCheckBox("Anteprima schermo")
        self.preview_toggle.toggled.connect(self.toggle_preview)
        controls.addWidget(self.preview_toggle)
        layout.addLayout(controls)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.preview = QLabel("Anteprima")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumWidth(260)
        self.preview.setMinimumHeight(150)
        split.addWidget(self.preview)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(800)
        split.addWidget(self.output)
        split.setSizes([410, 460])
        layout.addWidget(split, 1)

    def live_ui(self):
        layout = self.box("Vista live")
        row = QHBoxLayout()
        self.live_context = QLabel("Seleziona una sorgente nell’area di lavoro.")
        self.live_context.setWordWrap(True)
        row.addWidget(self.live_context, 1)
        self.button("Attiva anteprima", lambda: self.preview_toggle.setChecked(True), row)
        self.button("Stop", lambda: self.rpc("agent.stop"), row)
        layout.addLayout(row)
        self.live_preview = QLabel("Anteprima")
        self.live_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.live_preview.setMinimumSize(300, 250)
        layout.addWidget(self.live_preview, 1)

    def inspect_ui(self):
        layout = self.box("Contesto")
        row = QHBoxLayout()
        for title, method in (("Dati osservati", "context.get"), ("File", "workspace.list"),
                              ("Processi", "terminal.status"), ("Skill", "skills.list"), ("MCP", "mcp.list")):
            self.button(title, lambda checked=False, name=method: self.refresh_inspector(name), row)
        layout.addLayout(row)
        self.inspector = QPlainTextEdit()
        self.inspector.setReadOnly(True)
        layout.addWidget(self.inspector, 1)

    def refresh_inspector(self, method):
        self.rpc(method, callback=lambda value: self.inspector.setPlainText(
            json.dumps(value, ensure_ascii=False, indent=2)))

    def attachments_ui(self):
        layout = self.box("Allegati")
        row = QHBoxLayout()
        self.button("Aggiungi file", self.choose_attachments, row)
        self.button("Incolla immagine", self.clipboard_attachment, row)
        self.button("Rimuovi", self.remove_attachment, row)
        self.button("Formati", lambda: self.rpc("formats.list", callback=self.show_attachment_text), row)
        layout.addLayout(row)
        self.attached = QComboBox()
        self.attached.currentIndexChanged.connect(self.refresh_attachment_preview)
        layout.addWidget(self.attached)
        panes = QSplitter(Qt.Orientation.Horizontal)
        self.attachment_image = QLabel("Anteprima")
        self.attachment_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.attachment_image.setMinimumSize(200, 200)
        self.attachment_text = QPlainTextEdit()
        self.attachment_text.setReadOnly(True)
        panes.addWidget(self.attachment_image)
        panes.addWidget(self.attachment_text)
        layout.addWidget(panes, 1)

    def choose_attachments(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Allega file")
        for path in paths[:6]:
            self.rpc("attachments.add", {"path": path}, self.attachment_added)

    def clipboard_attachment(self):
        image = QApplication.clipboard().image()
        if image.isNull():
            self.output.appendPlainText("Gli appunti non contengono un’immagine.")
            return
        image = image.scaled(1440, 1440, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        self.rpc("attachments.add", {"name": "clipboard.png",
                 "content": bytes(buffer.data().toBase64()).decode()}, self.attachment_added)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and all(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if not event.mimeData().hasUrls():
            return
        files = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if files:
            self.tabs.setCurrentIndex(7)
            for path in files[:6]:
                self.rpc("attachments.add", {"path": path}, self.attachment_added)
            event.acceptProposedAction()

    def attachment_added(self, item):
        self.cloud.setChecked(False)
        self.attached.addItem(f"{item['name']} · {item['mime']}", item["id"])
        self.attached.setCurrentIndex(self.attached.count() - 1)
        self.rpc("agent.status", callback=self.update_state)

    def show_attachment_text(self, value):
        self.attachment_text.setPlainText(json.dumps(value, ensure_ascii=False, indent=2))

    def refresh_attachment_preview(self, _):
        ident = self.attached.currentData()
        if ident:
            self.rpc("attachments.preview", {"id": ident}, self.paint_attachment)
        else:
            self.attachment_image.clear()
            self.attachment_text.clear()

    def paint_attachment(self, result):
        image = QPixmap()
        if result.get("png") and image.loadFromData(base64.b64decode(result["png"])):
            self.attachment_image.setPixmap(image.scaled(self.attachment_image.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                         Qt.TransformationMode.SmoothTransformation))
        else:
            self.attachment_image.clear()
        self.show_attachment_text({key: value for key, value in result.items() if key != "png"})

    def remove_attachment(self):
        ident = self.attached.currentData()
        if ident:
            index = self.attached.currentIndex()
            self.rpc("attachments.remove", {"id": ident}, lambda _: self.attached.removeItem(index))

    def database_ui(self):
        layout = self.box("Database")
        row = QHBoxLayout()
        self.connection_label = QLabel("SQLite · Nessuna connessione")
        row.addWidget(self.connection_label, 1)
        self.button("Connetti file", self.choose_database, row)
        self.button("Playground", lambda: self.rpc("database.playground", callback=self.database_connected), row)
        self.button("Disconnetti", lambda: self.rpc("database.disconnect", callback=self.database_closed), row)
        layout.addLayout(row)
        self.database_sql = QPlainTextEdit()
        self.database_sql.setPlaceholderText("SELECT …")
        self.database_sql.setMaximumHeight(120)
        layout.addWidget(self.database_sql)
        controls = QHBoxLayout()
        self.button("Esegui lettura", lambda: self.database_query("database.query"), controls)
        self.button("Spiega piano", lambda: self.database_query("database.explain"), controls)
        self.button("Interrompi query", lambda: self.rpc("database.cancel"), controls)
        self.query_status = QLabel("")
        controls.addWidget(self.query_status, 1)
        layout.addLayout(controls)
        panes = QSplitter(Qt.Orientation.Horizontal)
        self.database_schema = QPlainTextEdit()
        self.database_schema.setReadOnly(True)
        self.database_results = QTableWidget()
        panes.addWidget(self.database_schema)
        panes.addWidget(self.database_results)
        panes.setSizes([360, 600])
        layout.addWidget(panes, 1)

    def choose_database(self):
        path, _ = QFileDialog.getOpenFileName(self, "Autorizza file SQLite", "", "SQLite (*.sqlite *.sqlite3 *.db);;Tutti i file (*)")
        if path:
            self.rpc("database.connect", {"path": path}, self.database_connected)

    def database_connected(self, value):
        self.connection_label.setText(f"SQLite · {value['name']} · Sola lettura")
        self.cloud.setChecked(False)
        self.rpc("database.schema", callback=lambda result:
                 self.database_schema.setPlainText(json.dumps(result, ensure_ascii=False, indent=2)))
        self.rpc("agent.status", callback=self.update_state)

    def database_closed(self, _):
        self.connection_label.setText("SQLite · Nessuna connessione")
        self.database_schema.clear()
        self.database_results.setRowCount(0)
        self.query_status.clear()
        self.rpc("agent.status", callback=self.update_state)

    def database_query(self, method):
        self.rpc(method, {"sql": self.database_sql.toPlainText()}, self.set_query_result)

    def set_query_result(self, value):
        self.database_results.setColumnCount(len(value["columns"]))
        self.database_results.setHorizontalHeaderLabels(value["columns"])
        self.database_results.setRowCount(len(value["rows"]))
        for y, row in enumerate(value["rows"]):
            for x, cell in enumerate(row):
                item = QTableWidgetItem("NULL" if cell is None else str(cell))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.database_results.setItem(y, x, item)
        plus = "+" if value["truncated"] else ""
        self.query_status.setText(f"{len(value['rows'])}{plus} righe · {value['elapsed_seconds']} s")

    def provider_ui(self):
        layout = self.box("Modelli AI")
        form = QFormLayout()
        self.provider = QComboBox()
        self.provider.addItems(["ollama", "openai", "anthropic", "gemini", "openrouter", "compatible"])
        self.model = QLineEdit()
        self.endpoint = QLineEdit()
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.vision = QCheckBox("Configura modello visivo separato")
        form.addRow("Provider", self.provider)
        form.addRow("Modello", self.model)
        form.addRow("Endpoint personalizzato", self.endpoint)
        form.addRow("Chiave API", self.api_key)
        form.addRow(self.vision)
        layout.addLayout(form)
        row = QHBoxLayout()
        self.button("Salva", self.save_provider, row)
        self.button("Elenca modelli", lambda: self.rpc("provider.models", {"vision": self.vision.isChecked()}, self.show_provider), row)
        self.button("Test connessione", lambda: self.provider_test(False), row)
        self.button("Test visione", lambda: self.provider_test(True), row)
        layout.addLayout(row)
        self.provider_result = QPlainTextEdit()
        self.provider_result.setReadOnly(True)
        layout.addWidget(self.provider_result, 1)

    def history_ui(self):
        layout = self.box("Cronologia")
        self.button("Aggiorna", lambda: self.rpc("sessions.list", callback=self.show_history), layout)
        self.history = QPlainTextEdit()
        self.history.setReadOnly(True)
        layout.addWidget(self.history, 1)

    def settings_ui(self):
        layout = self.box("Impostazioni")
        row = QHBoxLayout()
        self.button("Diagnostica", lambda: self.rpc("system.doctor", callback=self.show_settings), row)
        self.button("Revoca accesso", lambda: self.rpc("scope.revoke", callback=self.update_state), row)
        layout.addLayout(row)
        form = QFormLayout()
        self.theme_setting = QComboBox()
        self.theme_setting.addItems(["dark", "light", "contrast", "system"])
        self.motion_profile = QComboBox()
        self.motion_profile.addItems(["minimal", "balanced", "cinematic", "off"])
        self.reduced_motion = QCheckBox("Riduci movimento")
        self.startup_motion = QCheckBox("Anima il logo all’avvio")
        self.show_pilot = QCheckBox("Mostra Pilot Core")
        self.dashboard_motion = QCheckBox("Anima la dashboard")
        self.motion_speed = QDoubleSpinBox()
        self.motion_speed.setRange(0.25, 2)
        self.motion_speed.setSingleStep(0.25)
        form.addRow("Tema", self.theme_setting)
        form.addRow("Animazioni", self.motion_profile)
        form.addRow(self.reduced_motion)
        form.addRow(self.startup_motion)
        form.addRow(self.show_pilot)
        form.addRow(self.dashboard_motion)
        form.addRow("Velocità", self.motion_speed)
        layout.addLayout(form)
        self.button("Applica aspetto", self.save_appearance, layout)
        self.settings_view = QPlainTextEdit()
        self.settings_view.setReadOnly(True)
        self.settings_view.setPlainText("La conferma per gli invii definitivi è attiva.\n"
                                        "L’agente mantiene la cronologia sul computer.")
        layout.addWidget(self.settings_view, 1)

    def save_appearance(self):
        self.rpc("settings.set", {
            "theme": self.theme_setting.currentText(), "animations": self.motion_profile.currentText(),
            "reduced_motion": self.reduced_motion.isChecked(), "startup_animation": self.startup_motion.isChecked(),
            "pilot_core": self.show_pilot.isChecked(), "motion_speed": self.motion_speed.value(),
            "dashboard_animation": self.dashboard_motion.isChecked(),
        }, self.update_state)

    def apply_theme(self, name):
        palette = QPalette()
        if name == "system":
            QApplication.instance().setPalette(palette)
            return
        colors = TOKENS.get(name, TOKENS["dark"])
        roles = {"Window": "background", "WindowText": "textPrimary", "Base": "surface",
                 "AlternateBase": "surfaceSecondary", "Text": "textPrimary", "Button": "surfaceSecondary",
                 "ButtonText": "textPrimary", "Highlight": "info", "HighlightedText": "background",
                 "PlaceholderText": "textSecondary"}
        for role, color in roles.items():
            palette.setColor(getattr(QPalette.ColorRole, role), QColor(colors[color]))
        QApplication.instance().setPalette(palette)

    def load_settings(self, settings):
        self.theme_setting.setCurrentText(settings["theme"])
        self.motion_profile.setCurrentText(settings["animations"])
        self.reduced_motion.setChecked(settings["reduced_motion"])
        self.startup_motion.setChecked(settings["startup_animation"])
        self.show_pilot.setChecked(settings["pilot_core"])
        self.dashboard_motion.setChecked(settings["dashboard_animation"])
        self.motion_speed.setValue(settings["motion_speed"])
        self.apply_theme(settings["theme"])
        provider = settings["reasoning"]
        self.provider.setCurrentText(provider["provider"])
        self.model.setText(provider["model"])
        self.endpoint.setText(provider["endpoint"])

    def show_history(self, result):
        self.history.setPlainText(json.dumps(result, ensure_ascii=False, indent=2))

    def show_provider(self, result):
        self.provider_result.setPlainText(json.dumps(result, ensure_ascii=False, indent=2))

    def show_settings(self, result):
        self.settings_view.setPlainText(json.dumps(result, ensure_ascii=False, indent=2))

    def save_provider(self):
        secret = self.api_key.text()
        self.api_key.clear()
        self.rpc("provider.set", {"config": {"provider": self.provider.currentText(),
                 "model": self.model.text(), "endpoint": self.endpoint.text()},
                 "secret": secret, "vision": self.vision.isChecked()}, self.update_state)

    def provider_test(self, image):
        self.rpc("provider.test", {"image": image, "vision": self.vision.isChecked()}, self.show_provider)

    def show_windows(self, windows):
        self.window_picker.clear()
        self.window_picker.addItem("Nessuna", None)
        for item in windows:
            self.window_picker.addItem(f"{item['app']} · {item['title'] or item['id']}", item["id"])

    def show_monitors(self, monitors):
        self.monitor_picker.clear()
        self.monitor_picker.addItem("Nessuno", None)
        for item in monitors:
            self.monitor_picker.addItem(f"{item['id']} · {item['width']} × {item['height']}", item["id"])

    def current_scope(self):
        window = self.window_picker.currentData()
        return {"mode": self.mode.currentText(), "workspace": self.workspace.text().strip() or None,
                "window": window, "monitor": self.monitor_picker.currentData() if window is None else None,
                "cloud_context": self.cloud.isChecked(), "auto_execute": self.auto.isChecked(),
                "preview": self.preview_toggle.isChecked()}

    def start(self):
        goal = self.goal.toPlainText()
        self.rpc("scope.set", self.current_scope(),
                 lambda _: self.rpc("agent.start", {"objective": goal}))

    def toggle_preview(self, enabled):
        if enabled:
            self.rpc("scope.set", self.current_scope(), lambda _: self.refresh_timer.start())
        else:
            self.refresh_timer.stop()
            self.preview.clear()
            self.preview.setText("Anteprima")
            self.live_preview.clear()
            self.live_preview.setText("Anteprima")

    def preview_frame(self):
        if self.preview_toggle.isChecked():
            self.rpc("context.screen", callback=self.paint_preview, silent=True)

    def paint_preview(self, result):
        if not self.preview_toggle.isChecked() or not result.get("png"):
            return
        png = base64.b64decode(result["png"])
        image = QPixmap()
        if image.loadFromData(png):
            selected = (self.current_action.get("target") or {}).get("element")
            for label in (self.preview, self.live_preview):
                render = image.scaled(label.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                if label == self.live_preview and result.get("point_source") == "browser":
                    painter = QPainter(render)
                    try:
                        for entry in result.get("elements", []):
                            box = entry.get("bounds")
                            if not box:
                                continue
                            painter.setPen(QPen(QColor("#E3BA71" if entry["ref"] == selected else "#9BBBE0"),
                                                2 if entry["ref"] == selected else 1))
                            x, y, width, height = box
                            painter.drawRect(QRectF(x * render.width(), y * render.height(),
                                                    width * render.width(), height * render.height()))
                    finally:
                        painter.end()
                elif label == self.live_preview and result.get("window_bounds") and result.get("cursor"):
                    left, top, width, height = result["window_bounds"]
                    x, y = (result["cursor"][0] - left) / width, (result["cursor"][1] - top) / height
                    if 0 <= x <= 1 and 0 <= y <= 1:
                        painter = QPainter(render)
                        try:
                            painter.setPen(QPen(QColor("#9BBBE0"), 2))
                            painter.drawEllipse(QRectF(x * render.width() - 4, y * render.height() - 4, 8, 8))
                        finally:
                            painter.end()
                label.setPixmap(render)

    def rpc(self, method, params=None, callback=None, silent=False):
        self._id += 1
        self._requests[self._id] = (callback, silent)
        value = {"jsonrpc": "2.0", "version": 1, "id": self._id, "method": method, "params": params or {}}
        if self.process.write((json.dumps(value) + "\n").encode()) < 0:
            self._requests.pop(self._id, None)

    def show_status(self, message):
        self.agent_state.setText(message)

    def update_state(self, value):
        first = "version" not in self.status
        self.status.update(value)
        if value.get("theme"):
            self.apply_theme(value["theme"])
        if self.visual:
            self.visual.update_data({**self.status, "state": self.visual_state, "steps": self.visual_steps,
                                     "context": self.last_context})
        if (first and self.status.get("version")) or value.get("state") in {"COMPLETED", "FAILED", "STOPPED"}:
            self.refresh_dashboard()
        state = self.status.get("state", "IDLE")
        self.show_status(f"{state}   {self.status.get('provider', '')}/{self.status.get('model') or '—'}")
        if value.get("report"):
            self.output.appendPlainText(value["report"])
        if "state" in value and "busy" not in value:
            self.status["busy"] = state not in {"IDLE", "COMPLETED", "FAILED", "STOPPED"}

    def read(self):
        self._buffer += bytes(self.process.readAllStandardOutput())
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            message = json.loads(line)
            if message.get("version") != 1:
                self.show_status("Versione IPC incompatibile.")
                continue
            if "method" in message:
                self.notification(message["method"], message["params"])
            elif message.get("id") in self._requests:
                callback, silent = self._requests.pop(message["id"])
                if "error" in message:
                    if not silent:
                        self.output.appendPlainText(message["error"]["message"])
                elif callback:
                    callback(message["result"])

    def notification(self, name, value):
        if name == "agent.visual":
            self.visual_state = value["state"]
            if self.visual:
                self.visual.update_data({"state": self.visual_state})
        elif name == "agent.context":
            self.last_context = {key: value.get(key) for key in ("application", "title", "cursor", "sources")}
            title = value.get("title") or value.get("application") or value.get("url") or "Target"
            self.live_context.setText(f"{title}  ·  {value.get('cursor') or ''}  ·  {self.visual_state}")
            if self.visual:
                self.visual.update_data({"context": self.last_context})
        elif name == "agent.state":
            self.update_state(value)
        elif name == "agent.confirmation":
            self.confirm(value)
        elif name == "agent.confirmation_closed" and self._confirmation:
            self._confirmation.blockSignals(True)
            self._confirmation.close()
            self._confirmation = None
        elif name in {"agent.action", "agent.notice", "terminal.output", "action.result"}:
            if name == "agent.action":
                self._step_id += 1
                self.current_action = value
                self.visual_steps = (self.visual_steps + [{"id": self._step_id, "title": value["kind"],
                                      "status": "running", "detail": value.get("reason", "")}])[-12:]
            elif name == "action.result" and self.visual_steps and self.visual_steps[-1]["status"] == "running":
                self.visual_steps[-1]["status"] = "done" if value.get("verified") else "error"
                self.visual_steps[-1]["detail"] = (value.get("detail") or "Verificata")[:180]
            if self.visual and name in {"agent.action", "action.result"}:
                self.visual.update_data({"steps": self.visual_steps})
            message = value.get("text") or value.get("reason") or value.get("detail")
            if message:
                self.output.appendPlainText(message)

    def confirm(self, value):
        dialog = QDialog(self)
        self._confirmation = dialog
        dialog.setWindowTitle("Conferma azione")
        dialog.resize(700, 460)
        layout = QVBoxLayout(dialog)
        detail = QPlainTextEdit()
        detail.setReadOnly(True)
        detail.setPlainText(json.dumps({"action": value["action"], **value["details"]}, ensure_ascii=False, indent=2))
        layout.addWidget(detail)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Yes | QDialogButtonBox.StandardButton.No)
        buttons.button(QDialogButtonBox.StandardButton.Yes).setText("Approva una volta")
        buttons.button(QDialogButtonBox.StandardButton.No).setText("Rifiuta")
        buttons.button(QDialogButtonBox.StandardButton.No).setDefault(True)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        dialog.finished.connect(lambda result: self.rpc("agent.approve", {
            "id": value["id"], "allow": result == QDialog.DialogCode.Accepted,
        }))
        layout.addWidget(buttons)
        dialog.open()

    def disconnected(self, *_):
        self.show_status("Connessione all’agente chiusa.")
        if self._closing:
            QApplication.instance().quit()

    def closeEvent(self, event):
        if self.process.state() == QProcess.ProcessState.NotRunning:
            event.accept()
            return
        event.ignore()
        if not self._closing:
            self._closing = True
            self.hide()
            self.refresh_timer.stop()
            self.process.closeWriteChannel()
            QTimer.singleShot(3000, self.process.kill)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("openpilot.")
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    return app.exec()
