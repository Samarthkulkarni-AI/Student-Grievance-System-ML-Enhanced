import datetime
import hashlib
import joblib 
import os 
from celery.utils.log import get_task_logger
from sqlalchemy import func
from sqlalchemy.orm import sessionmaker

# Import application components and custom DS logic
from app import celery_app, db, Complaint, Student, Category 
from ds_logic import DUPLICATE_DETECTOR, COMPLAINT_TRIE 

logger = get_task_logger(__name__)

# --- GLOBAL MODEL STATUS DECLARATION (CRITICAL FIX) ---
# These variables are declared globally for access across all functions
PRIORITY_MODEL = None
TFIDF_VECTORIZER = None
MODEL_STATUS = "Loading" 
# --------------------------------------------------------

# --- LOAD TRAINED AI MODELS (CRITICAL SECTION) ---
MODEL_PATH = os.path.join('ai_models', 'priority_model.pkl')
VECTORIZER_PATH = os.path.join('ai_models', 'tfidf_vectorizer.pkl')

try:
    # Attempt to load the actual binary models
    PRIORITY_MODEL = joblib.load(MODEL_PATH)
    TFIDF_VECTORIZER = joblib.load(VECTORIZER_PATH)
    MODEL_STATUS = "Active (.pkl Used)"
    logger.info("AI Models loaded successfully and are active.")
except Exception as e:
    # If loading fails (due to version mismatch/file not found), use fallback
    logger.error(f"FATAL ERROR LOADING PKL FILES: {e}. Priority Scoring will be SIMULATED.")
    PRIORITY_MODEL = None
    TFIDF_VECTORIZER = None
    MODEL_STATUS = "Simulated (Fallback)"
# ----------------------------------------------------


# --- AI/ML Priority Scoring Function (THE INTELLIGENCE) ---
def get_priority_score(description):
    """Predicts priority using the loaded ML model, or falls back to rules."""
    
    # CRITICAL FIX: Declare variables as global for access
    global PRIORITY_MODEL, TFIDF_VECTORIZER, MODEL_STATUS 
    
    if not isinstance(description, str):
        return 3 
    
    # 1. Use Actual Model (If loaded and active)
    if MODEL_STATUS == "Active (.pkl Used)":
        try:
            # Transform the text using the trained vectorizer
            X_new = TFIDF_VECTORIZER.transform([description])
            predicted_score = PRIORITY_MODEL.predict(X_new)[0]
            # Ensure score is within range [3, 10]
            return max(3, min(10, int(predicted_score)))
        except Exception as e:
            # If prediction fails during runtime, return a safe default
            logger.error(f"Prediction failed mid-task: {e}. Returning safe score (3).")
    
    # 2. Rule-Based Fallback Logic (Executed if model fails or is simulated)
    desc_lower = description.lower()
    score = 3
    
    if any(k in desc_lower for k in ['theft', 'stolen', 'plagiarism', 'dishonesty', 'unfair', 'inconsistent', 'immediate', 'missing', 'harassment']):
        score += 4
    elif any(k in desc_lower for k in ['limited access', 'struggling', 'delay', 'can\'t get appointment', 'sold out', 'at a disadvantage']):
        score += 2
    else:
        score += 0 
    
    return max(3, min(10, score))


def get_category_id(description):
    """Simulates AI model for Category Tree placement."""
    if "mess" in description.lower() or "room" in description.lower():
        return 2 
    if "exam" in description.lower() or "result" in description.lower():
        return 1
    return None

# --- DS: FIFO Queue & Priority Queue Task (Real-time processing) ---
@celery_app.task(bind=True)
def process_new_complaint(self, complaint_id, description, title):
    # CRITICAL FIX: Declare variables as global for access
    global PRIORITY_MODEL, TFIDF_VECTORIZER, MODEL_STATUS 
    
    logger.info(f"Processing complaint ID: {complaint_id} from FIFO Queue... Model Status: {MODEL_STATUS}")

    # CRITICAL: Create a fresh session for this transaction
    Session = sessionmaker(bind=db.engine)
    current_session = Session()

    try:
        complaint = current_session.get(Complaint, complaint_id)
        if not complaint:
            logger.error(f"Complaint {complaint_id} not found in DB.")
            return

        # 1. DS: Hash Set (Duplicate Detection) - Check and get fingerprint
        is_duplicate, fingerprint = DUPLICATE_DETECTOR.check_and_add(description)
        complaint.fingerprint_hash = fingerprint 
        
        if is_duplicate:
            # Find the original using the current session
            original_complaint = current_session.scalars(
                db.select(Complaint)
                .filter(Complaint.fingerprint_hash == fingerprint, Complaint.complaint_id != complaint_id)
                .order_by(Complaint.submission_date.asc())
                .limit(1)
            ).first()

            if original_complaint and original_complaint.status != 'Linked Duplicate':
                # Update the duplicate
                complaint.status = 'Linked Duplicate'
                complaint.original_complaint_id = original_complaint.complaint_id 
                
                # Update the Original (Graph linkage)
                linked_ids = original_complaint.linked_complaint_ids if original_complaint.linked_complaint_ids else []
                
                if complaint.complaint_id not in linked_ids:
                    linked_ids.append(complaint.complaint_id)
                    original_complaint.linked_complaint_ids = linked_ids
                    
                    # Commit the transaction
                    current_session.commit()
                    
                    logger.warning(f"Complaint {complaint_id} linked as duplicate to original {original_complaint.complaint_id}. GRAPH NODE UPDATED.")
                    send_notification_task.delay(complaint.student_id, f"Your complaint is linked to the main issue (ID {original_complaint.complaint_id}).")
            
            return 
        
        # 2. AI Processing and Priority Queue Logic (Will now call the PKL model)
        priority_score = get_priority_score(description)
        category_id = get_category_id(description)
        
        # 3. DS: Trie Update
        COMPLAINT_TRIE.insert(title)
        
        # 4. Update Database
        complaint.priority_score = priority_score
        complaint.category_id = category_id
        complaint.status = 'In Progress' 
        
        DUPLICATE_DETECTOR.fingerprints.add(fingerprint)
        current_session.commit()
        
        logger.info(f"Complaint {complaint_id} processed. Priority: {priority_score}, Status: In Progress (AI/PQ Complete). Model: {MODEL_STATUS}")
        send_notification_task.delay(complaint.student_id, f"Your complaint is now being processed with Priority {priority_score}.")

    except Exception as e:
        current_session.rollback()
        logger.error(f"FATAL TASK ERROR for ID {complaint_id}: {e}")
    finally:
        current_session.close() # Close session cleanly


# DS: Queue for Notifications (Simulated)
@celery_app.task
def send_notification_task(student_id, message):
    logger.info(f"Notification queued for Student {student_id}: {message}")


# --- DS: PERIODIC CLEANUP TASK (Catching Missed Duplicates) ---
@celery_app.task
def check_for_missed_duplicates():
    """
    Scans the database for duplicate fingerprints to catch race conditions 
    and applies the linking logic (Graph structure).
    """
    logger.info("Running scheduled duplicate cleanup job...")
    
    Session = sessionmaker(bind=db.engine)
    cleanup_session = Session()

    try:
        from sqlalchemy import func
        
        duplicate_fingerprints = cleanup_session.query(Complaint.fingerprint_hash) \
            .group_by(Complaint.fingerprint_hash) \
            .having(func.count(Complaint.complaint_id) > 1) \
            .all()
            
        for result in duplicate_fingerprints:
            fingerprint = result[0]
            
            all_matching = cleanup_session.scalars(
                db.select(Complaint)
                .filter(Complaint.fingerprint_hash == fingerprint)
                .order_by(Complaint.submission_date.asc())
            ).all()

            if not all_matching: continue

            original_complaint = all_matching[0]
            linked_ids = original_complaint.linked_complaint_ids if original_complaint.linked_complaint_ids else []
            needs_update = False

            for duplicate_complaint in all_matching[1:]:
                if duplicate_complaint.status == 'Linked Duplicate':
                    continue

                duplicate_complaint.status = 'Linked Duplicate'
                duplicate_complaint.original_complaint_id = original_complaint.complaint_id
                
                if duplicate_complaint.complaint_id not in linked_ids:
                    linked_ids.append(duplicate_complaint.complaint_id)
                    needs_update = True
            
            if needs_update:
                cleanup_session.commit()
                logger.warning(f"Cleanup: Linked {len(linked_ids)} complaints to original ID {original_complaint.complaint_id}. GRAPH STRUCTURE UPDATED.")
    
    except Exception as e:
        cleanup_session.rollback()
        logger.error(f"CLEANUP FAILED: {e}")
    finally:
        cleanup_session.close()
    
    return



# import datetime
# import random
# import hashlib
# from celery.utils.log import get_task_logger
# from sqlalchemy import func
# import re # For email validation in register route (used by app.py)

# PRIORITY_MODEL = None
# TFIDF_VECTORIZER = None
# MODEL_STATUS = "Loading" # Initial state

# # Import application components and custom DS logic
# from app import celery_app, db, Complaint, Student, Category 
# from ds_logic import DUPLICATE_DETECTOR, COMPLAINT_TRIE 

# logger = get_task_logger(__name__)

# # --- AI/ML Priority Scoring Function (From final refined tiers) ---
# # NOTE: Using the final rule-based simulation logic
# # tasks.py (REPLACE the entire get_priority_score function)

# # --- AI/ML Priority Scoring Function (Uses .pkl model if available) ---
# def get_priority_score(description):
#     """Predicts priority using the loaded ML model, or falls back to rules."""
#     # CRITICAL FIX: Declare variables as global for access
#     global PRIORITY_MODEL, TFIDF_VECTORIZER, MODEL_STATUS 
#     if not isinstance(description, str):
#         return 3 
    
#     # 1. Use Actual Model (If loaded and active)
#     if MODEL_STATUS == "Active (.pkl Used)":
#         try:
#             # Attempt to load the actual binary models
#             PRIORITY_MODEL = joblib.load(MODEL_PATH)
#             TFIDF_VECTORIZER = joblib.load(VECTORIZER_PATH)
#             MODEL_STATUS = "Active (.pkl Used)" # Update the global variable
#             logger.info("AI Models loaded successfully and are active.")
#         except Exception as e:
#             # If loading fails, update the global variables to the fallback state
#             # We rely on the initial None/Simulated state
#             logger.error(f"FATAL ERROR: Could not load PKL files: {e}. Using simulation.")
#             MODEL_STATUS = "Simulated (Fallback)"
    
#     # 2. Rule-Based Fallback Logic (Final Confirmed Rules)
#     desc_lower = description.lower()
#     score = 3
    
#     if any(k in desc_lower for k in ['theft', 'stolen', 'plagiarism', 'dishonesty', 'unfair', 'inconsistent', 'immediate', 'missing', 'harassment']):
#         score += 4
#     elif any(k in desc_lower for k in ['limited access', 'struggling', 'delay', 'can\'t get appointment', 'sold out', 'at a disadvantage']):
#         score += 2
#     else:
#         score += 0 
    
#     return max(3, min(10, score))

# def get_category_id(description):
#     """Simulates AI model for Category Tree placement."""
#     if "mess" in description.lower() or "room" in description.lower():
#         return 2 
#     if "exam" in description.lower() or "result" in description.lower():
#         return 1
#     return None

# # --- DS: FIFO Queue & Priority Queue Task (FINAL ROBUST PROCESS) ---
# @celery_app.task(bind=True)
# def process_new_complaint(self, complaint_id, description, title):
#     # CRITICAL FIX: Declare variables as global for access
#     global PRIORITY_MODEL, TFIDF_VECTORIZER, MODEL_STATUS 
#     logger.info(f"Processing complaint ID: {complaint_id} from FIFO Queue...")

#     complaint = db.session.get(Complaint, complaint_id)
#     if not complaint:
#         logger.error(f"Complaint {complaint_id} not found in DB.")
#         return

#     # 1. DS: Hash Set (Duplicate Detection) - Check and get fingerprint
#     is_duplicate, fingerprint = DUPLICATE_DETECTOR.check_and_add(description)
#     complaint.fingerprint_hash = fingerprint 
    
#     # --- IF DUPLICATE IS FOUND ---
#     if is_duplicate:
#         # Find the ORIGINAL complaint (the one with the matching fingerprint that is NOT the current one)
#         original = db.session.scalars(
#             db.select(Complaint)
#             .filter(
#                 Complaint.fingerprint_hash == fingerprint,
#                 Complaint.complaint_id != complaint_id
#             )
#             .order_by(Complaint.submission_date.asc())
#             .limit(1)
#         ).first()

#         if original and original.status != 'Linked Duplicate':
#             # 1. Update the duplicate: Status and Link (Graph Edge)
#             complaint.status = 'Linked Duplicate'
#             complaint.original_complaint_id = original.complaint_id 
            
#             # 2. Update the Original: Graph linkage (Graph Node)
#             linked_ids = original.linked_complaint_ids if original.linked_complaint_ids else []
#             if complaint.complaint_id not in linked_ids:
#                 linked_ids.append(complaint.complaint_id)
#                 original.linked_complaint_ids = linked_ids
                
#             # CRITICAL: Re-add fingerprint to Hash Set for subsequent checks
#             DUPLICATE_DETECTOR.fingerprints.add(fingerprint) 
            
#             db.session.commit()
#             logger.warning(f"Complaint {complaint_id} linked as duplicate to original {original.complaint_id}. GRAPH NODE UPDATED.")
#             send_notification_task.delay(complaint.student_id, f"Your complaint is linked to the main issue (ID {original.complaint_id}).")
#             return 
    
#     # --- IF UNIQUE (OR FAILED IMMEDIATE DUPLICATE CHECK) ---
    
#     # 2. AI Processing and Priority Queue Logic
#     priority_score = get_priority_score(description)
#     category_id = get_category_id(description)
    
#     # 3. DS: Trie Update
#     COMPLAINT_TRIE.insert(title)
    
#     # 4. Update Database
#     complaint.priority_score = priority_score
#     complaint.category_id = category_id
#     complaint.status = 'In Progress' 
    
#     # Add the new, unique fingerprint to the in-memory Hash Set now
#     # This ensures the next submission will detect it.
#     DUPLICATE_DETECTOR.fingerprints.add(fingerprint)
    
#     db.session.commit()
    
#     logger.info(f"Complaint {complaint_id} processed. Priority: {priority_score}, Status: In Progress (AI/PQ Complete)")
#     send_notification_task.delay(complaint.student_id, f"Your complaint is now being processed with Priority {priority_score}.")


# # DS: Queue for Notifications (Simulated)
# @celery_app.task
# def send_notification_task(student_id, message):
#     logger.info(f"Notification queued for Student {student_id}: {message}")

# # tasks.py (Ensure this structure is used for the periodic task)

# # ... (all other imports and functions above remain the same) ...

# # --- DS: PERIODIC CLEANUP TASK (Catching Missed Duplicates) ---

# # CRITICAL FIX: Ensure the decorator is applied correctly
# @celery_app.task
# def check_for_missed_duplicates():
#     """
#     Scans the database for duplicate fingerprints to catch race conditions 
#     and applies the linking logic (Graph structure).
#     """
#     logger.info("Running scheduled duplicate cleanup job...")
    
#     # NOTE: The app context is guaranteed by the Celery Beat setup
    
#     with db.app.app_context(): # We need to run DB queries inside app_context
#         from sqlalchemy import func
        
#         # 1. Find all unique fingerprints that appear more than once (potential duplicates)
#         duplicate_fingerprints = db.session.query(Complaint.fingerprint_hash) \
#             .group_by(Complaint.fingerprint_hash) \
#             .having(func.count(Complaint.complaint_id) > 1) \
#             .all()
            
#         # 2. Process each duplicate group (linking logic follows)
#         for result in duplicate_fingerprints:
#             # ... (the rest of the complex linking logic from our previous step) ...
#             fingerprint = result[0]
            
#             # Find all complaints matching this fingerprint, ordered by submission date (oldest is root)
#             all_matching = db.session.scalars(
#                 db.select(Complaint)
#                 .filter(Complaint.fingerprint_hash == fingerprint)
#                 .order_by(Complaint.submission_date.asc())
#             ).all()

#             if not all_matching: continue

#             original_complaint = all_matching[0]
#             linked_ids = original_complaint.linked_complaint_ids if original_complaint.linked_complaint_ids else []
#             needs_update = False

#             # 3. Process the rest of the complaints as duplicates
#             for duplicate_complaint in all_matching[1:]:
#                 if duplicate_complaint.status == 'Linked Duplicate':
#                     continue

#                 duplicate_complaint.status = 'Linked Duplicate'
#                 duplicate_complaint.original_complaint_id = original_complaint.complaint_id
                
#                 if duplicate_complaint.complaint_id not in linked_ids:
#                     linked_ids.append(duplicate_complaint.complaint_id)
#                     needs_update = True
            
#             if needs_update:
#                 original_complaint.linked_complaint_ids = linked_ids
#                 db.session.commit()
#                 logger.warning(f"Cleanup: Linked {len(linked_ids)} complaints to original ID {original_complaint.complaint_id}. GRAPH STRUCTURE UPDATED.")
    
#     # Ensure a final return statement exists
#     return

# # NOTE: The global notification task needs to be defined BEFORE this task is called, 
# # but since they are all part of the same tasks.py module, the import should be fine.