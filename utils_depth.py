import numpy as np

def mask_based_average_depth(depth_frame, mask):
    depths = []

    h, w = mask.shape
    for y in range(h):
        for x in range(w):
            if mask[y, x] > 0.5:
                d = depth_frame.get_distance(x, y)
                if 0.1 < d < 2.0:
                    depths.append(d)

    if not depths:
        return None

    depths = np.array(depths)
    median = np.median(depths)

    filtered = depths[np.abs(depths - median) < 0.02]

    return float(filtered.mean()) if len(filtered) else float(median)
