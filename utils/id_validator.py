import re
from typing import Dict, Any, Tuple


DATE_PATTERNS = [
    r"\b(\d{2})[\-/](\d{2})[\-/](\d{4})\b",  # DD/MM/YYYY or DD-MM-YYYY
    r"\b(\d{4})[\-/](\d{2})[\-/](\d{2})\b",  # YYYY-MM-DD or YYYY/MM/DD
]


def _extract_date(text: str) -> str:
    for pat in DATE_PATTERNS:
        m = re.search(pat, text)
        if m:
            return m.group(0)
    return ""


def _extract_by_label(text: str, label_variants: Tuple[str, ...]) -> str:
    lowered = text.lower()
    for label in label_variants:
        idx = lowered.find(label)
        if idx != -1:
            # Grab the next line/segment after the label
            seg = text[idx: idx + 200]
            parts = seg.split(":", 1)
            if len(parts) == 2:
                val = parts[1].split("\n")[0].strip()
                return re.sub(r"[^A-Za-z0-9\-/\s]", "", val).strip()
    return ""


def _detect_document_type(text: str) -> str:
    """
    Detect document type using keyword matching and pattern recognition.
    Returns: Aadhaar, PAN Card, Invoice, Passport, Driver License, ID Card, or Identity Document
    """
    text_lower = text.lower()
    text_upper = text.upper()
    
    # Priority 1: Aadhaar Card Detection (Check FIRST - very specific pattern)
    aadhaar_keywords = ['aadhaar', 'aadhar', 'आधार', 'uidai', 'enrolment']
    aadhaar_patterns = [
        r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b",  # 12-digit format: XXXX XXXX XXXX
        r"\b\d{12}\b",  # 12 consecutive digits
    ]
    
    if any(keyword in text_lower for keyword in aadhaar_keywords):
        return "Aadhaar Card"
    
    # Check Aadhaar pattern (12 digits in groups)
    for pattern in aadhaar_patterns:
        matches = re.findall(pattern, text)
        if matches:
            # Verify it's actually 12 digits total
            for match in matches:
                digits_only = re.sub(r'[^\d]', '', match)
                if len(digits_only) == 12:
                    return "Aadhaar Card"
    
    # Priority 2: PAN Card Detection (Check SECOND - very specific format)
    pan_keywords = ['pan', 'permanent account number', 'income tax', 'incometax']
    pan_pattern = r"\b[A-Z]{5}\d{4}[A-Z]{1}\b"  # Exact PAN format: 5 letters + 4 digits + 1 letter
    
    if any(keyword in text_lower for keyword in pan_keywords):
        return "PAN Card"
    
    if re.search(pan_pattern, text_upper):
        return "PAN Card"
    
    # Priority 3: Invoice Detection (Enhanced)
    invoice_keywords = [
        'invoice', 'bill', 'tax invoice', 'gst invoice', 'gstin', 
        'invoice no', 'bill no', 'invoice number', 'bill number',
        'sales invoice', 'purchase invoice', 'commercial invoice',
        'invoice date', 'bill date', 'invoice amount', 'bill amount',
        'total amount', 'subtotal', 'taxable amount', 'cgst', 'sgst',
        'igst', 'tax invoice no', 'invoice id', 'bill id',
        'invoiced', 'billed', 'invoice to', 'bill to', 'shipped to',
        'billing address', 'shipping address', 'payment terms',
        'due date', 'payment due', 'invoice summary', 'bill summary'
    ]
    invoice_patterns = [
        r'\binv[-\s]?[#:]?\s*\d+',  # INV-12345, INV#12345, INV: 12345
        r'\bbill[-\s]?[#:]?\s*\d+',  # BILL-12345, BILL#12345
        r'\binvoice\s*(?:no|number|id|#)?[:\s]*\d+',  # Invoice No: 12345, Invoice# 12345
        r'\btax\s+invoice[-\s]?\d+',  # Tax Invoice 12345
        r'\bgstin\s*[:]?\s*[0-9A-Z]{15}',  # GSTIN: 29ABCDE1234F1Z5
        r'\binvoice\s+date',  # Invoice Date
        r'\bbill\s+date',  # Bill Date
        r'\btotal[:\s]*₹?\s*\d+',  # Total: ₹1000 or Total 1000
        r'\bsubtotal[:\s]*₹?\s*\d+',  # Subtotal
        r'\b(inv|bill)[-\s]?\d{4,}',  # INV-2024001 or BILL-2024001
    ]
    
    # Check for invoice keywords (more aggressive matching)
    text_words = text_lower.split()
    for keyword in invoice_keywords:
        if keyword in text_lower:
            return "Invoice"
    
    # Check for invoice patterns
    for pattern in invoice_patterns:
        if re.search(pattern, text_lower, re.IGNORECASE):
            return "Invoice"
    
    # Additional check: Look for common invoice phrases
    invoice_phrases = [
        r'invoice\s+to', r'bill\s+to', r'ship\s+to', r'billing\s+address',
        r'payment\s+terms', r'due\s+date', r'payment\s+due',
        r'item\s+description', r'quantity', r'unit\s+price', r'amount',
        r'tax\s+rate', r'discount', r'shipping\s+charges'
    ]
    phrase_count = sum(1 for phrase in invoice_phrases if re.search(phrase, text_lower))
    if phrase_count >= 2:  # If 2 or more invoice phrases found, likely an invoice
        return "Invoice"
    
    # Priority 4: Passport Detection
    passport_keywords = ['passport', 'pass port', 'passeport', 'pasaporte']
    if any(keyword in text_lower for keyword in passport_keywords):
        return "Passport"
    
    # Priority 5: Driver License Detection (Check after Aadhaar/PAN to avoid false positives)
    driver_keywords = ['driver', 'driving', 'licence', 'license', 'dvla', 'dmv']
    # Note: 'dl' is removed from keywords as it might match other things
    
    # Only check driver license if we have strong indicators
    if any(keyword in text_lower for keyword in driver_keywords):
        # Additional check: make sure it's not a PAN card (which has similar pattern)
        if not re.search(pan_pattern, text_upper):
            return "Driver License"
    
    # Priority 6: ID Card Detection
    id_keywords = ['identity card', 'id card', 'national id', 'citizen id']
    if any(keyword in text_lower for keyword in id_keywords):
        return "ID Card"
    
    # Pattern-based detection (fallback) - More specific patterns only
    # Passport patterns: Very specific to avoid conflicts
    passport_patterns = [
        r"\b[A-PR-WYa-pr-wy][A-Z]{1}\d{7}\b",  # US/UK format: A1234567
        r"P[A-Z]\d{7,9}",  # Some countries: P followed by letter and 7-9 digits
    ]
    
    # Check passport patterns (only if not already detected)
    for pattern in passport_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return "Passport"
    
    # Driver License patterns - very specific to avoid false positives
    dl_patterns = [
        r"\b[A-Z]{2}\d{2}\s?\d{11}\b",  # UK format: AB1234567890
        r"DL[-\s]?[A-Z0-9]{6,12}",  # DL prefix format
        r"DLN[-\s]?\d{6,10}",  # DLN (Driver License Number) prefix
    ]
    
    # Check driver license patterns (only if not already detected)
    for pattern in dl_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return "Driver License"
    
    # Look for common document phrases (fallback)
    if re.search(r'\b(passport|pass)\s*(no|number|#)', text_lower):
        return "Passport"
    if re.search(r'\b(driving|driver)\s*(license|licence)', text_lower):
        return "Driver License"
    
    # If we have name, DOB, and document number, it's likely an identity document
    # Check if we have enough information to be a valid ID
    has_name = bool(_extract_by_label(text, ("name", "full name", "surname", "given name")))
    has_dob = bool(_extract_by_label(text, ("date of birth", "dob", "birth", "born")) or _extract_date(text))
    has_doc_num = bool(re.search(r'\b[A-Z0-9]{6,15}\b', text))
    
    if has_name and (has_dob or has_doc_num):
        return "Identity Document"  # Generic identity document
    
    return "Unknown Document"


def validate_identity_document(text: str) -> Dict[str, Any]:
    doc_type = _detect_document_type(text)
    text_lower = text.lower()

    # Extract fields using labels and regex fallbacks (document-specific)
    full_name = ""
    if doc_type == "Aadhaar Card":
        full_name = _extract_by_label(text, ("name", "full name", "s/o", "s/o:", "son of", "daughter of", "d/o", "d/o:"))
    elif doc_type == "PAN Card":
        full_name = _extract_by_label(text, ("name", "full name", "income tax", "card holder"))
    elif doc_type == "Invoice":
        # Invoices have different labels
        full_name = _extract_by_label(text, ("invoice to", "bill to", "sold to", "customer name", "client name", "billing to", "ship to", "name"))
    else:
        full_name = _extract_by_label(text, ("name", "full name", "surname", "given name", "holder name"))
    
    if not full_name:
        # fallback: a line starting with uppercase words (2-4 words)
        m = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\b", text)
        full_name = m.group(1) if m else ""

    date_of_birth = ""
    if doc_type == "Aadhaar Card":
        date_of_birth = _extract_by_label(text, ("dob", "date of birth", "year of birth", "yob"))
    elif doc_type == "Invoice":
        # Invoice date instead of DOB
        date_of_birth = _extract_by_label(text, ("invoice date", "bill date", "date", "invoice dated", "dated"))
    else:
        date_of_birth = _extract_by_label(text, ("date of birth", "dob", "birth", "born", "birth date"))
    
    if not date_of_birth:
        date_of_birth = _extract_date(text)

    expiry_date = ""
    if doc_type == "PAN Card":
        # PAN cards don't typically have expiry dates
        expiry_date = ""
    elif doc_type == "Invoice":
        # Invoices have due dates instead of expiry
        expiry_date = _extract_by_label(text, ("due date", "payment due", "payable by", "payment deadline", "due by", "pay before"))
        if not expiry_date:
            # Try to find date after "due"
            m = re.search(r'\bdue[\s:]+(\d{1,2}[\-/]\d{1,2}[\-/]\d{2,4})', text_lower)
            if m:
                expiry_date = m.group(1)
    else:
        expiry_date = _extract_by_label(text, ("expiry", "expires", "valid until", "exp", "valid till"))
    
    if not expiry_date and doc_type != "PAN Card":
        expiry_date = _extract_date(text)

    # Document number extraction based on document type
    document_number = ""
    if doc_type == "Aadhaar Card":
        # Aadhaar: 12 digits in format XXXX XXXX XXXX
        m = re.search(r"\b(\d{4}[\s-]?\d{4}[\s-]?\d{4})\b", text)
        if m:
            document_number = re.sub(r'[\s-]', '', m.group(1))  # Remove spaces/dashes
        else:
            # Try 12 consecutive digits
            m = re.search(r"\b(\d{12})\b", text)
            document_number = m.group(1) if m else ""
    elif doc_type == "PAN Card":
        # PAN: 5 letters + 4 digits + 1 letter (e.g., ABCDE1234F)
        m = re.search(r"\b([A-Z]{5}\d{4}[A-Z]{1})\b", text.upper())
        document_number = m.group(1) if m else ""
    elif doc_type == "Invoice":
        # Invoice number patterns (more comprehensive)
        patterns = [
            (r'\binv[-\s]?[#:]?\s*([A-Z0-9-]+)', 1),  # INV-12345, INV#12345, INV: 12345
            (r'\bbill[-\s]?[#:]?\s*([A-Z0-9-]+)', 1),  # BILL-12345, BILL#12345
            (r'\binvoice\s*(?:no|number|id|#)?[:\s]+([A-Z0-9-]+)', 1),  # Invoice No: 12345, Invoice# ABC-123
            (r'\btax\s+invoice[-\s]+([A-Z0-9-]+)', 1),  # Tax Invoice 12345
            (r'\binvoice\s+id[:\s]+([A-Z0-9-]+)', 1),  # Invoice ID: INV-2024-001
            (r'\bbill\s+(?:no|number|id)[:\s]+([A-Z0-9-]+)', 1),  # Bill No: BILL-123
            (r'\b(inv|bill)[-\s]?(\d{4,})', 2),  # INV-2024001 or BILL-2024001 (use group 2)
        ]
        for pattern, group_num in patterns:
            m = re.search(pattern, text, re.IGNORECASE)
            if m and m.group(group_num):
                document_number = m.group(group_num).strip()
                break
        # If still not found, try to find any alphanumeric code after "invoice" or "bill"
        if not document_number:
            m = re.search(r'\b(?:invoice|bill)[\s:]+([A-Z0-9]{3,}[-\s]?[A-Z0-9]*)', text, re.IGNORECASE)
            if m:
                document_number = m.group(1).strip()
    elif doc_type == "Passport":
        m = re.search(r"\b([A-PR-WYa-pr-wy][A-Z]{1}\d{7})\b", text)
        document_number = m.group(1) if m else ""
    elif doc_type == "Driver License":
        # Very generic; varies a lot across jurisdictions
        patterns = [
            r"\b([A-Z]{2}\d{2}\s?\d{11})\b",  # UK format
            r"DL[-\s]?([A-Z0-9]{6,12})",  # DL prefix
        ]
        for pattern in patterns:
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                document_number = m.group(1)
                break
    else:
        # Generic: try to find alphanumeric document numbers
        m = re.search(r"\b([A-Z0-9]{6,15})\b", text)
        document_number = m.group(1) if m else ""

    # Validate completeness and format (document-specific)
    fields_status: Dict[str, str] = {}
    fields_status["Full Name"] = "Valid" if full_name else "Missing"
    
    if doc_type == "Invoice":
        # Invoices may not have DOB
        fields_status["Invoice Date"] = "Valid" if date_of_birth else "Missing"
    else:
        fields_status["Date of Birth"] = "Valid" if date_of_birth else "Missing"
    
    fields_status["Document Number"] = "Valid" if document_number else "Missing"
    
    if doc_type == "PAN Card":
        # PAN cards don't have expiry dates
        fields_status["Expiry Date"] = "N/A"
    elif doc_type == "Invoice":
        fields_status["Due Date"] = "Valid" if expiry_date else "Missing"
    else:
        fields_status["Expiry Date"] = "Valid" if expiry_date else "Missing"

    extracted = {
        "full_name": full_name,
        "date_of_birth": date_of_birth,
        "document_number": document_number,
        "expiry_date": expiry_date,
        "document_type": doc_type,
    }

    return {
        "document_type": doc_type,
        "extracted_data": extracted,
        "fields": fields_status,
    }


