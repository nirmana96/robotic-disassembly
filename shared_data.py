import threading

class SharedData:
    def __init__(self):
        self.lock = threading.Lock()

        self.frame = None              # RGB frame
        self.objects = {}              # {id: {x,y,z,angle,class}}
        self.selected_id = None

        self.new_target_event = threading.Event()
        self.target_xyz = None
