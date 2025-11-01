# In validator.py - Enhanced validation rules
def validate_aadhaar(text):
    """Comprehensive Aadhaar validation"""
    aadhaar_pattern = r"\b\d{4}\s?\d{4}\s?\d{4}\b"
    matches = re.findall(aadhaar_pattern, text)
    
    if matches:
        aadhaar_number = matches[0].replace(" ", "")
        
        # Verhoeff algorithm for Aadhaar validation
        if is_verhoeff_valid(aadhaar_number):
            return {
                "is_valid": True,
                "number": aadhaar_number,
                "type": "Aadhaar Card",
                "confidence": "High"
            }
    
    return {"is_valid": False}

def is_verhoeff_valid(number):
    """Implement Verhoeff checksum validation for Aadhaar"""
    # Verhoeff algorithm implementation
    d_table = [
        [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
        [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
        [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
        [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
        [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
        [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
        [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
        [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
        [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
        [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]
    ]
    
    # Implementation of Verhoeff algorithm
    c = 0
    for i, digit in enumerate(reversed(str(number))):
        c = d_table[c][p_table[i % 8][int(digit)]]
    
    return c == 0