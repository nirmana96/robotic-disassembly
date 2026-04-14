import sys
import cv2
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel,
    QListWidget, QPushButton, QFrame,
    QVBoxLayout, QHBoxLayout, QSizePolicy
)
from PyQt5.QtGui import QImage, QPixmap, QFont
from PyQt5.QtCore import QTimer, Qt


class VisionGUI(QMainWindow):
    def __init__(self, shared):
        super().__init__()
        self.shared = shared

        self.setWindowTitle("EV Battery Disassembly System - Demo")
        self.resize(1200, 750)

        # ================= TITLE =================
        title = QLabel("EV Battery Disassembly System – Vision Demo")
        title.setFont(QFont("Arial", 18, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)

        # ================= CAMERA =================
        self.image_label = QLabel()
        self.image_label.setFixedSize(640, 480)
        self.image_label.setFont(QFont("Consolas", 12))
        self.image_label.setStyleSheet(
            "border:2px solid #555; background:black;"
        )

        cam_frame = QFrame()
        cam_layout = QVBoxLayout()
        cam_layout.addWidget(QLabel("Camera Frame"))
        cam_layout.addWidget(self.image_label)
        cam_frame.setLayout(cam_layout)

        # ================= LIST =================
        self.list_widget = QListWidget()
        self.list_widget.setFont(QFont("Consolas", 10))

        list_frame = QFrame()
        list_layout = QVBoxLayout()
        list_layout.addWidget(QLabel("Detected Objects Coordinates"))
        list_layout.addWidget(self.list_widget)
        list_frame.setLayout(list_layout)

        # ================= BUTTONS =================
        self.btn_get = QPushButton("Get Coordinates")
        self.btn_send = QPushButton("Send to Robot")

        # Button size tuning
        for btn in (self.btn_get, self.btn_send):
            btn.setFixedWidth(180)     # narrower
            btn.setFixedHeight(42)     # thicker
            btn.setFont(QFont("Arial", 11))
            btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

        self.btn_get.clicked.connect(self.populate_list)
        self.btn_send.clicked.connect(self.send_selected)

        # Button layout (centered & lifted)
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_get)
        btn_layout.addSpacing(30)
        btn_layout.addWidget(self.btn_send)
        btn_layout.addStretch()

        # ================= MAIN LAYOUT =================
        center_layout = QHBoxLayout()
        center_layout.addWidget(cam_frame, 3)
        center_layout.addWidget(list_frame, 2)

        root = QVBoxLayout()
        root.addWidget(title)
        root.addSpacing(10)
        root.addLayout(center_layout)
        root.addSpacing(20)       # moves buttons up
        root.addLayout(btn_layout)
        root.addStretch()         # keeps buttons away from bottom

        container = QWidget()
        container.setLayout(root)
        self.setCentralWidget(container)

        # ================= TIMER =================
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(30)

    # ======================================================
    def update_frame(self):
        with self.shared.lock:
            frame = self.shared.frame

        if frame is None:
            return

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        img = QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888)
        self.image_label.setPixmap(QPixmap.fromImage(img))

    # ======================================================
    def populate_list(self):
        self.list_widget.clear()

        with self.shared.lock:
            objects = self.shared.objects.copy()

        for obj_id, data in objects.items():
            text = (
                f"{obj_id} : "
                f"{data['x']:.4f},{data['y']:.4f}/"
                f"{data['z']:.4f}|"
                f"{data['angle']:.1f}"
            )
            self.list_widget.addItem(text)

    # ======================================================
    def send_selected(self):
        item = self.list_widget.currentItem()
        if not item:
            return

        obj_id = item.text().split(":")[0].strip()

        with self.shared.lock:
            target = self.shared.objects[obj_id]
            self.shared.target_xyz = {
                "x": target["x"],
                "y": target["y"],
                "z": target["z"],
                "angle": target["angle"]
            }
            self.shared.new_target_event.set()
