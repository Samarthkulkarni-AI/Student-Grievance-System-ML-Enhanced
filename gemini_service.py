# gemini_service.py (Final Code for Gemini Chatbot)

from google import genai
from google.genai.errors import APIError
from config import GEMINI_API_KEY # Securely loaded from your .env file
import os

# --- MODEL INITIALIZATION (Global Scope) ---
client = None
print(f"DEBUG: Gemini Key Status: {'Loaded' if GEMINI_API_KEY else 'MISSING'}")

try:
    if GEMINI_API_KEY:
        client = genai.Client(api_key=GEMINI_API_KEY)
        print("INFO: Gemini Client successfully initialized.")
    else:
        print("WARNING: Gemini service disabled due to missing API Key.")
except Exception as e:
    client = None
    print(f"FATAL ERROR during Gemini Client initialization: {e}")
# --------------------------------------------

# gemini_service.py (Modified get_chatbot_response function)

def get_chatbot_response(prompt, history=None):
    """
    Sends the user's prompt and chat history to the Gemini model for a response.
    """
    if client is None:
        return "The AI assistant is currently offline. Please ensure the API key is active."
    
    # 1. System Prompt (Your requested rules, formatted for the API)
    # The system instruction should be passed in the config or as the first message
    system_instruction = (
        "You are the VIT Student Grievance Assistant. Your purpose is to support students regarding their complaints. "
        "Your tone must be calm and professional. Strictly follow these rules: "
        "1. Do not give legal or financial advice. 2. Provide general information. 3. Confirm the student should submit a formal complaint via the official system (the forms on the dashboard)."
    )
    
    # 2. Structure the conversation history (Required format for the API)
    # The list must contain Content objects (or dicts representing them)
    
    conversation_history = []
    
    # Add the System Instruction as the first message
    conversation_history.append({
        "role": "user",  # System messages are often framed as user messages to the model
        "parts": [{"text": system_instruction}]
    })
    
    if history:
        for message in history:
            role = 'user' if message.get('role') == 'user' else 'model' # Gemini uses 'model' for bot responses
            
            # Append history messages
            conversation_history.append({
                "role": role, 
                "parts": [{"text": message.get('text', '')}]
            })
    
    # Add the current prompt (This is the last user message)
    conversation_history.append({
        "role": "user", 
        "parts": [{"text": prompt}]
    })

    try:
        # 3. Call the API using the correct client method
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=conversation_history
        )
        
        if response and response.text:
            return response.text
        else:
            return "The AI service returned an empty response. Please try again."

    except APIError as e:
        print(f"Gemini API Error: {e}")
        return "I am currently unable to access the AI service due to an authentication error. Please check your key status."
    except Exception as e:
        print(f"UNEXPECTED ERROR in response generation: {e}")
        return "An unexpected error occurred while generating the response."