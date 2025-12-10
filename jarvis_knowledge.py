class KnowledgeBase:
    def __init__(self):
        self.knowledge = {
            "who are you": "I am JARVIS, a virtual artificial intelligence designed to assist you.",
            "what is your name": "My name is JARVIS.",
            "who created you": "I was created by the Google DeepMind team.",
            "what can you do": "I can answer questions, open apps, play music, and help with various tasks.",
            "hello": "Hello! How can I help you today?",
            "hi": "Hi there! Ready to assist.",
        }

    def get_answer(self, question):
        import re
        question = question.lower().strip()
        
        # Exact match
        if question in self.knowledge:
            return self.knowledge[question], 1.0
        
        # Word boundary match for short keys
        for key, value in self.knowledge.items():
            # Create regex to match key as a whole word
            pattern = r'\b' + re.escape(key) + r'\b'
            if re.search(pattern, question):
                print(f"DEBUG: Knowledge Base matched key '{key}' for question '{question}'")
                return value, 0.8
                
        return None, 0.0

    def get_stats(self):
        return {"total_entries": len(self.knowledge)}

def get_knowledge():
    return KnowledgeBase()
