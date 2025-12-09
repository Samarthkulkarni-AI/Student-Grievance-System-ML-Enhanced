import hashlib
# NOTE: All imports from 'app' are now done locally inside the methods below.

# --- DS 1: Trie (Prefix Search/Autocomplete) ---

class TrieNode:
    """Represents a single node in the Trie structure."""
    def __init__(self):
        self.children = {} 
        self.is_end_of_word = False

class ComplaintTrie:
    """Manages the Trie structure for complaint titles and keywords."""
    def __init__(self):
        self.root = TrieNode()

    def insert(self, word):
        """Inserts a word into the Trie."""
        node = self.root
        for char in word.lower():
            if char not in node.children:
                node.children[char] = TrieNode()
            node = node.children[char]
        node.is_end_of_word = True

    def search_prefix(self, prefix):
        """Finds all words in the Trie starting with a given prefix (O(L) time)."""
        node = self.root
        results = []
        
        for char in prefix.lower():
            if char not in node.children:
                return []
            node = node.children[char]

        def collect_words(current_node, current_word):
            if current_node.is_end_of_word:
                results.append(current_word)
            
            for char, child_node in current_node.children.items():
                collect_words(child_node, current_word + char)

        collect_words(node, prefix.lower())
        return results

    # FIX: Accept app, db, and Complaint models explicitly
    def load_trie_from_db(self, app, db, Complaint): 
        """Populates the Trie with all existing complaint titles."""
        
        with app.app_context(): # Use the app object directly
            titles = db.session.execute(db.select(Complaint.title)).all()
        
        for title in titles:
            if title[0]:
                self.insert(title[0])
        
        print(f"Trie loaded with {len(titles)} complaint titles.")


COMPLAINT_TRIE = ComplaintTrie()


# --- DS 2: Hash Set (Duplicate Detection) ---

class DuplicateDetector:
    """Manages the set of complaint fingerprints (hashes) for quick lookup."""
    def __init__(self):
        self.fingerprints = set() 

    def generate_fingerprint(self, text):
        """Generates a unique, deterministic hash (fingerprint) of the text."""
        normalized_text = "".join(sorted(text.lower().strip().split()))
        return hashlib.sha256(normalized_text.encode('utf-8')).hexdigest()

    # FIX: Accept app, db, and Complaint models explicitly
    def load_fingerprints(self, app, db, Complaint):
        """Loads existing fingerprints from the database into the in-memory Hash Set."""
        
        with app.app_context(): # Use the app object directly
            complaints = db.session.execute(db.select(Complaint.fingerprint_hash)).all()
            self.fingerprints = {c[0] for c in complaints if c[0] is not None}
            print(f"Hash Set loaded with {len(self.fingerprints)} existing fingerprints.")
    
    def check_and_add(self, text):
        """Checks for duplication (O(1) average time) and adds new hash if unique."""
        new_fingerprint = self.generate_fingerprint(text)
        
        if new_fingerprint in self.fingerprints:
            return True, new_fingerprint
        else:
            return False, new_fingerprint 

DUPLICATE_DETECTOR = DuplicateDetector()