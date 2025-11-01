import re
from typing import Dict, Any, Tuple, List
from datetime import datetime


def _extract_amount(text: str) -> List[Tuple[str, float]]:
    """Extract monetary amounts from text. Returns list of (label, amount) tuples."""
    amounts = []
    
    # Pattern for currency amounts: ₹1234.56, $1234.56, INR 1234.56, etc.
    amount_patterns = [
        r'(?:₹|INR|Rs\.?|USD|EUR|\$)\s*(\d{1,3}(?:[,\.]\d{2,3})*(?:\.\d{2})?)',
        r'(\d{1,3}(?:[,\.]\d{2,3})*(?:\.\d{2})?)\s*(?:₹|INR|Rs\.?|USD|EUR|\$)',
        r'\b(\d{1,3}(?:[,\.]\d{2,3})*(?:\.\d{2})?)\b',  # Just numbers that look like amounts
    ]
    
    for pattern in amount_patterns:
        matches = re.finditer(pattern, text, re.IGNORECASE)
        for match in matches:
            amount_str = match.group(1).replace(',', '')
            try:
                amount = float(amount_str)
                if amount >= 1.0:  # Filter out small numbers that aren't amounts
                    amounts.append(amount)
            except ValueError:
                continue
    
    return amounts


def _extract_labeled_amount(text: str, labels: Tuple[str, ...]) -> Dict[str, float]:
    """Extract amounts associated with specific labels."""
    text_lower = text.lower()
    labeled_amounts = {}
    
    for label in labels:
        idx = text_lower.find(label)
        if idx != -1:
            # Look for amount in next 100 characters after label
            segment = text[idx:idx+150]
            amounts = _extract_amount(segment)
            if amounts:
                labeled_amounts[label] = max(amounts)  # Take the largest amount found
    
    return labeled_amounts


def _extract_company_name(text: str) -> str:
    """Extract company/vendor name from financial document."""
    # Common patterns for company names
    patterns = [
        # Lines starting with uppercase words (likely company name)
        r'^([A-Z][A-Za-z\s&.,]+(?:Ltd|Limited|Inc|Corp|LLC|Pvt|Private|Company|Co))',
        r'\b([A-Z][A-Za-z\s&.,]{3,30}(?:Ltd|Limited|Inc|Corp|LLC|Pvt))',
    ]
    
    lines = text.split('\n')
    for line in lines[:10]:  # Check first 10 lines
        line = line.strip()
        if len(line) > 5 and len(line) < 100:
            for pattern in patterns:
                m = re.search(pattern, line)
                if m:
                    return m.group(1).strip()
    
    # Fallback: look for lines with "invoice", "bill", "statement" followed by company name
    m = re.search(r'(?:invoice|bill|statement)[\s:]+([A-Z][A-Za-z\s&.,]{3,50})', text, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    
    return ""


def _extract_account_number(text: str) -> str:
    """Extract bank account number from statement."""
    # Bank account patterns (varies by country)
    patterns = [
        r'\baccount\s*(?:no|number|#)?[:\s]+([A-Z0-9-]{8,20})\b',
        r'\bacc[.\s]*(?:no|number|#)?[:\s]+([A-Z0-9-]{8,20})\b',
        r'\ba/c\s*(?:no|number|#)?[:\s]+([A-Z0-9-]{8,20})\b',
    ]
    
    for pattern in patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return ""


def _validate_date_format(date_str: str) -> bool:
    """Validate if date string is in a valid format."""
    if not date_str:
        return False
    
    # Common date patterns
    date_patterns = [
        r'\d{1,2}[\-/]\d{1,2}[\-/]\d{2,4}',  # DD/MM/YYYY
        r'\d{4}[\-/]\d{1,2}[\-/]\d{1,2}',  # YYYY-MM-DD
        r'\d{1,2}\s+\w{3,9}\s+\d{2,4}',  # DD Month YYYY
    ]
    
    for pattern in date_patterns:
        if re.match(pattern, date_str):
            return True
    return False


def _validate_amount_format(amount: float) -> bool:
    """Validate if amount is in valid range."""
    return 0.0 <= amount <= 999999999.99  # Reasonable upper limit


def _calculate_validation_score(fields: Dict[str, Any], doc_type: str) -> float:
    """Calculate validation confidence score based on field completeness."""
    required_fields = []
    optional_fields = []
    
    if doc_type == "Invoice":
        required_fields = ["document_number", "date", "total_amount", "company_name"]
        optional_fields = ["tax_amount", "subtotal", "due_date"]
    elif doc_type == "Bank Statement":
        required_fields = ["account_number", "date", "company_name"]
        optional_fields = ["balance", "statement_period"]
    
    score = 0.0
    required_weight = 0.8
    optional_weight = 0.2
    
    # Check required fields
    required_count = sum(1 for field in required_fields if fields.get(field))
    score += (required_count / len(required_fields)) * required_weight if required_fields else 0
    
    # Check optional fields
    optional_count = sum(1 for field in optional_fields if fields.get(field))
    score += (optional_count / len(optional_fields)) * optional_weight if optional_fields else 0
    
    return round(score, 2)


def validate_financial_document(text: str, doc_type: str = None) -> Dict[str, Any]:
    """
    Validate financial documents (Invoice or Bank Statement).
    
    Args:
        text: Extracted OCR text
        doc_type: Document type ('Invoice' or 'Bank Statement')
    
    Returns:
        Dictionary with extracted fields, validation status, and confidence score
    """
    text_lower = text.lower()
    
    # Detect document type if not provided
    if not doc_type:
        # Check for bank statement keywords
        if any(word in text_lower for word in ['bank statement', 'account statement', 'statement of account', 'account no', 'account number']):
            doc_type = "Bank Statement"
        # Check for invoice keywords
        elif any(word in text_lower for word in ['invoice', 'bill', 'tax invoice', 'sales invoice', 'purchase invoice']):
            doc_type = "Invoice"
        else:
            # Heuristic detection: Look for patterns typical of invoices
            # Check for invoice-like patterns
            invoice_patterns = [
                r'\binv[-\s]?[#:]?\s*\d+',  # INV-12345
                r'\bbill[-\s]?[#:]?\s*\d+',  # BILL-12345
                r'\binvoice\s*(?:no|number|id)',  # Invoice No
                r'\btotal[:\s]*₹?\s*\d+',  # Total: ₹1000
                r'\bsubtotal[:\s]*₹?\s*\d+',  # Subtotal
                r'\b(?:cgst|sgst|igst)[:\s]*₹?\s*\d+',  # Tax labels
                r'\bdue\s+date',  # Due date (common in invoices)
                r'\bgstin\s*[:]?\s*[0-9A-Z]{15}',  # GSTIN
            ]
            
            # Check for bank statement patterns
            bank_patterns = [
                r'\baccount\s*(?:no|number|#)',
                r'\baccount\s+statement',
                r'\bstatement\s+period',
                r'\bclosing\s+balance',
                r'\bopening\s+balance',
            ]
            
            invoice_score = sum(1 for pattern in invoice_patterns if re.search(pattern, text, re.IGNORECASE))
            bank_score = sum(1 for pattern in bank_patterns if re.search(pattern, text, re.IGNORECASE))
            
            # Check for amounts (invoices typically have multiple amounts)
            amounts = _extract_amount(text)
            has_multiple_amounts = len(amounts) >= 2
            
            # If we have invoice patterns or multiple amounts with company name, it's likely an invoice
            if invoice_score > 0 or (has_multiple_amounts and invoice_score >= bank_score):
                doc_type = "Invoice"
            elif bank_score > 0:
                doc_type = "Bank Statement"
            else:
                # Default to Invoice if we have financial-like structure
                company_name = _extract_company_name(text)
                if company_name and has_multiple_amounts:
                    doc_type = "Invoice"
                else:
                    doc_type = "Financial Document"
    
    # Extract company/vendor name
    company_name = _extract_company_name(text)
    
    # Extract document number
    document_number = ""
    if doc_type == "Invoice":
        # Invoice number patterns
        patterns = [
            (r'\binv[-\s]?[#:]?\s*([A-Z0-9-]+)', 1),
            (r'\bbill[-\s]?[#:]?\s*([A-Z0-9-]+)', 1),
            (r'\binvoice\s*(?:no|number|id|#)?[:\s]+([A-Z0-9-]+)', 1),
        ]
        for pattern, group_num in patterns:
            m = re.search(pattern, text, re.IGNORECASE)
            if m and m.group(group_num):
                document_number = m.group(group_num).strip()
                break
    elif doc_type == "Bank Statement":
        document_number = _extract_account_number(text)
        if not document_number:
            # Try statement number
            m = re.search(r'statement\s*(?:no|number|#)?[:\s]+([A-Z0-9-]+)', text, re.IGNORECASE)
            if m:
                document_number = m.group(1).strip()
    
    # Extract dates
    date_patterns = [
        r'\b(\d{1,2}[\-/]\d{1,2}[\-/]\d{2,4})\b',  # DD/MM/YYYY
        r'\b(\d{4}[\-/]\d{1,2}[\-/]\d{1,2})\b',  # YYYY-MM-DD
    ]
    dates = []
    for pattern in date_patterns:
        dates.extend(re.findall(pattern, text))
    
    document_date = dates[0] if dates else ""
    
    # Extract amounts
    amounts = _extract_amount(text)
    
    # Extract labeled amounts
    amount_labels = ("total", "subtotal", "tax", "cgst", "sgst", "igst", "discount", "balance")
    labeled_amounts = _extract_labeled_amount(text, amount_labels)
    
    # Organize amounts
    total_amount = 0.0
    tax_amount = 0.0
    subtotal = 0.0
    
    if "total" in labeled_amounts:
        total_amount = labeled_amounts["total"]
    elif amounts:
        total_amount = max(amounts)  # Largest amount is usually total
    
    if "subtotal" in labeled_amounts:
        subtotal = labeled_amounts["subtotal"]
    
    # Sum tax amounts
    tax_labels = ["tax", "cgst", "sgst", "igst"]
    for label in tax_labels:
        if label in labeled_amounts:
            tax_amount += labeled_amounts[label]
    
    # Extract due date for invoices
    due_date = ""
    if doc_type == "Invoice":
        m = re.search(r'\bdue\s+date[:\s]+(\d{1,2}[\-/]\d{1,2}[\-/]\d{2,4})', text_lower)
        if m:
            due_date = m.group(1)
    
    # Extract statement period for bank statements
    statement_period = ""
    if doc_type == "Bank Statement":
        m = re.search(r'statement\s+period[:\s]+([^\n]{10,30})', text_lower)
        if m:
            statement_period = m.group(1).strip()
    
    # Build extracted data
    extracted_fields = {
        "company_name": company_name,
        "document_number": document_number,
        "date": document_date,
        "total_amount": round(total_amount, 2) if total_amount else None,
        "tax_amount": round(tax_amount, 2) if tax_amount else None,
        "subtotal": round(subtotal, 2) if subtotal else None,
        "due_date": due_date if doc_type == "Invoice" else None,
        "statement_period": statement_period if doc_type == "Bank Statement" else None,
        "account_number": _extract_account_number(text) if doc_type == "Bank Statement" else None,
        "balance": labeled_amounts.get("balance", None),
    }
    
    # Validate formats
    validation_results = {
        "date_format_valid": _validate_date_format(document_date),
        "amount_format_valid": _validate_amount_format(total_amount) if total_amount else False,
        "required_fields_present": bool(document_number and document_date and company_name),
    }
    
    # Field status
    fields_status = {
        "Company Name": "Valid" if company_name else "Missing",
        "Document Number": "Valid" if document_number else "Missing",
        "Date": "Valid" if document_date else "Missing",
        "Total Amount": "Valid" if total_amount else "Missing",
    }
    
    if doc_type == "Invoice":
        fields_status["Tax Amount"] = "Valid" if tax_amount else "Missing"
        fields_status["Due Date"] = "Valid" if due_date else "Missing"
    elif doc_type == "Bank Statement":
        fields_status["Account Number"] = "Valid" if extracted_fields["account_number"] else "Missing"
        fields_status["Balance"] = "Valid" if extracted_fields["balance"] else "Missing"
    
    # Calculate confidence score
    confidence_score = _calculate_validation_score(extracted_fields, doc_type)
    
    return {
        "document_type": doc_type,
        "extracted_data": extracted_fields,
        "validation_results": validation_results,
        "fields": fields_status,
        "confidence_score": confidence_score,
    }

