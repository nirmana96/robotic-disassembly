import cv2
import numpy as np

def mask_centroid(mask):
    contours, _ = cv2.findContours(
        mask.astype("uint8"),
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    if not contours:
        return None, None

    cnt = max(contours, key=cv2.contourArea)
    M = cv2.moments(cnt)

    if M["m00"] == 0:
        return None, None

    cx = int(M["m10"] / M["m00"])
    cy = int(M["m01"] / M["m00"])

    return (cx, cy), cnt


def contour_angle(contour):
    rect = cv2.minAreaRect(contour)
    return rect[-1]
