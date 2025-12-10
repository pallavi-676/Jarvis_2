import re

class CommandParser:
    def parse(self, command):
        command = command.lower().strip()
        result = {'intent': 'unknown'}

        # OPEN intent
        open_match = re.search(r'open\s+(.+)', command)
        if open_match:
            target = open_match.group(1).strip()
            result = {
                'intent': 'open',
                'target': target,
                'type': 'app' # Default to app, logic in jarvis.py handles website vs app
            }
            if any(x in target for x in ['.com', '.org', '.net', 'www.']):
                 result['type'] = 'website'
                 if not target.startswith('http'):
                     result['url'] = f"https://{target}"
                 else:
                     result['url'] = target
            return result

        # SEARCH intent
        search_match = re.search(r'search\s+(?:for\s+)?(.+)', command)
        if search_match:
            return {
                'intent': 'search',
                'target': search_match.group(1).strip(),
                'platform': 'google'
            }
            
        # PLAY intent
        play_match = re.search(r'play\s+(.+)', command)
        if play_match:
            return {
                'intent': 'play',
                'target': play_match.group(1).strip(),
                'platform': 'youtube',
                'type': 'video'
            }

        return result

def get_parser():
    return CommandParser()
