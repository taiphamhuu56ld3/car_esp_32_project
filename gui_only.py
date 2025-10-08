import sys

import cv2
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage, QPixmap, Qt
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
from ultralytics import YOLO

model = YOLO("full_project/model/best.pt")


class ESP32CamViewer(QWidget):
    def __init__(self, stream_url):
        super().__init__()
        self.setWindowTitle("ESP32-CAM Viewer")

        # UI
        self.image_label = QLabel("Loading video stream...")
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QVBoxLayout()
        layout.addWidget(self.image_label, alignment=Qt.AlignmentFlag.AlignCenter)
        self.setLayout(layout)

        # Open video stream with OpenCV
        self.cap = cv2.VideoCapture(stream_url)
        # Reduce resolution to increase FPS (if needed)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 350)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 300)

        # Limit maximum FPS
        self.cap.set(cv2.CAP_PROP_FPS, 30)

        # Timer to update frames
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(30)  # update every 30ms (~33fps)

    def update_frame(self):
        if self.cap.isOpened():
            ret, frame = self.cap.read()
            if ret:
                self.display_image(frame)
            else:
                print("No frame received from ESP32-CAM.")
        else:
            print("Unable to open video stream.")

    def display_image(self, frame):
        # Detection
        results = model.predict(source=frame, conf=0.4, verbose=False)

        # Draw result boxes and labels on image
        annotated_frame = results[0].plot()  # automatically draws bounding boxes + label

        rgb_image = cv2.cvtColor(annotated_frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_image.shape
        bytes_per_line = ch * w
        qt_image = QImage(rgb_image.data, w, h, bytes_per_line, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qt_image)
        self.image_label.setPixmap(pixmap)

    def closeEvent(self, event):
        if self.cap.isOpened():
            self.cap.release()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    stream_url = "http://192.168.1.23:80/stream"
    viewer = ESP32CamViewer(stream_url)
    viewer.show()
    sys.exit(app.exec())