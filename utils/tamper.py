import os
from typing import Tuple

import cv2
import numpy as np


def _load_reference_templates(templates_dir: str):
    if not os.path.isdir(templates_dir):
        return []
    refs = []
    for name in os.listdir(templates_dir):
        path = os.path.join(templates_dir, name)
        if not os.path.isfile(path):
            continue
        img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if img is not None:
            refs.append((name, img))
    return refs


def check_tampering(image_path: str, templates_dir: str = "ref_templates") -> Tuple[bool, float]:
    """
    Heuristic tampering detection:
    - Template match against known references
    - ORB keypoint match score threshold
    Returns: (tampered_flag, tamper_confidence)
    """
    image = cv2.imread(image_path)
    if image is None:
        return False, 0.0

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    references = _load_reference_templates(templates_dir)
    if not references:
        # No references available; cannot determine tampering
        return False, 0.0

    # Template matching score (normalized max for all refs)
    template_scores = []
    for _, ref in references:
        h, w = ref.shape[:2]
        if gray.shape[0] < h or gray.shape[1] < w:
            continue
        res = cv2.matchTemplate(gray, ref, cv2.TM_CCOEFF_NORMED)
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
        template_scores.append(float(max_val))

    best_template_score = max(template_scores) if template_scores else 0.0

    # ORB keypoints consistency
    orb = cv2.ORB_create(nfeatures=1000)
    kp1, des1 = orb.detectAndCompute(gray, None)
    keypoint_ratio_scores = []
    for _, ref in references:
        kp2, des2 = orb.detectAndCompute(ref, None)
        if des1 is None or des2 is None:
            continue
        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        matches = bf.match(des1, des2)
        matches = sorted(matches, key=lambda x: x.distance)
        num_good = sum(1 for m in matches if m.distance < 40)
        ratio = num_good / max(1, len(kp2))
        keypoint_ratio_scores.append(ratio)

    best_keypoint_ratio = max(keypoint_ratio_scores) if keypoint_ratio_scores else 0.0

    # Heuristic decision: if both are low, likely tampered/mismatched
    # Thresholds chosen conservatively; tune with real data
    is_match = (best_template_score >= 0.6) or (best_keypoint_ratio >= 0.15)
    tampered = not is_match

    # Confidence reflects deviation from expected match
    tamper_confidence = float(1.0 - min(1.0, max(best_template_score, best_keypoint_ratio)))
    return tampered, tamper_confidence


