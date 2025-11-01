import os
import io
from typing import Tuple, List, Dict

import cv2
import numpy as np
from PIL import Image
from pdf2image import convert_from_path

# Try to import Tesseract, fallback to EasyOCR if not available
_tesseract_available = False
_easyocr_reader = None

try:
    import pytesseract
    # Test if Tesseract is available
    try:
        pytesseract.get_tesseract_version()
        _tesseract_available = True
    except Exception:
        pass
except ImportError:
    pass

# Initialize EasyOCR reader (lazy loading)
try:
    import easyocr
    _easyocr_available = True
except ImportError:
    _easyocr_available = False


def _get_easyocr_reader():
    """Lazy load EasyOCR reader (first call downloads models)"""
    global _easyocr_reader
    if _easyocr_reader is None and _easyocr_available:
        _easyocr_reader = easyocr.Reader(['en'])
    return _easyocr_reader


def preprocess_image(image):
    """Enhance image quality for better OCR"""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    denoised = cv2.fastNlMeansDenoising(gray)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
    enhanced = clahe.apply(denoised)
    return enhanced


def _read_image(filepath: str) -> List[np.ndarray]:
    """Load image(s) from path. If PDF, convert each page to image array."""
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".pdf":
        pages: List[Image.Image] = convert_from_path(filepath)
        images = []
        for page in pages:
            images.append(cv2.cvtColor(np.array(page), cv2.COLOR_RGB2BGR))
        return images
    image = cv2.imread(filepath)
    return [image] if image is not None else []


def _ocr_image_tesseract(image: np.ndarray) -> Tuple[str, float]:
    """Run Tesseract OCR and compute mean confidence from word-level data."""
    processed = preprocess_image(image)
    pil_img = Image.fromarray(processed)
    data = pytesseract.image_to_data(pil_img, output_type=pytesseract.Output.DICT)
    words = data.get("text", [])
    confs = data.get("conf", [])
    texts: List[str] = []
    valid_confs: List[float] = []
    for word, conf in zip(words, confs):
        if word and word.strip() and conf != "-1":
            texts.append(word.strip())
            try:
                valid_confs.append(float(conf))
            except Exception:
                pass
    text = " ".join(texts)
    mean_conf = (sum(valid_confs) / len(valid_confs) / 100.0) if valid_confs else 0.0
    return text, mean_conf


def _ocr_image_easyocr(image: np.ndarray) -> Tuple[str, float]:
    """Run EasyOCR and compute mean confidence."""
    reader = _get_easyocr_reader()
    if reader is None:
        return "", 0.0
    
    processed = preprocess_image(image)
    results = reader.readtext(processed, detail=1)
    
    texts: List[str] = []
    confs: List[float] = []
    for (bbox, text, confidence) in results:
        if text and text.strip():
            texts.append(text.strip())
            confs.append(float(confidence))
    
    text = " ".join(texts)
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    return text, mean_conf


def _ocr_image(image: np.ndarray) -> Tuple[str, float]:
    """Run OCR using available engine (Tesseract preferred, EasyOCR fallback)."""
    if _tesseract_available:
        try:
            return _ocr_image_tesseract(image)
        except Exception:
            # Fallback to EasyOCR if Tesseract fails
            pass
    
    if _easyocr_available:
        try:
            return _ocr_image_easyocr(image)
        except Exception:
            pass
    
    # If both fail, return empty
    return "", 0.0


def extract_text_from_file(filepath: str) -> Tuple[str, float]:
    """
    Extract text from an image or PDF using Tesseract (preferred) or EasyOCR (fallback).
    Returns (full_text, confidence in 0..1).
    """
    images = _read_image(filepath)
    if not images:
        return "", 0.0
    combined_text: List[str] = []
    confs: List[float] = []
    for img in images:
        text, conf = _ocr_image(img)
        if text:
            combined_text.append(text)
        confs.append(conf)
    full_text = "\n".join(combined_text).strip()
    overall_conf = sum(confs) / len(confs) if confs else 0.0
    return full_text, overall_conf