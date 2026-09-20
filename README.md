# Robotic Disassembly — Vision-Guided EV Battery Module Disassembly

Master thesis project: a machine-vision system that detects EV battery module components (busbars and cells), computes their position and orientation in a physical work-object frame using an ArUco marker, and streams the target coordinates to an ABB robot controller over TCP/IP.

<p align="center">
  <img src="docs/demo.gif" width="720" alt="Live demo — detection, coordinate readout and send-to-robot">
</p>

> **Assets:** drop `demo.gif`, `gui.png`, `detection.png` and `cell_setup.jpg` into a `docs/` folder and the images on this page will render. A 5–10 s screen capture of the GUI (detection overlay → *Get Coordinates* → *Send to Robot*) works well as the demo GIF.

---

## Table of contents

- [Overview](#overview)
- [How it works](#how-it-works)
- [System architecture](#system-architecture)
- [Coordinate frame](#coordinate-frame)
- [Runtime data flow](#runtime-data-flow)
- [Repository structure](#repository-structure)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the system](#running-the-system)
- [Robot communication protocol](#robot-communication-protocol)
- [Current limitations](#current-limitations)
- [Roadmap](#roadmap)
- [Author](#author)

---

## Overview

Disassembling end-of-life EV battery packs is still largely manual: pack layouts vary between manufacturers, components shift during handling, and fixed robot programs cannot cope with that variability. This project replaces hard-coded pick positions with a vision loop — the camera finds each component at runtime and tells the robot where it actually is.

The application runs three concurrent threads behind a Qt desktop GUI:

| Thread | Responsibility |
| --- | --- |
| **Camera / vision** | Grabs frames, detects the ArUco work-object marker, runs YOLO segmentation, converts detections to millimetre coordinates |
| **GUI (main)** | Live video preview, list of detected objects, operator controls |
| **Robot comm** | TCP server; pushes the selected target to the robot controller when the operator confirms |

Threads share state through a small lock-protected `SharedData` object, so vision never blocks the UI and the UI never blocks the socket.

---

## How it works

1. **Work-object registration.** An ArUco marker (`DICT_5X5_100`, ID `0`, 100 mm) is placed on the fixture. Corner 0 of that marker is the origin of the work-object frame — the same frame the robot program is taught in.
2. **Scale estimation.** The marker's known physical edge length divided by its measured edge length in pixels gives a millimetres-per-pixel factor for the work plane.
3. **Instance segmentation.** A YOLO segmentation model (`best.pt`) detects two classes — class `0` → *Busbar*, class `1` → *Cell*. Detections below **0.75** confidence are discarded.
4. **Pose extraction.** For each mask, the largest contour's image moments give the centroid, and `cv2.minAreaRect` gives the in-plane rotation angle.
5. **Coordinate transform.** The centroid is projected onto the marker's X and Y axes (corner 0 → corner 3 and corner 0 → corner 1) and scaled to millimetres.
6. **Operator confirmation.** The GUI lists every detection with its coordinates. The operator selects one and presses **Send to Robot** — nothing is transmitted automatically.
7. **Transmission.** The comm thread formats the target and writes it to the connected robot socket.

<p align="center">
  <img src="docs/detection.png" width="640" alt="Segmentation overlay with ArUco axes and labelled centroids">
</p>

---

## System architecture

```mermaid
flowchart LR
    CAM[USB RGB camera<br/>640 x 480] --> CT

    subgraph CT[Camera thread]
        A[ArUco detect<br/>DICT_5X5_100, ID 0] --> S[mm-per-pixel scale]
        S --> Y[YOLO seg inference<br/>best.pt, conf > 0.75]
        Y --> M[mask_centroid<br/>contour_angle]
        M --> T[pixel to ArUco XY]
    end

    CT -->|frame + objects| SD[(SharedData<br/>lock-protected)]

    SD -->|frame| G
    subgraph G[GUI thread - PyQt5]
        V[Live preview<br/>30 ms timer]
        L[Object list<br/>Get Coordinates]
        B[Send to Robot]
    end

    G -->|target_xyz + event| SD
    SD -->|new_target_event| RC[Robot comm thread<br/>TCP server :5000]
    RC -->|x,y#z| ROBOT[ABB controller<br/>RAPID socket client]
```

---

## Coordinate frame

The ArUco marker defines the work object. Everything the robot receives is expressed relative to it, so the fixture can be moved without re-teaching the robot program.

```
        corner 1
           o───────────────► Y  (corner 0 → corner 1)
           │
           │   ArUco ID 0
           │   100 mm
           │
  corner 0 o───────────────o corner 3
           │                ►  X  (corner 0 → corner 3)
           ▼
        origin (0, 0)

  scale:  mm_per_px = 100.0 / ||corner0 − corner1||
```

A detected centroid at pixel `p` becomes:

```
v = p − origin
X = (v · x̂) × mm_per_px
Y = (v · ŷ) × mm_per_px
Z = 0.0                      # RGB-only build; see Limitations
```

If marker ID 0 is not visible in a frame, the frame is still shown in the GUI but the detection list is cleared — no coordinates are produced without a valid work-object reference.

---

## Runtime data flow

```mermaid
sequenceDiagram
    participant Op as Operator
    participant GUI as VisionGUI
    participant SD as SharedData
    participant Cam as Camera thread
    participant Rob as Robot comm
    participant ABB as ABB controller

    Cam->>SD: frame + objects (every cycle)
    GUI->>SD: read frame (30 ms timer)
    ABB->>Rob: TCP connect
    Op->>GUI: Get Coordinates
    GUI->>SD: read objects snapshot
    GUI-->>Op: list of Busbar_n / Cell_n with X, Y, Z, angle
    Op->>GUI: select item + Send to Robot
    GUI->>SD: target_xyz, set new_target_event
    SD-->>Rob: event released
    Rob->>ABB: "X,Y#Z"
```

---

## Repository structure

```
robotic-disassembly/
├── main.py                       # Entry point — starts threads and the Qt event loop
├── gui.py                        # PyQt5 GUI: preview, object list, operator buttons
├── aruco_yolo_camera_thread.py   # Camera loop: ArUco + YOLO + coordinate transform
├── robot_comm_thread.py          # TCP server, sends targets to the robot controller
├── shared_data.py                # Lock, frame buffer, object dict, target, event
├── utils_geometry.py             # mask_centroid(), contour_angle()
├── utils_depth.py                # mask_based_average_depth() for RGB-D builds
└── best.pt                       # Trained YOLO segmentation weights
```

---

## Requirements

**Hardware**

- USB RGB camera (the code opens index `1`)
- Printed ArUco marker, `DICT_5X5_100`, ID `0`, **100 mm** square
- ABB robot with a RAPID socket-client program (or any TCP client for testing)

**Software**

- Python 3.9+
- `ultralytics`, `opencv-contrib-python`, `numpy`, `PyQt5`
- `pyrealsense2` — only if you enable the depth path in `utils_depth.py`

> `opencv-contrib-python` is required: the stock `opencv-python` wheel does not ship `cv2.aruco`.

---

## Installation

```bash
git clone https://github.com/nirmana96/robotic-disassembly.git
cd robotic-disassembly

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install ultralytics opencv-contrib-python numpy PyQt5
```

---

## Configuration

Values are currently set as constants in the source. Adjust before first run:

| Setting | File | Default | Notes |
| --- | --- | --- | --- |
| Camera index | `aruco_yolo_camera_thread.py` | `1` | Use `0` for a single built-in camera |
| Frame size | `aruco_yolo_camera_thread.py` | `640 × 480` | |
| ArUco dictionary | `aruco_yolo_camera_thread.py` | `DICT_5X5_100` | Must match the printed marker |
| `MARKER_SIZE_MM` | `aruco_yolo_camera_thread.py` | `100.0` | Measure the printed marker; scale accuracy depends on this |
| Confidence threshold | `aruco_yolo_camera_thread.py` | `0.75` | Lower to catch more detections, at the cost of false positives |
| Model weights | `aruco_yolo_camera_thread.py` | `best.pt` | |
| `ROBOT_IP` | `robot_comm_thread.py` | `192.168.125.210` | Interface the **PC** binds to, not the robot's address |
| `ROBOT_PORT` | `robot_comm_thread.py` | `5000` | |

---

## Running the system

```bash
python main.py
```

1. Place the ArUco marker in view and confirm the red/green axes are drawn on it.
2. Start the RAPID socket-client program on the robot; the console prints the client address once it connects.
3. Press **Get Coordinates** to snapshot the current detections.
4. Select a row and press **Send to Robot**.

<p align="center">
  <img src="docs/gui.png" width="720" alt="Application window: live preview and detected-object coordinate list">
</p>

The list shows each object as:

```
Busbar_1 : 124.8312,-45.9021/0.0000|87.4
              X        Y        Z    angle(deg)
```

---

## Robot communication protocol

The PC acts as the **server** and the robot as the **client**. Each target is sent as a single UTF-8 string with no terminator:

```
X,Y#Z

example:  124.8312,-45.9021#0.0000
```

- `,` separates X from Y
- `#` separates the planar coordinates from Z
- All values are millimetres, four decimal places, in the ArUco work-object frame

The RAPID side should split on `,` and `#` and build a `robtarget` in the work object registered to the marker. The orientation angle is shown in the GUI but is **not** part of the current message — extend the format if your gripper needs it.

---

## Current limitations

- **Z is a placeholder.** The active pipeline is RGB-only and every target is sent with `Z = 0.0`. `utils_depth.mask_based_average_depth()` implements median-filtered per-mask depth averaging for a RealSense D-series camera but is not yet wired into the camera thread.
- **Orientation is computed but not transmitted.** `contour_angle()` returns the `minAreaRect` angle, which is defined modulo 90° and carries no axis convention — it needs disambiguation before a gripper can use it directly.
- **Planar assumption.** The pixel-to-millimetre transform assumes all components lie in the marker's plane at roughly constant camera distance; out-of-plane height introduces parallax error.
- **Single marker.** Losing sight of ID 0 suspends coordinate output entirely.
- **Hard-coded constants.** Camera index, robot endpoint and thresholds live in the source rather than a config file.
- **No reconnection.** If the robot drops the connection the comm thread exits; restart the application.

---

## Roadmap

- [ ] Wire the RealSense depth path in so real Z reaches the robot
- [ ] Transmit orientation and resolve the `minAreaRect` angle ambiguity
- [ ] Hand–eye calibration to replace the planar marker transform
- [ ] Move constants into a YAML config
- [ ] Auto-reconnect and heartbeat on the robot socket
- [ ] Report per-detection confidence in the GUI list

---

## Author

**Nirmana Wijesingha** — MSc Artificial Intelligence and Automation, University West (Högskolan Väst)

Master thesis on machine vision for robotic EV battery disassembly.

---

## License

No license file is present. Add one (MIT is a common choice for thesis code) if you want to define how others may reuse this work.
