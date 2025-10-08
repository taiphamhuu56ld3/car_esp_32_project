import sys
import threading

import cv2
import requests
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)
from ultralytics import YOLO

# Check url: http://192.168.1.23:80/stream
ESP32_IP = "http://192.168.1.23"
STREAM_URL = f"{ESP32_IP}:80/stream"
MODEL_PATH = "model/best_2.pt"  # YOLOv8 model path


class TrafficSignDetectionApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ESP32-CAM + YOLOv8 Traffic Sign Detection")
        self.setFixedSize(800, 600)

        # --- Load YOLO model ---
        self.model = YOLO(MODEL_PATH)

        self.create_layout()
        self.set_buttons()
        self.set_camera()

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(30)  # 20 fps

    def set_buttons(self):
        self.btn_forward.clicked.connect(lambda: self.send_command("forward"))
        self.btn_backward.clicked.connect(
            lambda: self.send_command("backward"))
        self.btn_left.clicked.connect(lambda: self.send_command("left"))
        self.btn_right.clicked.connect(lambda: self.send_command("right"))

    def create_layout(self):
        # --- Apply theme ---
        self.setStyleSheet("""
            QWidget {
                background-color: #f7f6e7;
                color: #222;
            }
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ffe066, stop:1 #ff6f91);
                color: #222;
                border: 3px solid #ffb347;
                border-radius: 20px;
                font-size: 22px;
                font-weight: bold;
                padding: 10px 0;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ff6f91, stop:1 #ffe066);
                color: #fff;
                border: 3px solid #ff6f91;
            }
            QPushButton:pressed {
                background: #fff6b7;
                color: #ff6f91;
                border: 3px solid #ffe066;
            }
            QLabel {
                font-size: 20px;
                border: 5px solid #ffb347;
                border-radius: 30px;
                background: #fffbe7;
                padding: 10px;
            }
        """)

        # --- Video display ---
        self.label = QLabel("Connecting to camera...", self)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # --- Control buttons ---
        self.btn_forward = QPushButton("Forward")
        self.btn_backward = QPushButton("Backward")
        self.btn_left = QPushButton("Left")
        self.btn_right = QPushButton("Right")

        self.btn_forward.setFixedSize(150, 60)
        self.btn_backward.setFixedSize(150, 60)
        self.btn_left.setFixedSize(150, 60)
        self.btn_right.setFixedSize(150, 60)

        # Arrange buttons in a 3x3 grid
        grid = QGridLayout()
        grid.addWidget(self.btn_forward, 0, 1)   # Top center
        grid.addWidget(self.btn_left, 1, 0)      # Middle left
        grid.addWidget(self.btn_right, 1, 2)     # Middle right
        grid.addWidget(self.btn_backward, 2, 1)  # Bottom center

        # Optional: fill empty cells for better spacing
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 1)
        grid.setRowStretch(2, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)

        # Main layout
        layout = QVBoxLayout()
        layout.addWidget(self.label, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(grid)
        self.setLayout(layout)

    def set_camera(self):
        # --- Video stream ---
        self.cap = cv2.VideoCapture(STREAM_URL)
        # self.cap = cv2.VideoCapture(0) # NOTE: temp

        # Reduce resolution to increase FPS (if needed)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        # Limit maximum FPS
        self.cap.set(cv2.CAP_PROP_FPS, 20)

    def update_frame(self):
        if self.cap.isOpened():
            ret, frame = self.cap.read()
            if not ret:
                self.label.setText("No image received from ESP32-CAM")
                return
            else:
                self.display_image(frame)
        else:
            self.label.setText("Unable to open video stream.")

    def display_image(self, frame):
        # --- YOLO detection ---
        results = self.model.predict(frame, verbose=False)
        annotated_frame = results[0].plot()

        # --- Convert to Qt image ---
        rgb_frame = cv2.cvtColor(annotated_frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_frame.shape
        bytes_per_line = ch * w
        qt_image = QImage(rgb_frame.data, w, h,
                          bytes_per_line, QImage.Format_RGB888)
        self.label.setPixmap(QPixmap.fromImage(qt_image))

    def send_command(self, cmd):
        def task():
            try:
                url = f"{ESP32_IP}/control?cmd={cmd}"
                requests.get(url, timeout=1)
            except Exception as e:
                print(f"Error sending command {cmd}: {e}")
        threading.Thread(target=task, daemon=True).start()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = TrafficSignDetectionApp()
    win.show()
    sys.exit(app.exec())
