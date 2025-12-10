import json
import os

class Cache:
    def __init__(self):
        self.cache_file = os.path.expanduser("~/.jarvis_cache.json")
        self.data = self._load_cache()

    def _load_cache(self):
        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def _save_cache(self):
        try:
            with open(self.cache_file, 'w') as f:
                json.dump(self.data, f)
        except:
            pass

    def get(self, question):
        return self.data.get(question)

    def set(self, question, answer, source="unknown"):
        self.data[question] = answer
        self._save_cache()

    def get_stats(self):
        return {"size": len(self.data)}

def get_cache():
    return Cache()
