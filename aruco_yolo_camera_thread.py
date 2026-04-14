import cv2
import numpy as np
from ultralytics import YOLO

from utils_geometry import mask_centroid, contour_angle


# ==========================================================
# Draw ArUco coordinate system
# Origin = ID 0, Corner 0
# ==========================================================
def draw_coordinate_system(frame, origin_px, tag_corners):
    if origin_px is None or tag_corners is None:
        return

    c = tag_corners.astype(int)
    o = origin_px.astype(int)

    # X axis (corner 0 → corner 1)
    cv2.arrowedLine(
        frame, tuple(o), tuple(c[1]),
        (0, 0, 255), 2, tipLength=0.15
    )
    cv2.putText(
        frame, "X", tuple(c[1]),
        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2
    )

        # X axis ← corner 0 → corner 3
    cv2.arrowedLine(
        frame, tuple(o), tuple(c[3]),
        (0, 0, 255), 2, tipLength=0.15
    )
    cv2.putText(
        frame, "X", tuple(c[3]),
        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2
    )

    # Y axis ← corner 0 → corner 1
    cv2.arrowedLine(
        frame, tuple(o), tuple(c[1]),
        (0, 255, 0), 2, tipLength=0.15
    )
    cv2.putText(
        frame, "Y", tuple(c[1]),
        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2
    )



# ==========================================================
# Pixel → ArUco(ID0 corner0) coordinates
# ==========================================================
def pixel_to_aruco_xy(point_px, origin_px, tag_corners, mm_per_px):
    c = tag_corners

   # X direction ← corner 0 → corner 3
    x_axis = c[3] - c[0]
    x_axis = x_axis / np.linalg.norm(x_axis)

    # Y direction ← corner 0 → corner 1
    y_axis = c[1] - c[0]
    y_axis = y_axis / np.linalg.norm(y_axis)


    v = np.array(point_px) - origin_px

    X = np.dot(v, x_axis) * mm_per_px
    Y = np.dot(v, y_axis) * mm_per_px

    return X, Y


# ==========================================================
# Camera thread (RGB only)
# ==========================================================
def camera_thread(shared):

    # -------------------------------
    # RGB camera
    # -------------------------------
    cap = cv2.VideoCapture(1)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    if not cap.isOpened():
        print("[CAM] Failed to open camera")
        return

    print("[CAM] RGB camera started")

    # -------------------------------
    # ArUco setup
    # -------------------------------
    aruco_dict = cv2.aruco.getPredefinedDictionary(
        cv2.aruco.DICT_5X5_100
    )
    aruco_params = cv2.aruco.DetectorParameters()
    aruco_detector = cv2.aruco.ArucoDetector(
        aruco_dict, aruco_params
    )

    MARKER_SIZE_MM = 100.0  # physical size of ArUco ID 0

    # -------------------------------
    # YOLO
    # -------------------------------
    model = YOLO("best.pt")
    print("[CAM] YOLO model loaded")

    # -------------------------------
    # Main loop
    # -------------------------------
    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        corners, ids, _ = aruco_detector.detectMarkers(gray)

        # --------------------------------------------------
        # Find ArUco ID = 0 (work-object origin)
        # --------------------------------------------------
        tag_corners = None
        origin_px = None

        if ids is not None:
            for i, marker_id in enumerate(ids.flatten()):
                if marker_id == 0:
                    tag_corners = corners[i][0]
                    origin_px = tag_corners[0]  # CORNER 0 = ORIGIN
                    break

        if tag_corners is None:
            with shared.lock:
                shared.frame = frame.copy()
                shared.objects = {}
            continue

        # Scale (mm per pixel)
        edge_px = np.linalg.norm(tag_corners[0] - tag_corners[1])
        mm_per_px = MARKER_SIZE_MM / edge_px

        cv2.aruco.drawDetectedMarkers(frame, corners, ids)
        draw_coordinate_system(frame, origin_px, tag_corners)

        # -------------------------------
        # YOLO inference
        # -------------------------------
        results = model(frame, verbose=False)[0]

        objects = {}
        busbar_i, cell_i = 1, 1

        if results.masks is not None:
            for mask, cls, conf in zip(
                results.masks.data,
                results.boxes.cls,
                results.boxes.conf
            ):
                if conf < 0.75:
                    continue

                mask = mask.cpu().numpy()
                centroid, contour = mask_centroid(mask)
                if centroid is None:
                    continue

                cx, cy = centroid
                angle = contour_angle(contour)

                # Coordinates relative to ArUco ID 0 corner 0
                X, Y = pixel_to_aruco_xy(
                    (cx, cy),
                    origin_px,
                    tag_corners,
                    mm_per_px
                )

                Z = 0.0  # RGB-only placeholder

                if int(cls) == 0:
                    obj_id = f"Busbar_{busbar_i}"
                    color = (255, 0, 0)
                    busbar_i += 1
                else:
                    obj_id = f"Cell_{cell_i}"
                    color = (0, 255, 255)
                    cell_i += 1

                objects[obj_id] = {
                    "x": X,
                    "y": Y,
                    "z": Z,
                    "angle": angle
                }

                cv2.circle(frame, (cx, cy), 6, color, -1)
                cv2.putText(
                    frame, obj_id,
                    (cx + 6, cy - 6),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, color, 2
                )

        # -------------------------------
        # Share with GUI / robot
        # -------------------------------
        with shared.lock:
            shared.frame = frame.copy()
            shared.objects = objects
