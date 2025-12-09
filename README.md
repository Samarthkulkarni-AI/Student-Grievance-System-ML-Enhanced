# AI-Powered Student Grievance Management System
### Course Project - Vishwakarma Institute of Technology (VIT)

An intelligent, full-stack web application developed as a **Course Project** for **Vishwakarma Institute of Technology** to streamline the handling of student grievances. This system leverages Artificial Intelligence (AI) and Machine Learning (ML) to prioritize complaints, detect duplicates, and provide real-time chatbot support.

## 🚀 Key Features

### 🧠 AI & Intelligent Processing
*   **Automatic Priority Scoring**: A custom Logic Regression model (trained on historical data) analyzes the sentiment and urgency of complaint descriptions to assign a priority score (1-10).
*   **Duplicate Detection**: Uses cryptographic hashing (SHA-256) and a custom graph-based linking system to identify and group duplicate complaints, reducing administrative clutter.
*   **AI Chatbot Assistant**: Integrated **Google Gemini AI** provides instant, context-aware responses to VIT students, aiding in self-service and guidance.
*   **Trie-Based Search**: Implements a Trie data structure for efficient, high-performance autocomplete and search functionality for complaints.

### 🛠️ Backend & System Architecture
*   **Asynchronous Task Queue**: Powered by **Celery** and **Redis** to handle heavy computations (AI inference, email simulation) in the background without blocking the user interface.
*   **Role-Based Access Control (RBAC)**: Secure authentication system separating **Student** (submission, tracking) and **Admin** (triage, status updates) workflows.
*   **Graph-Based Data Modeling**: Complaints are linked in a graph structure where duplicate nodes point to a "master" original complaint.

### 📊 Dashboards
*   **Student Dashboard**: View personal complaint history, status updates, and chat with the AI assistant.
*   **Admin Triage Dashboard**: A focused view showing only the top 3 most urgent, unresolved complaints to ensure critical issues are addressed first.
*   **Historical View**: A comprehensive list of all complaints with filtering options.

## 🏗️ Tech Stack

*   **Language**: Python 3.x
*   **Web Framework**: Flask
*   **Database**: PostgreSQL (via SQLAlchemy ORM)
*   **Task Queue**: Celery
*   **Message Broker**: Redis
*   **AI/ML**: Scikit-Learn (Logistic Regression, TF-IDF), Google Gemini API
*   **Frontend**: HTML5, CSS3, JavaScript (Jinja2 Templates)

## ⚙️ Installation & Setup

### Prerequisites
*   Python 3.8+
*   PostgreSQL installed and running
*   **Redis (via WSL/Ubuntu)**: Since this project runs on Windows, Redis must be installed and running on the Windows Subsystem for Linux (WSL).

### 1. Clone the Repository
```bash
git clone <repository-url>
cd student-grievance-system
```

### 2. Create a Virtual Environment
```bash
python -m venv venv
# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configuration (.env)
Create a `.env` file in the root directory and add the following credentials:
```ini
# Database (PostgreSQL)
DATABASE_URL=postgresql://postgres:yourpassword@localhost:5432/your_db_name

# Security
FLASK_SECRET_KEY=your_super_secret_random_key

# Redis (Task Queue)
REDIS_BROKER_URL=redis://localhost:6379/0

# Google Gemini AI (Get strictly from Google AI Studio)
GEMINI_API_KEY=your_gemini_api_key
```

### 5. Initialize the Database
Open a python shell to create tables and seed initial data:
```bash
python
>>> from app import app, init_db
>>> with app.app_context():
...     init_db()
>>> exit()
```

### 6. Train the AI Model (Optional)
If you have a `dataset.xlsx`, you can retrain the priority scoring model:
```bash
python train_models.py
```
*Note: The system falls back to a rule-based simulation if no model is found.*

## 🏃‍♂️ Running the Application

This system requires three components to be running simultaneously:

### 1. Start Redis Server (Ubuntu/WSL)
You must run Redis from your Ubuntu terminal (WSL):
```bash
# Open Ubuntu app or wsl in terminal
sudo service redis-server start
# OR simply
redis-server
```

### 2. Start Celery Worker (Background Tasks)
Run this in a regular Command Prompt or PowerShell window:
```bash
# Windows (requires 'solo' pool or gevent for compatibility)
celery -A app.celery_app worker --loglevel=info --pool=solo
```
### 3. Start Flask Server
Run this in a separate Command Prompt or PowerShell window:
```bash
python app.py
```
Access the application at `http://127.0.0.1:5000`

## 📂 Project Structure

```
├── app.py                 # Main Flask application entry point and routes
├── config.py              # Configuration loading from .env
├── tasks.py               # Celery tasks (AI processing, notifications)
├── ds_logic.py            # Custom Data Structures (Trie, DuplicateDetector)
├── gemini_service.py      # Module for interacting with Google Gemini API
├── train_models.py        # Script to train ML models from dataset
├── models/                # Database models (in app.py for this specific structure)
├── templates/             # HTML templates (Jinja2)
├── static/                # Static assets (CSS, JS, Images)
├── uploads/               # User-uploaded files (Git-ignored)
├── ai_models/             # Saved .pkl model files
└── requirements.txt       # Python dependencies
```

## 🔒 Security
*   **Credentials**: All sensitive keys (DB, API) are managed via environment variables.
*   **Input Validation**: Strict file type checking and filename sanitization.
*   **Session Management**: Secure, server-side session handling.

---
*Developed as a Course Project for Vishwakarma Institute of Technology (VIT).*
