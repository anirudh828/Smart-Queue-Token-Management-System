import os
import json
import google.generativeai as genai

# Read API key from environment variable, or use the provided one
api_key = os.environ.get('GEMINI_API_KEY', 'AIzaSyBxir8T3bpNYTYLRjQK3LmE-j1o_XF7aVY')
if api_key:
    genai.configure(api_key=api_key)

def get_ai_triage(symptoms, departments_list):
    """
    Calls the Gemini API to analyze symptoms and return a structured triage payload.
    If the API key is missing or the call fails, returns None so the app can fallback.
    """
    if not api_key:
        return None

    # We use flash as it's fast and sufficient for this task.
    # Note: Using standard gemini model.
    try:
        model = genai.GenerativeModel('gemini-1.5-flash')
        
        # Prepare context of available departments
        dept_info = ", ".join([f"{d['name']} (Code: {d['code']})" for d in departments_list])
        
        prompt = f"""
        You are an expert hospital triage AI. A patient has just entered the following symptoms/issue:
        "{symptoms}"
        
        Determine the most appropriate hospital department and the triage priority.
        
        Available Departments:
        {dept_info}
        If none fit, or it's a general issue, use 'OPD' (Outpatient Department).
        
        Priority Rules:
        - 'emergency': Red priority. Critical conditions (cardiac arrest, severe bleeding, unconscious, stroke, major trauma).
        - 'senior': Yellow priority. (Do not assign this arbitrarily based on symptoms unless age 60+ is explicitly mentioned, otherwise use normal or emergency).
        - 'normal': Green priority. Routine checkups, minor pain, stable issues.
        
        Output MUST be a raw JSON object with no markdown formatting or code blocks.
        Format:
        {{
            "department_code": "...", 
            "priority": "emergency" | "normal" | "senior"
        }}
        """
        
        # Generate response
        response = model.generate_content(prompt)
        text = response.text.strip()
        
        # Strip potential markdown code blocks if the model ignored instructions
        if text.startswith('```json'):
            text = text[7:]
        if text.startswith('```'):
            text = text[3:]
        if text.endswith('```'):
            text = text[:-3]
            
        result = json.loads(text.strip())
        
        # Validate output shape
        if 'department_code' in result and 'priority' in result:
            return result
            
        return None
    except Exception as e:
        print(f"AI Triage Error: {e}")
        return None
