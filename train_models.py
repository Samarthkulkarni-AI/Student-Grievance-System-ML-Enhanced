# train_models.py (Updated for YOUR dataset.xlsx structure)

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
import joblib
import os

# File paths
DATA_FILE_PATH = "dataset.xlsx"
MODEL_DIR = 'ai_models'

# Column names as they appear in your dataset
COMPLAINT_COLUMN = 'Complaint_Description'
PRIORITY_SCORE_COLUMN = 'Priority_Score'

# Create model directory
os.makedirs(MODEL_DIR, exist_ok=True)

def train_priority_model():
    print("Starting AI/ML Priority Model Training with dataset.xlsx...")

    try:
        # Load Excel file
        df = pd.read_excel(DATA_FILE_PATH, engine='openpyxl')

        # Clean column names (in case of extra spaces)
        df.columns = df.columns.str.strip()

        # Validate required column exists
        if COMPLAINT_COLUMN not in df.columns:
            raise KeyError(f"Required column '{COMPLAINT_COLUMN}' not found in Excel file.")

        # Fill missing Priority_Score using rule-based logic
        df[PRIORITY_SCORE_COLUMN] = df.apply(
            lambda row: row[PRIORITY_SCORE_COLUMN] 
            if pd.notna(row[PRIORITY_SCORE_COLUMN]) and str(row[PRIORITY_SCORE_COLUMN]).strip() != ''
            else assign_priority_score(row[COMPLAINT_COLUMN]),
            axis=1
        )

        # Ensure Priority_Score is numeric
        df[PRIORITY_SCORE_COLUMN] = pd.to_numeric(df[PRIORITY_SCORE_COLUMN], errors='coerce')

        # Drop rows with missing complaint or invalid score
        df = df.dropna(subset=[COMPLAINT_COLUMN, PRIORITY_SCORE_COLUMN])
        df = df[df[COMPLAINT_COLUMN].str.strip() != ""]

        print(f"Loaded and prepared {len(df)} valid complaint records for training.")

        if len(df) < 2:
            print("ERROR: Not enough valid data to train model.")
            return

        # Feature extraction
        vectorizer = TfidfVectorizer(
            stop_words='english',
            max_features=5000,
            ngram_range=(1, 2),
            min_df=2
        )
        X = vectorizer.fit_transform(df[COMPLAINT_COLUMN].astype(str))
        y = df[PRIORITY_SCORE_COLUMN].astype(int)

        # Train model
        model = LogisticRegression(max_iter=2000, solver='liblinear')
        model.fit(X, y)

        # Save artifacts
        joblib.dump(model, os.path.join(MODEL_DIR, 'priority_model.pkl'))
        joblib.dump(vectorizer, os.path.join(MODEL_DIR, 'tfidf_vectorizer.pkl'))

        print("✅ Model training complete! Saved to 'ai_models/'")
        print(f"   - Classes: {sorted(y.unique())}")
        print(f"   - Sample scores: {y.head().tolist()}")

    except Exception as e:
        print(f"❌ ERROR during training: {e}")
        raise


if __name__ == '__main__':
    train_priority_model()