import asyncio
from enum import Enum
import sys
import websockets
import cv2
import numpy as np
import threading
from PySide6.QtWidgets import QApplication, QMainWindow, QPushButton, QVBoxLayout, QLabel, QWidget, QHBoxLayout, QGridLayout
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from ultralytics import YOLO
from pathlib import Path
import time

ESP32_IP = "192.168.4.1"
CAMERA_URL = f"ws://{ESP32_IP}/Camera"
CONTROL_URL = f"ws://{ESP32_IP}/CarInput"

if getattr(sys, 'frozen', False):  # nếu đang chạy file .exe
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).resolve().parent

MODEL_PATH = BASE_DIR / "model/best.pt"
print(Path("model/best.pt").resolve().exists())

camera_ws = None
control_ws = None
stop_stream = False
gui = None
camera_task = None
control_task = None

class TrafficSign(str, Enum):
    CAUTION = 'Caution'
    CYCLE_CROSSING = 'Cycle Crossing'
    DANGEROUS_DIP = 'Dangerous Dip'
    EATING_PLACE = 'Eating Place'
    FALLING_ROCKS = 'Falling Rocks'
    FERRY = 'Ferry'
    FIRST_AID_POST = 'First Aid Post'
    GIVE_WAY = 'Give Way'
    HORN_PROHIBITED = 'Horn Prohibited'
    HOSPITAL = 'Hospital'
    HUMP = 'Hump'
    LEFT_HAIR_PIN_BEND = 'Left Hair Pin Bend'
    LEFT_REVERSE_BEND = 'Left Reverse Bend'
    LEFT_HAND_CURVE = 'Left hand curve'
    LIGHT_REFRESHMENT = 'Light Refreshment'
    MEN_AT_WORK = 'Men at Work'
    NARROW_BRIDGE = 'Narrow Bridge'
    NARROW_ROAD_AHEAD = 'Narrow road ahead'
    NO_PARKING = 'No Parking'
    NO_STOPPING = 'No Stopping'
    NO_THOROUGH_ROAD = 'No Thorough Road'
    NO_THOROUGH_SIDEROAD = 'No Thorough SideRoad'
    PARKING_LOT_CARS = 'Parking Lot Cars'
    PARKING_LOT_CYCLE = 'Parking Lot Cycle'
    PARKING_LOT_SCOOTER_AND_MOTORCYCLE = 'Parking Lot Scooter and MotorCycle'
    PARKING_THIS_SIDE = 'Parking This side'
    PEDESTRIAN_CROSSING = 'Pedestrian Crossing'
    PEDESTRIAN_PROHIBITED = 'Pedestrian Prohibited'
    PETROL_PUMP_GAS_STATION = 'Petrol Pump- Gas Station'
    PUBLIC_TELEPHONE = 'Public Telephone'
    RESTING_PLACE = 'Resting Place'
    RIGHT_HAIR_PIN_BEND = 'Right Hair Pin Bend'
    RIGHT_HAND_CURVE = 'Right Hand Curve'
    RIGHT_REVERSE_BEND = 'Right Reverse Bend'
    ROAD_WIDENESS_AHEAD = 'Road Wideness Ahead'
    ROUND_ABOUT = 'Round About'
    SCHOOL_AHEAD = 'School Ahead'
    SLIPPERY_ROAD = 'Slippery Road'
    SPEED_LIMIT_10 = 'Speed Limit -10-'
    SPEED_LIMIT_100 = 'Speed Limit -100-'
    SPEED_LIMIT_110 = 'Speed Limit -110-'
    SPEED_LIMIT_120 = 'Speed Limit -120-'
    SPEED_LIMIT_130 = 'Speed Limit -130-'
    SPEED_LIMIT_140 = 'Speed Limit -140-'
    SPEED_LIMIT_150 = 'Speed Limit -150-'
    SPEED_LIMIT_160 = 'Speed Limit -160-'
    SPEED_LIMIT_20 = 'Speed Limit -20-'
    SPEED_LIMIT_25 = 'Speed Limit -25-'
    SPEED_LIMIT_35 = 'Speed Limit -35-'
    SPEED_LIMIT_45 = 'Speed Limit -45-'
    SPEED_LIMIT_48 = 'Speed Limit -48-'
    SPEED_LIMIT_5 = 'Speed Limit -5-'
    SPEED_LIMIT_50 = 'Speed Limit -50-'
    SPEED_LIMIT_55 = 'Speed Limit -55-'
    SPEED_LIMIT_60 = 'Speed Limit -60-'
    SPEED_LIMIT_65 = 'Speed Limit -65-'
    SPEED_LIMIT_70 = 'Speed Limit -70-'
    SPEED_LIMIT_75 = 'Speed Limit -75-'
    SPEED_LIMIT_8 = 'Speed Limit -8-'
    SPEED_LIMIT_80 = 'Speed Limit -80-'
    SPEED_LIMIT_90 = 'Speed Limit -90-'
    SPEED_LIMIT_3 = 'Speed Limit 3'
    SPEED_LIMIT_30 = 'Speed Limit 30'
    SPEED_LIMIT_15 = 'Speed limit -15-'
    SPEED_LIMIT_40 = 'Speed limit -40-'
    STEEP_ASCENT = 'Steep Ascent'
    STEEP_DESCENT = 'Steep Desecnt'
    STOP = 'Stop'
    STRAIGHT_PROHIBITOR_NO_ENTRY = 'Straight Prohibitor No Entry'
    WALKING = 'walking'

    def __str__(self):
        return self.value

# ========== CAMERA STREAM TASK ==========
async def camera_loop():
    global camera_ws, gui
    while not stop_stream:
        try:
            print(f"🔗 Connecting to camera: {CAMERA_URL}")
            async with websockets.connect(CAMERA_URL, max_size=2**24, ping_interval=None) as ws:
                camera_ws = ws
                if gui:
                    gui.update_camera_status(True)
                print("✅ Camera connected successfully!")
                while True:
                    try:
                        frame_data = await ws.recv()
                        img_array = np.frombuffer(frame_data, dtype=np.uint8)
                        frame = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
                        if frame is not None and gui is not None:
                            gui.set_frame(frame)
                    except Exception as e:
                        print(f"⚠️ Frame receive error: {e}")
                        break
        except Exception as e:
            print(f"⚠️ Camera connection lost: {e}, retrying...")
            if gui:
                gui.update_camera_status(False)
            await asyncio.sleep(2)


# ========== CONTROL TASK ==========
async def control_loop():
    global control_ws, gui
    while not stop_stream:
        try:
            print(f"🔗 Connecting to control: {CONTROL_URL}")
            async with websockets.connect(
                CONTROL_URL, 
                ping_interval=None,
                close_timeout=None
            ) as ws:
                control_ws = ws
                if gui:
                    gui.update_control_status(True)
                print("✅ Control connected successfully!")
                while not stop_stream:
                    try:
                        await asyncio.sleep(0.1)  # Prevent busy waiting
                    except asyncio.CancelledError:
                        break
        except Exception as e:
            print(f"⚠️ Control connection lost: {e}, retrying...")
            if gui:
                gui.update_control_status(False)
            await asyncio.sleep(2)

# ========== SEND CONTROL COMMAND ==========
async def send_command(key, value):
    global control_ws
    if control_ws is None:
        print("⚠️ No control connection available.")
        return
    try:
        await control_ws.send(f"{key},{value}")
        print(f"📤 Sending command: {key}={value}")
    except websockets.exceptions.ConnectionClosed:
        print("⚠️ Control connection closed")
        control_ws = None
    except Exception as e:
        print(f"⚠️ Command send error: {e}")


class ControlGUI(QMainWindow):
    def __init__(self, loop):
        super().__init__()
        self.loop = loop
        self.setWindowTitle("ESP32-CAM Controller")
        self.setMinimumSize(800, 600)
        self.speaker_timer = QTimer()
        self.speaker_timer.setSingleShot(True)
        self.speaker_timer.timeout.connect(self.turn_off_speaker)
        self.auto_speaker_enabled = False  # Flag for auto speaker mode
        
        # Create central widget and layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        # Control panel on the right
        control_panel = QWidget()
        layout = QVBoxLayout(control_panel)
        main_layout.addWidget(control_panel)
        
        # Arrow buttons grid
        arrows_widget = QWidget()
        arrows_layout = QGridLayout(arrows_widget)
        layout.addWidget(arrows_widget)

        # Create arrow buttons
        self.up_btn = QPushButton("🞁")
        self.left_btn = QPushButton("🞀")
        self.right_btn = QPushButton("🞂")
        self.down_btn = QPushButton("🞃")

        # VS Code-inspired theme styles
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1e1e1e;
                color: #d4d4d4;
            }
            QWidget {
                background-color: #1e1e1e;
                color: #d4d4d4;
            }
            QPushButton {
                background-color: #2d2d2d;
                color: #d4d4d4;
                border: 1px solid #3c3c3c;
                border-radius: 3px;
                padding: 5px;
                min-height: 25px;
            }
            QPushButton:hover {
                background-color: #3c3c3c;
                border: 1px solid #464646;
            }
            QPushButton:pressed {
                background-color: #464646;
            }
            QLabel {
                color: #d4d4d4;
                padding: 5px;
            }
        """)
        
        # Style arrow buttons
        arrow_style = """
            QPushButton {
                font-size: 24px;
                min-width: 60px;
                min-height: 60px;
                padding: 10px;
                background-color: #2d2d2d;
                color: #00b4eb;
                border: 2px solid #3c3c3c;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #3c3c3c;
                border: 2px solid #00b4eb;
            }
            QPushButton:pressed {
                background-color: #464646;
                color: #ffffff;
            }
        """
        for btn in [self.up_btn, self.left_btn, self.right_btn, self.down_btn]:
            btn.setStyleSheet(arrow_style)
        
        # Add arrow buttons to grid
        arrows_layout.addWidget(self.up_btn, 0, 1)
        arrows_layout.addWidget(self.left_btn, 1, 0)
        arrows_layout.addWidget(self.right_btn, 1, 2)
        arrows_layout.addWidget(self.down_btn, 2, 1)
        
        # Connect arrow button events
        self.up_btn.pressed.connect(lambda: self.move_car("1"))
        self.up_btn.released.connect(lambda: self.move_car("0"))
        self.down_btn.pressed.connect(lambda: self.move_car("2"))
        self.down_btn.released.connect(lambda: self.move_car("0"))
        self.left_btn.pressed.connect(lambda: self.move_car("3"))
        self.left_btn.released.connect(lambda: self.move_car("0"))
        self.right_btn.pressed.connect(lambda: self.move_car("4"))
        self.right_btn.released.connect(lambda: self.move_car("0"))
        
        # Add spacer between arrows and other controls
        layout.addSpacing(20)
        
        # Left side: Camera view and connection status
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        
        # Connection status panel
        connection_panel = QWidget()
        connection_layout = QHBoxLayout(connection_panel)
        
        # Camera status and reconnect
        camera_widget = QWidget()
        camera_layout = QVBoxLayout(camera_widget)
        self.camera_status = QLabel("Camera: ❌")
        self.camera_reconnect = QPushButton("Reconnect Camera")
        self.camera_reconnect.clicked.connect(self.reconnect_camera)
        camera_layout.addWidget(self.camera_status)
        camera_layout.addWidget(self.camera_reconnect)
        connection_layout.addWidget(camera_widget)
        
        # Control status and reconnect
        control_widget = QWidget()
        control_layout = QVBoxLayout(control_widget)
        self.control_status = QLabel("Control: ❌")
        self.control_reconnect = QPushButton("Reconnect Control")
        self.control_reconnect.clicked.connect(self.reconnect_control)
        control_layout.addWidget(self.control_status)
        control_layout.addWidget(self.control_reconnect)
        connection_layout.addWidget(control_widget)
        
        left_layout.addWidget(connection_panel)
        
        # Camera view
        self.camera_label = QLabel()
        self.camera_label.setMinimumSize(640, 480)
        self.camera_label.setAlignment(Qt.AlignCenter)
        self.camera_label.setStyleSheet("""
            border: 1px solid #3c3c3c;
            background-color: #252526;
            border-radius: 4px;
            padding: 5px;
        """)
        left_layout.addWidget(self.camera_label)
        
        main_layout.addWidget(left_panel)
        
        # Control panel on the right
        control_panel = QWidget()
        layout = QVBoxLayout(control_panel)
        main_layout.addWidget(control_panel)
        
        self.light_on = False
        self.speaker_on = False
        
        # Set up camera update timer
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(30)  # Update every 30ms (approximately 30 FPS)
        self.current_frame = None
        
        # Light controls
        light_label = QLabel("🔆 Light")
        light_label.setAlignment(Qt.AlignCenter)
        light_label.setStyleSheet("""
            font-size: 14pt;
            color: #d4d4d4;
            font-weight: bold;
            margin-top: 15px;
        """)
        layout.addWidget(light_label)
        
        self.light_btn = QPushButton("⚫ OFF")
        self.light_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d2d;
                color: #d4d4d4;
                border: 2px solid #3c3c3c;
                border-radius: 5px;
                padding: 8px;
                font-size: 12pt;
            }
            QPushButton:hover {
                background-color: #3c3c3c;
                border: 2px solid #00b4eb;
            }
            QPushButton[text*="ON"] {
                background-color: #2d2d2d;
                border: 2px solid #00b4eb;
                color: #00b4eb;
            }
        """)
        self.light_btn.clicked.connect(self.toggle_light)
        layout.addWidget(self.light_btn)
        
        # Speaker controls
        speaker_container = QWidget()
        speaker_layout = QVBoxLayout(speaker_container)
        
        speaker_label = QLabel("🔊 Speaker")
        speaker_label.setAlignment(Qt.AlignCenter)
        speaker_label.setStyleSheet("""
            font-size: 14pt;
            color: #d4d4d4;
            font-weight: bold;
            margin-top: 15px;
        """)
        speaker_layout.addWidget(speaker_label)
        
        # Auto mode switch
        self.auto_speaker_btn = QPushButton("Auto Mode: OFF")
        self.auto_speaker_btn.setCheckable(True)
        self.auto_speaker_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d2d;
                color: #d4d4d4;
                border: 2px solid #3c3c3c;
                border-radius: 5px;
                padding: 8px;
                font-size: 10pt;
            }
            QPushButton:hover {
                background-color: #3c3c3c;
                border: 2px solid #00b4eb;
            }
            QPushButton:checked {
                background-color: #2d2d2d;
                border: 2px solid #00b4eb;
                color: #00b4eb;
            }
        """)
        self.auto_speaker_btn.clicked.connect(self.toggle_auto_speaker)
        speaker_layout.addWidget(self.auto_speaker_btn)
        
        self.speaker_btn = QPushButton("🔈 OFF")
        self.speaker_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d2d;
                color: #d4d4d4;
                border: 2px solid #3c3c3c;
                border-radius: 5px;
                padding: 8px;
                font-size: 12pt;
            }
            QPushButton:hover {
                background-color: #3c3c3c;
                border: 2px solid #00b4eb;
            }
            QPushButton[text*="ON"] {
                background-color: #2d2d2d;
                border: 2px solid #00b4eb;
                color: #00b4eb;
            }
        """)
        self.speaker_btn.pressed.connect(lambda: self.toggle_speaker())
        self.speaker_btn.released.connect(self.turn_off_speaker)
        speaker_layout.addWidget(self.speaker_btn)
        
        layout.addWidget(speaker_container)
        layout.addStretch()

        # Initialize YOLO model
        self.model = YOLO(MODEL_PATH)
        self.display_timeout = 1.0  # giữ hình tối đa 2s khi không có vật thể
        self.last_speak_time = 0
        self.speak_cooldown = 3.0   # chỉ cho phép bật loa lại sau 3s

    def toggle_light(self):
        self.light_on = not self.light_on
        state = "1" if self.light_on else "0"
        text = "🟡 ON" if self.light_on else "⚫ OFF"
        self.light_btn.setText(text)
        asyncio.run_coroutine_threadsafe(send_command("Light", state), self.loop)

    def update_camera_status(self, connected):
        self.camera_status.setText(f"Camera: {'✅' if connected else '❌'}")
        
    def update_control_status(self, connected):
        self.control_status.setText(f"Control: {'✅' if connected else '❌'}")

    def reconnect_camera(self):
        global camera_task, camera_ws
        # Close existing connection
        if camera_ws:
            asyncio.run_coroutine_threadsafe(camera_ws.close(), self.loop)
            camera_ws = None
        # Cancel existing task
        if camera_task and not camera_task.done():
            camera_task.cancel()
        # Create new task
        camera_task = asyncio.run_coroutine_threadsafe(camera_loop(), self.loop)

    def reconnect_control(self):
        global control_task, control_ws
        # Close existing connection
        if control_ws:
            asyncio.run_coroutine_threadsafe(control_ws.close(), self.loop)
            control_ws = None
        # Cancel existing task
        if control_task and not control_task.done():
            control_task.cancel()
        # Create new task
        control_task = asyncio.run_coroutine_threadsafe(control_loop(), self.loop)

    def toggle_auto_speaker(self, checked=None):
        if checked is None:
            checked = self.auto_speaker_btn.isChecked()
        self.auto_speaker_enabled = checked
        self.auto_speaker_btn.setText(f"Auto Mode: {'ON' if checked else 'OFF'}")

    def toggle_speaker(self, duration=None):
        if duration and not self.auto_speaker_enabled:
            return  # Don't auto-trigger if auto mode is disabled
            
        # Cancel any existing timer
        if self.speaker_timer.isActive():
            self.speaker_timer.stop()
            
        self.speaker_on = True
        self.speaker_btn.setText("🔊 ON")
        asyncio.run_coroutine_threadsafe(send_command("Speaker", "1"), self.loop)
        
        if duration:
            self.speaker_timer.start(int(duration * 1000))  # Convert to milliseconds
    
    def turn_off_speaker(self):
        self.speaker_on = False
        self.speaker_btn.setText("🔈 OFF")
        asyncio.run_coroutine_threadsafe(send_command("Speaker", "0"), self.loop)

    def update_frame(self):
        if not hasattr(self, 'current_frame') or self.current_frame is None:
            return

        # --- YOLO Prediction ---
        results = self.model.predict(self.current_frame, verbose=False)
        boxes = results[0].boxes


        # --- Kiểm tra có phát hiện không ---
        if len(boxes) > 0:
            for box in boxes:
                class_id = int(box.cls[0])  # Lấy class ID của box
                class_name = results[0].names[class_id]  # Tra tên class từ ID

                if class_name in TrafficSign._value2member_map_:
                    # --- Chống lặp loa ---
                    if (
                        not self.speaker_on
                        and not self.speaker_timer.isActive()
                        and time.time() - self.last_speak_time > self.speak_cooldown
                    ):
                        self.toggle_speaker(duration=0.5)
                        self.last_speak_time = time.time()
                    break

        annotated_frame = results[0].plot()

        # --- Hiển thị lên GUI ---
        height, width = annotated_frame.shape[:2]
        bytes_per_line = 3 * width
        q_img = QImage(
            annotated_frame.data,
            width,
            height,
            bytes_per_line,
            QImage.Format_RGB888
        ).rgbSwapped()

        pixmap = QPixmap.fromImage(q_img)
        scaled_pixmap = pixmap.scaled(
            self.camera_label.size(),
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )
        self.camera_label.setPixmap(scaled_pixmap)

    def move_car(self, direction):
        """Send car movement command"""
        asyncio.run_coroutine_threadsafe(
            send_command("MoveCar", direction), 
            self.loop
        )

    def set_frame(self, frame):
        self.current_frame = frame

    def closeEvent(self, event):
        global stop_stream
        stop_stream = True
        self.timer.stop()
        cv2.destroyAllWindows()
        event.accept()

# Update the main() function:
async def main():
    global stop_stream, gui
    loop = asyncio.get_event_loop()

    # Start tasks
    camera_task = asyncio.create_task(camera_loop())
    control_task = asyncio.create_task(control_loop())

    # Create GUI in separate thread
    def run_gui():
        global gui
        app = QApplication([])
        gui = ControlGUI(loop)
        gui.show()
        app.exec()

    gui_thread = threading.Thread(target=run_gui, daemon=True)
    gui_thread.start()

    try:
        # Wait for tasks
        await asyncio.gather(camera_task, control_task)
    except asyncio.CancelledError:
        pass
    finally:
        # Clean up
        if not camera_task.done():
            camera_task.cancel()
        if not control_task.done():
            control_task.cancel()

if __name__ == "__main__":
    asyncio.run(main())
