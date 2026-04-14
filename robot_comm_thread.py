import socket
import time

ROBOT_IP = "192.168.125.210"
ROBOT_PORT = 5000


class RobotCommThread:
    def __init__(self, shared):
        self.shared = shared
        self.conn = None

    def run(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((ROBOT_IP, ROBOT_PORT))
            s.listen(1)
            print(f"[ROBOT] Waiting for connection on {ROBOT_IP}:{ROBOT_PORT}...")
            self.conn, addr = s.accept()
            print("Robot connected from", addr)
            self.conn.settimeout(1.0)
            
            while True:
                self.shared.new_target_event.wait()

                with self.shared.lock:
                    obj = self.shared.target_xyz
                    self.shared.new_target_event.clear()

                msg = f"{obj['x']:.4f},{obj['y']:.4f}#{obj['z']:.4f}"
                try:
                    self.conn.sendall((msg).encode("UTF-8"))
                    print(f"[FULL AUTO] Sent -> {msg}")
                except (ConnectionResetError, BrokenPipeError):
                    print("[ROBOT] Connection lost.")
                    break
        except OSError as e:
            print(f"[ERROR] Socket error: {e}")
        except Exception as e:
            print(f"Comm thread error: {e}")
        finally:
            if self.conn:
                try:
                    self.conn.close()
                except:
                    pass
            try:
                s.close()
            except:
                pass
