# config.py

from dotenv import load_dotenv
import os
import socket

# Load environment variables from .env file
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))

# --- Configuration Constants (Read from environment or default locally) ---

# Secret Key
FLASK_SECRET_KEY = os.environ.get('FLASK_SECRET_KEY')

# Gemini API Key
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')
print(f"DEBUG CONFIG: GEMINI_API_KEY={'SET' if GEMINI_API_KEY else 'MISSING'}")

# --- Database & Redis URLs ---
DATABASE_URL = os.environ.get('DATABASE_URL')
REDIS_BROKER_URL = os.environ.get('REDIS_BROKER_URL', 'redis://localhost:6379/0')

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not set. Please check your .env file.")

# --- File Upload Settings ---
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif'}




# # config.py

# from dotenv import load_dotenv
# import os

# # Load environment variables from .env file (This ensures Git doesn't expose secrets)
# BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# load_dotenv(os.path.join(BASE_DIR, '.env'))

# # --- Configuration Constants (Read from environment or default locally) ---

# # CRITICAL FOR SECURITY: Must be set in .env or deployment platform secrets
# FLASK_SECRET_KEY = os.environ.get('FLASK_SECRET_KEY')

# #Chat bot API Key
# # config.py (Add this line to the environment loading section)
# # ...
# GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')
# print(f"DEBUG CONFIG: GEMINI_API_KEY={'SET' if GEMINI_API_KEY else 'MISSING'}")

# # Database connection string (Read from .env)
# # DEPLOYMENT NOTE: This will use the URL set in your environment (e.g., PostgreSQL for deployment)
# DATABASE_URL = os.environ.get('DATABASE_URL')

# # Redis connection string (Read from .env)
# REDIS_BROKER_URL = os.environ.get('REDIS_BROKER_URL')

# # --- File Upload Settings (Can remain hardcoded) ---
# UPLOAD_FOLDER = 'uploads'
# ALLOWED_EXTENSIONS = {'txt', 'pdf', 'png', 'jpg', 'jpeg', 'gif'}
