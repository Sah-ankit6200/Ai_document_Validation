from flask import Flask, render_template, request, redirect, url_for
import os
from werkzeug.utils import secure_filename
from utils.ocr_reader import extract_text_from_file
from utils.id_validator import validate_identity_document
from utils.financial_validator import validate_financial_document
from utils.financial_forgery import detect_financial_forgery
from utils.tamper import check_tampering
from utils.db import init_db, save_result, save_financial_result

UPLOAD_FOLDER = 'uploads'

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

@app.route('/')
def landingg():
    return render_template('landingg.html')

@app.route('/upload')
def upload():
    return render_template('index.html')

@app.route('/validate', methods=['POST'])
def validate():
    file = request.files['document']
    if file:
        filename = secure_filename(file.filename)
        if not filename:
            return 'Invalid filename', 400
            
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        try:
            file.save(filepath)
        except Exception as e:
            return f'Error saving file: {str(e)}', 500

        # Extract text using OCR
        try:
            text, ocr_conf = extract_text_from_file(filepath)
        except Exception as e:
            text = ""
            ocr_conf = 0.0
        
        # Detect document type and use appropriate validator
        text_lower = text.lower()
        
        # Enhanced financial document detection
        financial_keywords = [
            'invoice', 'bill', 'tax invoice', 'bank statement', 
            'account statement', 'statement of account', 'gst invoice',
            'sales invoice', 'purchase invoice', 'commercial invoice'
        ]
        financial_patterns = [
            r'\binv[-\s]?[#:]?\s*\d+',  # INV-12345
            r'\bbill[-\s]?[#:]?\s*\d+',  # BILL-12345
            r'\binvoice\s*(?:no|number|id)',  # Invoice No
            r'\btotal[:\s]*₹?\s*\d+',  # Total: ₹1000
            r'\bsubtotal[:\s]*₹?\s*\d+',  # Subtotal
            r'\bgstin\s*[:]?\s*[0-9A-Z]{15}',  # GSTIN
            r'\b(?:cgst|sgst|igst)[:\s]*₹?\s*\d+',  # Tax labels
        ]
        
        import re
        has_financial_keyword = any(word in text_lower for word in financial_keywords)
        has_financial_pattern = any(re.search(pattern, text, re.IGNORECASE) for pattern in financial_patterns)
        
        # Check for amounts (financial documents usually have currency amounts)
        has_amounts = bool(re.search(r'(?:₹|INR|Rs\.?|\$)\s*\d+[\d,.]*\d*', text, re.IGNORECASE))
        has_multiple_amounts = len(re.findall(r'(?:₹|INR|Rs\.?|\$)\s*\d+', text, re.IGNORECASE)) >= 2
        
        # Check for invoice-like structure (company name, amounts, dates)
        has_company_structure = bool(re.search(r'[A-Z][A-Za-z\s&.,]{3,30}(?:Ltd|Limited|Inc|Corp|Company|Co)', text))
        
        # Determine if it's a financial document
        # More lenient: if we have multiple amounts, it's likely financial
        is_financial = (has_financial_keyword or has_financial_pattern or 
                       has_multiple_amounts or  # Multiple amounts = likely invoice/bill
                       (has_amounts and has_company_structure))
        
        # Determine document type hint
        doc_type_hint = None
        if has_financial_keyword:
            if 'bank statement' in text_lower or 'account statement' in text_lower:
                doc_type_hint = "Bank Statement"
            else:
                doc_type_hint = "Invoice"  # Default to Invoice for financial documents
        elif is_financial:
            # If detected as financial but no explicit keyword, default to Invoice
            doc_type_hint = "Invoice"
        
        if is_financial:
            # Financial document validation
            try:
                validation = validate_financial_document(text, doc_type=doc_type_hint)
            except Exception as e:
                validation = {
                    "document_type": "Financial Document",
                    "fields": {},
                    "extracted_data": {},
                    "validation_results": {},
                    "confidence_score": 0.0,
                }
            
            # Financial document forgery detection
            try:
                forged, forgery_conf, forgery_details = detect_financial_forgery(filepath)
            except Exception as e:
                forged = False
                forgery_conf = 0.0
                forgery_details = {}
            
            # Combine confidence scores
            base_confidence = validation.get("confidence_score", 0.0)
            confidence = max(0.0, (base_confidence * 0.7) + (ocr_conf * 0.3) - (0.3 if forged else 0.0))
            
            result = {
                "document_type": validation.get("document_type", "Financial Document"),
                "valid_score": int(round(confidence * 100)),
                "fields": validation.get("fields", {}),
                "extracted_data": validation.get("extracted_data", {}),
                "validation_results": validation.get("validation_results", {}),
                "tampered": forged,
                "forgery_details": forgery_details,
            }
            
            try:
                save_financial_result(
                    filename, 
                    result["document_type"], 
                    result["extracted_data"], 
                    confidence, 
                    forged,
                    forgery_details
                )
            except Exception:
                pass
        
        else:
            # Identity document validation
            try:
                validation = validate_identity_document(text)
            except Exception as e:
                validation = {
                    "document_type": "Unknown",
                    "fields": {},
                    "extracted_data": {}
                }
            
            try:
                tampered, tamper_conf = check_tampering(filepath)
            except Exception as e:
                tampered = False
                tamper_conf = 0.0

            # Confidence: combine OCR and tamper (reduce if tampered)
            confidence = max(0.0, ocr_conf - (0.3 if tampered else 0.0))

            result = {
                "document_type": validation.get("document_type", "Unknown"),
                "valid_score": int(round(confidence * 100)),
                "fields": validation.get("fields", {}),
                "extracted_data": validation.get("extracted_data", {}),
                "tampered": tampered,
            }

            try:
                save_result(filename, result["document_type"], result["extracted_data"], confidence, tampered)
            except Exception:
                pass

        return render_template('result.html', result=result, text=text)

    return 'File not uploaded', 400

if __name__ == '__main__':
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    try:
        init_db()
    except Exception:
        pass
    app.run(debug=True)