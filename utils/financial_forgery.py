import os
import cv2
import numpy as np
from typing import Tuple, Dict, Any


def detect_financial_forgery(image_path: str, templates_dir: str = "financial_templates") -> Tuple[bool, float, Dict[str, Any]]:
    """
    Detect forgery in financial documents using OpenCV.
    
    Checks:
    - Layout consistency with templates
    - Logo position alignment
    - Font/alignment inconsistencies
    - Text alignment issues
    
    Returns:
        (is_forged, confidence, details_dict)
    """
    image = cv2.imread(image_path)
    if image is None:
        return False, 0.0, {"error": "Could not load image"}
    
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    
    forgery_details = {
        "layout_match": False,
        "logo_detected": False,
        "alignment_score": 0.0,
        "font_consistency": 0.0,
        "text_alignment": 0.0,
    }
    
    # 1. Layout Template Matching
    layout_score = _check_layout_template(gray, templates_dir)
    forgery_details["layout_match"] = layout_score > 0.6
    forgery_details["layout_score"] = layout_score
    
    # 2. Logo Detection and Position Check
    logo_result = _check_logo_position(gray)
    forgery_details["logo_detected"] = logo_result["detected"]
    forgery_details["logo_position"] = logo_result["position"]
    forgery_details["logo_score"] = logo_result["score"]
    
    # 3. Text Alignment Analysis
    alignment_score = _analyze_text_alignment(gray)
    forgery_details["text_alignment"] = alignment_score
    forgery_details["alignment_score"] = alignment_score
    
    # 4. Font Consistency Check (via line thickness analysis)
    font_score = _check_font_consistency(gray)
    forgery_details["font_consistency"] = font_score
    
    # Calculate overall forgery confidence
    # Lower scores indicate potential forgery
    scores = [
        layout_score if layout_score > 0 else 0.5,  # Default if no template
        logo_result["score"],
        alignment_score,
        font_score,
    ]
    
    avg_score = sum(scores) / len(scores) if scores else 0.5
    is_forged = avg_score < 0.5  # Threshold for forgery detection
    confidence = 1.0 - avg_score if is_forged else avg_score
    
    return is_forged, confidence, forgery_details


def _check_layout_template(gray: np.ndarray, templates_dir: str) -> float:
    """Check if document layout matches known templates."""
    if not os.path.isdir(templates_dir):
        return 0.0  # No templates available
    
    max_score = 0.0
    for filename in os.listdir(templates_dir):
        template_path = os.path.join(templates_dir, filename)
        if not os.path.isfile(template_path):
            continue
        
        template = cv2.imread(template_path, cv2.IMREAD_GRAYSCALE)
        if template is None:
            continue
        
        # Resize template to match document if needed
        if gray.shape != template.shape:
            template = cv2.resize(template, (gray.shape[1], gray.shape[0]))
        
        # Template matching
        result = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, _ = cv2.minMaxLoc(result)
        
        max_score = max(max_score, max_val)
    
    return float(max_score)


def _check_logo_position(gray: np.ndarray) -> Dict[str, Any]:
    """Detect logo and check its position consistency."""
    # Convert to binary for better logo detection
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    
    # Look for rectangular regions in top-left or top-center (common logo positions)
    h, w = gray.shape
    top_region = binary[0:int(h*0.3), :]  # Top 30% of image
    
    # Find contours (potential logo regions)
    contours, _ = cv2.findContours(top_region, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    logo_detected = False
    position = None
    score = 0.5  # Default neutral score
    
    if contours:
        # Filter contours by size (logos are typically medium-sized)
        min_area = (h * w) * 0.001  # At least 0.1% of image
        max_area = (h * w) * 0.1    # At most 10% of image
        
        valid_contours = [c for c in contours if min_area < cv2.contourArea(c) < max_area]
        
        if valid_contours:
            logo_detected = True
            # Get bounding box of largest contour
            largest = max(valid_contours, key=cv2.contourArea)
            x, y, bw, bh = cv2.boundingRect(largest)
            
            position = {"x": x, "y": y, "width": bw, "height": bh}
            
            # Score based on position (logos usually in top-left or top-center)
            if x < w * 0.3:  # Left side
                score = 0.8
            elif x < w * 0.5:  # Center
                score = 0.7
            else:  # Right side (less common)
                score = 0.5
    
    return {
        "detected": logo_detected,
        "position": position,
        "score": score,
    }


def _analyze_text_alignment(gray: np.ndarray) -> float:
    """Analyze text alignment consistency (horizontal lines should be aligned)."""
    # Use edge detection to find text lines
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    
    # Use HoughLines to detect horizontal lines
    lines = cv2.HoughLines(edges, 1, np.pi/180, threshold=100)
    
    if lines is None or len(lines) < 5:
        return 0.5  # Not enough lines to analyze
    
    # Extract horizontal lines (theta ≈ 0 or ≈ π)
    horizontal_lines = []
    for line in lines:
        rho, theta = line[0]
        # Check if line is approximately horizontal (theta ≈ 0 or ≈ π)
        if abs(theta) < 0.1 or abs(theta - np.pi) < 0.1:
            horizontal_lines.append(rho)
    
    if len(horizontal_lines) < 3:
        return 0.5
    
    # Calculate alignment score based on line spacing consistency
    horizontal_lines.sort()
    spacings = [horizontal_lines[i+1] - horizontal_lines[i] 
                for i in range(len(horizontal_lines)-1)]
    
    if not spacings:
        return 0.5
    
    # Calculate coefficient of variation (lower = more consistent = better)
    mean_spacing = np.mean(spacings)
    std_spacing = np.std(spacings)
    
    if mean_spacing == 0:
        return 0.5
    
    cv_score = std_spacing / mean_spacing
    # Convert to 0-1 score (lower CV = higher score)
    alignment_score = max(0.0, 1.0 - cv_score)
    
    return float(alignment_score)


def _check_font_consistency(gray: np.ndarray) -> float:
    """Check font consistency by analyzing stroke width variation."""
    # Convert to binary
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    
    # Use distance transform to estimate stroke width
    dist = cv2.distanceTransform(binary, cv2.DIST_L2, 5)
    
    # Find text regions (non-zero distance values)
    text_mask = dist > 0
    if not np.any(text_mask):
        return 0.5
    
    stroke_widths = dist[text_mask]
    
    # Calculate consistency (lower variance = more consistent fonts)
    mean_width = np.mean(stroke_widths)
    std_width = np.std(stroke_widths)
    
    if mean_width == 0:
        return 0.5
    
    cv_width = std_width / mean_width
    # Lower CV means more consistent fonts (higher score)
    consistency_score = max(0.0, 1.0 - cv_width * 2)  # Scale factor
    
    return float(consistency_score)

