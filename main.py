import sys
import threading
from PyQt5.QtWidgets import QApplication

from shared_data import SharedData
from aruco_yolo_camera_thread import camera_thread
from gui import VisionGUI
from robot_comm_thread import RobotCommThread

shared = SharedData()

threading.Thread(
    target=camera_thread, args=(shared,), daemon=True
).start()

threading.Thread(
    target=RobotCommThread(shared).run, daemon=True
).start()

app = QApplication(sys.argv)
gui = VisionGUI(shared)
gui.show()
sys.exit(app.exec_())
