"""
Crosop Inventory - Animated Startup Splash Screen
"CROSOP INVENTORY BY CROSOPIDE TECHNOLOGIES"
"""
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QProgressBar, QGraphicsDropShadowEffect
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QBrush, QPen

class AnimatedSplashScreen(QWidget):
    finished = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(540, 340)

        self.progress_val = 0
        self.steps = [
            (15, "Initializing Encrypted Local Database..."),
            (35, "Synchronizing with Google Time Server..."),
            (60, "Loading College Inventory & Paper Stock..."),
            (85, "Launching Mobile Surveillance Bridge (crosop-detective)..."),
            (100, "Starting Crosop Inventory System...")
        ]
        self.current_step_idx = 0

        self.setup_ui()

        # Animation Timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_progress)
        self.timer.start(25) # ~40fps smooth progression

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 40, 30, 30)
        layout.setSpacing(12)

        # Drop shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(30)
        shadow.setColor(QColor(0, 0, 0, 160))
        shadow.setOffset(0, 8)
        self.setGraphicsEffect(shadow)

        # Main Title
        self.title_label = QLabel("CROSOP INVENTORY")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setStyleSheet("color: #FFFFFF; font-size: 28px; font-weight: 900; letter-spacing: 2px;")
        layout.addWidget(self.title_label)

        # Company Byline
        self.sub_label = QLabel("BY CROSOPIDE TECHNOLOGIES")
        self.sub_label.setAlignment(Qt.AlignCenter)
        self.sub_label.setStyleSheet("color: #60A5FA; font-size: 13px; font-weight: 800; letter-spacing: 3px;")
        layout.addWidget(self.sub_label)

        # System Tagline
        self.tagline = QLabel("College Store, Paper Audit & Surveillance Solution")
        self.tagline.setAlignment(Qt.AlignCenter)
        self.tagline.setStyleSheet("color: #E2E8F0; font-size: 12px; font-weight: 600; margin-top: 10px;")
        layout.addWidget(self.tagline)

        layout.addStretch()

        # Status Text
        self.status_label = QLabel("Initializing system...")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: #93C5FD; font-size: 11px; font-weight: 700;")
        layout.addWidget(self.status_label)

        # Progress Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: rgba(255, 255, 255, 0.2);
                border: none;
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #60A5FA);
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.progress_bar)

        # Version & Security Notice
        self.footer = QLabel("v2.4 Enterprise Edition • Secured Against Tampering")
        self.footer.setAlignment(Qt.AlignCenter)
        self.footer.setStyleSheet("color: #64748B; font-size: 10px; font-weight: 600; margin-top: 4px;")
        layout.addWidget(self.footer)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        # Draw rounded card with corporate blue gradient
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0, QColor("#0D3B66"))
        grad.setColorAt(1, QColor("#1E3A8A"))

        painter.setBrush(QBrush(grad))
        painter.setPen(QPen(QColor("#3B82F6"), 1.5))
        painter.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 16, 16)

    def _update_progress(self):
        self.progress_val += 1
        self.progress_bar.setValue(self.progress_val)

        for target_pct, text in self.steps:
            if self.progress_val >= target_pct:
                self.status_label.setText(text)

        if self.progress_val >= 100:
            self.timer.stop()
            # Small delay before closing
            QTimer.singleShot(300, self._on_complete)

    def _on_complete(self):
        self.finished.emit()
        self.close()

