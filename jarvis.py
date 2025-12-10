import tkinter as tk
import threading
import time
import random
import speech_recognition as sr 
import queue
import sys
import webbrowser
import subprocess
import os
import re

# Import JARVIS professional modules
from jarvis_cache import get_cache
from jarvis_fallback import get_fallback
from jarvis_knowledge import get_knowledge
from jarvis_command_parser import get_parser

# Try to import Gemini AI
try:
    import google.generativeai as genai
    # Configure Gemini (you can set your API key as environment variable)
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')
    if GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel('gemini-pro')
        AI_AVAILABLE = True
    else:
        AI_AVAILABLE = False
except ImportError:
    AI_AVAILABLE = False

import tkinter.simpledialog as simpledialog

# --- Configuration ---
WAKE_WORD = "jarvis"
ALIASES = ["hey jarvis", "ok jarvis"]

# --- Global State ---
command_queue = queue.Queue()
gui_queue = queue.Queue()
is_listening = True
model = None # Initialize model variable

# Initialize professional systems
cache = None
fallback = None
knowledge = None
parser = None
ai_quota_exceeded = False
api_call_count = 0
api_call_limit = 10  # Limit API calls per session to preserve quota

def initialize_ai(root_window):
    """Initialize Gemini AI, prompting for key if needed."""
    global model, AI_AVAILABLE
    
    api_key = os.getenv('GEMINI_API_KEY')
    
    if not api_key:
        # Check if we have a stored key file
        key_file = os.path.expanduser("~/.jarvis_key")
        if os.path.exists(key_file):
            with open(key_file, "r") as f:
                api_key = f.read().strip()
    
    if not api_key:
        # Prompt user for key
        api_key = simpledialog.askstring(
            "Gemini API Key Required", 
            "Please enter your Google Gemini API Key to enable AI features:\n(Get one from aistudio.google.com)",
            parent=root_window
        )
        if api_key:
            # Save key for next time
            with open(os.path.expanduser("~/.jarvis_key"), "w") as f:
                f.write(api_key)
    
    if api_key:
        try:
            genai.configure(api_key=api_key)
            # Use gemini-2.5-flash as it is faster and currently supported
            model = genai.GenerativeModel('gemini-2.5-flash')
            AI_AVAILABLE = True
            print("Gemini AI Initialized Successfully")
            return True
        except Exception as e:
            print(f"Failed to initialize AI: {e}")
            # Delete the invalid key file so user is prompted again
            key_file = os.path.expanduser("~/.jarvis_key")
            if os.path.exists(key_file):
                os.remove(key_file)
            return False
    return False

def get_current_time(location=None):
    """Get current time for a location or local time."""
    from datetime import datetime
    import pytz
    
    if not location:
        # Return local time
        now = datetime.now()
        return now.strftime("%I:%M %p, %A, %B %d, %Y")
    
    # Common city to timezone mapping
    timezone_map = {
        'nashik': 'Asia/Kolkata',
        'mumbai': 'Asia/Kolkata',
        'delhi': 'Asia/Kolkata',
        'bangalore': 'Asia/Kolkata',
        'kolkata': 'Asia/Kolkata',
        'chennai': 'Asia/Kolkata',
        'hyderabad': 'Asia/Kolkata',
        'pune': 'Asia/Kolkata',
        'india': 'Asia/Kolkata',
        'new york': 'America/New_York',
        'london': 'Europe/London',
        'uk': 'Europe/London',
        'britain': 'Europe/London',
        'england': 'Europe/London',
        'tokyo': 'Asia/Tokyo',
        'paris': 'Europe/Paris',
        'sydney': 'Australia/Sydney',
        'dubai': 'Asia/Dubai',
        'singapore': 'Asia/Singapore',
        'hong kong': 'Asia/Hong_Kong',
        'los angeles': 'America/Los_Angeles',
        'chicago': 'America/Chicago',
        'toronto': 'America/Toronto',
        'berlin': 'Europe/Berlin',
        'moscow': 'Europe/Moscow',
        'beijing': 'Asia/Shanghai',
        'shanghai': 'Asia/Shanghai',
    }
    
    location_lower = location.lower().strip()
    
    # Find matching timezone
    tz_name = timezone_map.get(location_lower)
    
    if tz_name:
        try:
            tz = pytz.timezone(tz_name)
            now = datetime.now(tz)
            return now.strftime("%I:%M %p, %A, %B %d, %Y")
        except:
            pass
    
    return None

def speak(text):
    """Speaks text using macOS 'say' command (thread-safe) and displays in chat."""
    print(f"JARVIS: {text}")
    
    # Add to GUI chat
    gui_queue.put(("chat", ("JARVIS", text)))
    
    # Use macOS say command in background (thread-safe, non-blocking)
    try:
        subprocess.Popen(['say', '-v', 'Samantha', text])
    except Exception as e:
        print(f"TTS Error: {e}")

def set_reminder(text, seconds):
    """Sets a background reminder and adds to macOS Reminders app."""
    # Internal timer (keeps existing functionality)
    def reminder_task():
        time.sleep(seconds)
        speak(f"Ma'am, reminding you to: {text}")
        gui_queue.put(("status", "🔔 Reminder Alert!"))
        
    threading.Thread(target=reminder_task, daemon=True).start()
    
    # Add to macOS Reminders App
    try:
        from datetime import datetime, timedelta
        
        # Calculate the target datetime
        target_datetime = datetime.now() + timedelta(seconds=seconds)
        
        # Extract date components for AppleScript
        year = target_datetime.year
        month = target_datetime.month
        day = target_datetime.day
        hour = target_datetime.hour
        minute = target_datetime.minute
        
        # AppleScript to add reminder with proper due date
        # We construct the date in AppleScript using date components
        script = f'''
        set targetDate to current date
        set year of targetDate to {year}
        set month of targetDate to {month}
        set day of targetDate to {day}
        set hours of targetDate to {hour}
        set minutes of targetDate to {minute}
        set seconds of targetDate to 0
        
        tell application "Reminders"
            tell list "Reminders" of default account
                make new reminder with properties {{name:"{text}", due date:targetDate}}
            end tell
        end tell
        '''
        
        result = subprocess.run(['osascript', '-e', script], capture_output=True, text=True)
        if result.returncode != 0:
            print(f"AppleScript error: {result.stderr}")
        else:
            print(f"Reminder created successfully: {text} at {target_datetime.strftime('%I:%M %p')}")
    except Exception as e:
        print(f"Error setting macOS reminder: {e}")
        import traceback
        traceback.print_exc()


def open_application(app_name):
    """Opens a macOS application."""
    try:
        subprocess.Popen(['open', '-a', app_name])
        return True
    except Exception:
        return False

def set_volume(level):
    """Sets system volume (0-100)."""
    try:
        # Convert 0-100 to 0-7 (approximate for macOS)
        vol = int(int(level) / 100 * 7)
        subprocess.run(['osascript', '-e', f'set volume {vol}'])
        return True
    except:
        return False

def open_website(site_name):
    """Opens popular websites by name."""
    websites = {
        "youtube": "https://youtube.com",
        "gmail": "https://gmail.com",
        "google": "https://google.com",
        "facebook": "https://facebook.com",
        "instagram": "https://instagram.com",
        "twitter": "https://twitter.com",
        "linkedin": "https://linkedin.com",
        "github": "https://github.com",
        "stackoverflow": "https://stackoverflow.com",
        "reddit": "https://reddit.com",
        "netflix": "https://netflix.com",
        "amazon": "https://amazon.com",
        "spotify": "https://open.spotify.com",
    }
    
    url = websites.get(site_name.lower())
    if url:
        webbrowser.open(url)
        return True
    return False

def save_note(content):
    """Saves a note to a file."""
    try:
        notes_dir = os.path.expanduser("~/Documents/JARVIS_Notes")
        os.makedirs(notes_dir, exist_ok=True)
        
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        filename = f"note_{timestamp}.txt"
        filepath = os.path.join(notes_dir, filename)
        
        with open(filepath, 'w') as f:
            f.write(content)
        return filepath
    except:
        return None

def get_battery_status():
    """Gets battery percentage on macOS."""
    try:
        result = subprocess.run(['pmset', '-g', 'batt'], capture_output=True, text=True)
        output = result.stdout
        # Extract percentage
        match = re.search(r'(\d+)%', output)
        if match:
            return match.group(1)
    except:
        pass
    return None

def take_screenshot():
    """Takes a screenshot on macOS."""
    try:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        filepath = os.path.expanduser(f"~/Desktop/screenshot_{timestamp}.png")
        subprocess.run(['screencapture', filepath])
        return filepath
    except:
        return None

def calculate(expression):
    """Safely evaluates a math expression."""
    try:
        # Remove any non-math characters for safety
        allowed = set('0123456789+-*/(). ')
        if not all(c in allowed for c in expression):
            return None
        result = eval(expression)
        return str(result)
    except:
        return None

def smart_open(target, target_type="app", url=None):
    """
    Intelligently open apps, websites, or files.
    
    Args:
        target: Name or path of what to open
        target_type: 'app', 'website', or 'file'
        url: Optional URL for websites
    """
    if target_type == "website" and url:
        webbrowser.open(url)
        return True
    elif target_type == "app":
        return open_application(target)
    elif target_type == "file":
        try:
            subprocess.run(['open', target])
            return True
        except:
            return False
    return False

def smart_search(query, platform="google"):
    """
    Perform web or platform-specific search.
    
    Args:
        query: Search query
        platform: 'google', 'youtube', 'duckduckgo', etc.
    """
    from urllib.parse import quote_plus
    
    search_urls = {
        "google": f"https://www.google.com/search?q={quote_plus(query)}",
        "youtube": f"https://www.youtube.com/results?search_query={quote_plus(query)}",
        "duckduckgo": f"https://duckduckgo.com/?q={quote_plus(query)}",
        "wikipedia": f"https://en.wikipedia.org/wiki/Special:Search?search={quote_plus(query)}",
    }
    
    url = search_urls.get(platform.lower(), search_urls["google"])
    webbrowser.open(url)
    return True

def smart_play(query, platform="youtube"):
    """
    Search and play video/music.
    
    Args:
        query: What to play
        platform: Platform to play on (default: youtube)
    """
    global fallback
    
    if fallback is None:
        fallback = get_fallback()
    
    if platform.lower() == "youtube":
        # Use fallback system's YouTube search
        url, title = fallback.get_youtube_play_url(query)
        webbrowser.open(url)
        return title
    else:
        # Fallback to search
        smart_search(query, platform)
        return query

def answer_question(question):

    """Answer user questions using intelligent multi-level fallback system."""
    global cache, fallback, knowledge, ai_quota_exceeded, api_call_count
    
    # Initialize systems if needed
    if cache is None:
        cache = get_cache()
    if fallback is None:
        fallback = get_fallback()
    if knowledge is None:
        knowledge = get_knowledge()
    
    question_lower = question.lower().strip()
    
    # LEVEL 1: Check cache first (instant, previously answered)
    cached_answer = cache.get(question)
    if cached_answer:
        gui_queue.put(("status", "💾 Cached Response"))
        return cached_answer
    
    # LEVEL 2: Check knowledge base (instant, 100% accurate)
    kb_answer, confidence = knowledge.get_answer(question)
    if kb_answer and confidence > 0.75:
        gui_queue.put(("status", "📚 Knowledge Base"))
        cache.set(question, kb_answer, source="knowledge")
        return kb_answer
    
    # LEVEL 3: Try fallback systems (Wikipedia, DuckDuckGo)
    # Use for ANY factual questions if AI is unavailable or quota exceeded
    if not AI_AVAILABLE or ai_quota_exceeded:
        gui_queue.put(("status", "🔍 Searching..."))
        fallback_answer, source = fallback.get_answer(question)
        if fallback_answer:
            if source == "google":
                gui_queue.put(("status","Google"))
            elif source == "Gemini":
                gui_queue.put(("status", "🦆 gemini"))
            cache.set(question, fallback_answer, source=source)
            return fallback_answer
    
    # LEVEL 4: Use Gemini AI (when available and quota permits)
    if AI_AVAILABLE and model and not ai_quota_exceeded:
        # Check if we're approaching API limit
        if api_call_count >= api_call_limit:
            gui_queue.put(("status", "⚠️ API Limit Reached"))
            return "I've reached my AI quota limit for this session to preserve resources, ma'am. I can still help using my knowledge base and search capabilities."
        
        try:
            gui_queue.put(("status", "🧠 AI Thinking..."))
            api_call_count += 1
            
            # GROUNDED AI: Search first to get context
            search_context = ""
            gui_queue.put(("status", "🔍 Searching Web..."))
            try:
                # Use new multi-result context search
                search_results = fallback.get_search_context(question, num_results=10)
                
                if search_results:
                    search_context = "Context from web search (sorted by date):\n\n"
                    for i, res in enumerate(search_results, 1):
                        date_info = f" ({res['date_str']})" if res['date_str'] else ""
                        search_context += f"Result {i}: {res['title']}{date_info}\n"
                        search_context += f"Source: {res['href']}\n"
                        search_context += f"Summary: {res['body']}\n\n"
                    
                    gui_queue.put(("status", "🧠 Analyzing..."))
            except Exception as e:
                print(f"Search context error: {e}")

            # Enhanced prompt with Grounded AI context
            prompt = f"""You are JARVIS, a highly intelligent and professional AI assistant.

CRITICAL INSTRUCTIONS:
1.  **ACCURACY IS PARAMOUNT**: Provide ONLY factually correct information.
2.  **BE PROFESSIONAL**: Your tone should be helpful, polite, and direct. Always address the user as 'ma'am'.
3.  **USE CONTEXT**: The search context below contains multiple results, sorted by date (newest first). Use this to answer questions about recent events accurately.
4.  **BE COMPREHENSIVE**: Provide detailed answers. Don't be brief unless asked.
5.  **NO HALLUCINATIONS**: If you don't know, say "I don't have reliable information on that, ma'am."
6.  **CURRENT EVENTS**: If the question is about current events or real-time data, rely heavily on the search context, paying attention to the dates.

{search_context}
User Question: {question}

Provide a comprehensive, detailed, and accurate answer."""
            
            response = model.generate_content(prompt)

            answer = response.text
            
            # Cache successful AI response
            cache.set(question, answer, source="ai")
            gui_queue.put(("status", "✅ AI Response"))
            return answer
            
        except Exception as e:
            error_msg = str(e)
            print(f"AI Error: {error_msg}")
            
            # Handle specific errors
            if "429" in error_msg or "quota" in error_msg.lower():
                ai_quota_exceeded = True
                gui_queue.put(("status", "🔴 AI Quota Exceeded"))
                # Try fallback one more time for this question
                fallback_answer, source = fallback.get_answer(question)
                if fallback_answer:
                    cache.set(question, fallback_answer, source=source)
                    return fallback_answer
                return "My AI quota has been exceeded, ma'am. I'm now using alternative sources. You may need to upgrade your API key at aistudio.google.com for full AI capabilities."
            
            elif "404" in error_msg or "not found" in error_msg.lower():
                gui_queue.put(("status", "⚠️ AI Model Error"))
                return "There's an issue with the AI model configuration, ma'am. Using fallback systems."
            
            else:
                gui_queue.put(("status", "⚠️ AI Error"))
                # Try fallback
                fallback_answer, source = fallback.get_answer(question)
                if fallback_answer:
                    cache.set(question, fallback_answer, source=source)
                    return fallback_answer
                return "I encountered an error with my AI, ma'am. Let me search the web for you."
    
    # LEVEL 5: AI not available - inform user
    if not AI_AVAILABLE or ai_quota_exceeded:
        gui_queue.put(("status", "🟡 Limited Mode"))
        # One more fallback attempt
        fallback_answer, source = fallback.get_answer(question)
        if fallback_answer:
            cache.set(question, fallback_answer, source=source)
            return fallback_answer
    
    # LEVEL 6: Last resort - web search
    gui_queue.put(("status", "🌐 Web Search"))
    return None  # Will trigger web search in process_command

# --- GUI Class ---
class GUI:
    def __init__(self, root):
        self.root = root
        self.root.title("JARVIS Interface")
        self.root.geometry("900x700")
        
        # Pink Theme Colors
        self.colors = {
            "bg": "#2D0A1E",          # Deep Purple/Pink Background
            "header_bg": "#4A0E2E",   # Darker Pink Header
            "accent": "#FF007F",      # Hot Pink Accent
            "text": "#FFD1DC",        # Soft Pink Text
            "chat_bg": "#3B0E25",     # Chat Background
            "user_text": "#FFFFFF",   # White User Text
            "jarvis_text": "#FF69B4"  # Hot Pink JARVIS Text
        }
        
        self.root.configure(bg=self.colors["bg"])
        
        # Header frame with title
        self.header_frame = tk.Frame(root, bg=self.colors["header_bg"], height=80)
        self.header_frame.pack(fill=tk.X, padx=0, pady=0)
        self.header_frame.pack_propagate(False)
        
        # Title label
        self.title_label = tk.Label(
            self.header_frame,
            text="J.A.R.V.I.S.",
            font=("Helvetica Neue", 32, "bold"),
            fg=self.colors["accent"],
            bg=self.colors["header_bg"]
        )
        self.title_label.pack(pady=20)
        
        # Subtitle
        self.subtitle_label = tk.Label(
            self.header_frame,
            text="Just A Rather Very Intelligent System",
            font=("Helvetica Neue", 10),
            fg=self.colors["text"],
            bg=self.colors["header_bg"]
        )
        self.subtitle_label.place(relx=0.5, rely=0.75, anchor="center")
        
        # Chat display area with modern styling
        self.chat_frame = tk.Frame(root, bg=self.colors["bg"])
        self.chat_frame.pack(fill=tk.BOTH, expand=True, padx=30, pady=20)
        
        # Scrollbar for chat
        self.scrollbar = tk.Scrollbar(self.chat_frame, bg=self.colors["header_bg"], troughcolor=self.colors["bg"])
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Text widget for chat history with modern colors
        self.chat_display = tk.Text(
            self.chat_frame,
            bg=self.colors["chat_bg"],
            fg=self.colors["text"],
            font=("SF Mono", 14),
            wrap=tk.WORD,
            yscrollcommand=self.scrollbar.set,
            state=tk.DISABLED,
            padx=20,
            pady=15,
            borderwidth=0,
            highlightthickness=0,
            insertbackground=self.colors["accent"]
        )
        self.chat_display.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.config(command=self.chat_display.yview)
        
        # Configure tags for different message types
        self.chat_display.tag_config("user", foreground=self.colors["user_text"], font=("SF Mono", 14, "bold"), spacing1=10)
        self.chat_display.tag_config("jarvis", foreground=self.colors["jarvis_text"], font=("SF Mono", 14), spacing1=5, spacing3=15)
        
        # Entry frame with modern styling
        self.entry_frame = tk.Frame(root, bg=self.colors["header_bg"], height=60)
        self.entry_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=30, pady=20)
        
        self.entry_label = tk.Label(
            self.entry_frame,
            text="⌨️",
            fg=self.colors["accent"],
            bg=self.colors["header_bg"],
            font=("Helvetica", 18)
        )
        self.entry_label.pack(side=tk.LEFT, padx=(10, 5))
        
        # Modern entry field
        self.entry = tk.Entry(
            self.entry_frame,
            font=("SF Mono", 14),
            bg=self.colors["chat_bg"],
            fg=self.colors["user_text"],
            insertbackground=self.colors["accent"],
            borderwidth=0,
            highlightthickness=2,
            highlightbackground=self.colors["bg"],
            highlightcolor=self.colors["accent"]
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10, ipady=8)
        self.entry.bind("<Return>", self.on_enter_pressed)
        
        # Status indicator
        self.status_label = tk.Label(
            self.entry_frame,
            text="🎤 Listening",
            fg="#4ade80", # Keep green for "Listening" as it's universal
            bg=self.colors["header_bg"],
            font=("SF Mono", 9)
        )
        self.status_label.pack(side=tk.RIGHT, padx=10)
        
        self.is_video_active = False
        self.video_colors = ["#2D0A1E", "#3B0E25", "#4A0E2E", "#590E37", "#680E40"]
        self.current_color_index = 0
        
        # Add startup message with system status
        self.root.after(500, self.show_startup_message)
        
        # Start animation loop
        self.animate_background()
        self.process_gui_queue()
    
    def show_startup_message(self):
        """Show startup message with system diagnostics."""
        global cache, fallback, knowledge
        
        # Initialize systems
        if cache is None:
            cache = get_cache()
        if fallback is None:
            fallback = get_fallback()
        if knowledge is None:
            knowledge = get_knowledge()
        
        # Get statistics
        cache_stats = cache.get_stats()
        kb_stats = knowledge.get_stats()
        
        startup_msg = "JARVIS Professional Edition online, ma'am.\n\nReady to assist."
        
        self.add_message("JARVIS", startup_msg)
    
    
    def add_message(self, sender, message):
        """Add a message to the chat display."""
        self.chat_display.config(state=tk.NORMAL)
        
        if sender == "USER":
            self.chat_display.insert(tk.END, f"You: ", "user")
            self.chat_display.insert(tk.END, f"{message}\n", "user")
        else:
            self.chat_display.insert(tk.END, f"JARVIS: ", "jarvis")
            self.chat_display.insert(tk.END, f"{message}\n", "jarvis")
        
        self.chat_display.config(state=tk.DISABLED)
        self.chat_display.see(tk.END)  # Auto-scroll to bottom
    
    def on_enter_pressed(self, event):
        """Handle typed command when Enter is pressed."""
        command = self.entry.get().strip()
        if command:
            self.add_message("USER", command)
            self.entry.delete(0, tk.END)
            # Process the command directly without wake word
            process_command(command)

    def set_color(self, color):
        self.is_video_active = False
        try:
            self.root.configure(bg=color)
            self.chat_frame.configure(bg=color)
        except:
            pass

    def start_video(self):
        self.is_video_active = True

    def stop_video(self):
        self.is_video_active = False
        self.root.configure(bg=self.colors["bg"])
        self.chat_frame.configure(bg=self.colors["bg"])

    def animate_background(self):
        if self.is_video_active:
            # Simulate video with gradient/color shift
            color = self.video_colors[self.current_color_index]
            self.root.configure(bg=color)
            self.chat_frame.configure(bg=color)
            self.current_color_index = (self.current_color_index + 1) % len(self.video_colors)
        
        self.root.after(100, self.animate_background)

    def process_gui_queue(self):
        # Process GUI updates
        try:
            while True:
                action, value = gui_queue.get_nowait()
                if action == "color":
                    self.set_color(value)
                elif action == "video_start":
                    self.start_video()
                elif action == "video_stop":
                    self.stop_video()
                elif action == "darker":
                    current = self.root.cget("bg")
                    if current == "white": self.set_color("gray")
                    elif current == "gray": self.set_color("black")
                elif action == "lighter":
                    current = self.root.cget("bg")
                    if current == "black": self.set_color("gray")
                    elif current == "gray": self.set_color("white")
                elif action == "chat":
                    sender, message = value
                    self.add_message(sender, message)
                elif action == "status":
                    self.status_label.config(text=value)
                    if "Listening" in value:
                        self.status_label.config(fg="#4ade80") # Green
                    else:
                        self.status_label.config(fg="#facc15") # Yellow
                elif action == "minimize":
                    self.root.iconify()
                elif action == "restore":
                    self.root.deiconify()
                    self.root.lift()
        except queue.Empty:
            pass
            
        self.root.after(100, self.process_gui_queue)

# --- Voice Logic ---

def listen_for_wake_word():
    """Initialize background listening using speech_recognition's callback system."""
    r = sr.Recognizer()
    m = sr.Microphone()
    
    with m as source:
        r.adjust_for_ambient_noise(source, duration=1)
    
    print(f"Listening for '{WAKE_WORD}'...")
    
    def callback(recognizer, audio):
        """Callback function for background listening."""
        try:
            # Update status to processing
            gui_queue.put(("status", "🤔 Processing..."))
            
            text = recognizer.recognize_google(audio).lower()
            print(f"Heard: {text}")
            
            # Check for wake word and extract command from same sentence
            command_to_process = None
            has_wake_word = False
            
            # Check if wake word is present
            if WAKE_WORD and WAKE_WORD in text:
                has_wake_word = True
                # Remove wake word but preserve the rest
                command_to_process = text.replace(WAKE_WORD, "", 1).strip()
                # Remove common filler words after wake word
                command_to_process = command_to_process.lstrip(",.!? ")
                
            elif any(alias in text for alias in ALIASES):
                has_wake_word = True
                for alias in ALIASES:
                    if alias in text:
                        command_to_process = text.replace(alias, "", 1).strip()
                        command_to_process = command_to_process.lstrip(",.!? ")
                        break
            else:
                # Process any command even without wake word (for follow-up commands)
                command_to_process = text
            
            # Respond to wake word
            if has_wake_word:
                speak("Yes ma'am")
            
            # Process the command if we have one
            if command_to_process and command_to_process.strip():
                print(f"Processing command: {command_to_process}")
                gui_queue.put(("chat", ("USER", command_to_process)))
                # Run processing in a separate thread to keep listener active
                threading.Thread(target=process_command, args=(command_to_process,), daemon=True).start()
            
            # Reset status to listening
            gui_queue.put(("status", "🎤 Listening"))
                    
        except sr.UnknownValueError:
            gui_queue.put(("status", "🎤 Listening"))
        except sr.RequestError:
            gui_queue.put(("status", "⚠️ Error"))
        except Exception as e:
            print(f"Error in callback: {e}")
            gui_queue.put(("status", "🎤 Listening"))
    
    # Start background listening
    # Increased time limit to 15s to capture full commands without cutting off
    stop_listening = r.listen_in_background(m, callback, phrase_time_limit=15)
    return stop_listening

def process_command(command):
    global parser
    
    # Initialize parser if needed
    if parser is None:
        parser = get_parser()
    
    command_lower = command.lower().strip()
    
    # --- INTELLIGENT COMMAND PARSING (NEW!) ---
    # Try to parse command using the intelligent parser first
    parsed = parser.parse(command_lower)
    
    if parsed['intent'] == 'open':
        # Handle OPEN commands
        target = parsed['target']
        target_type = parsed['type']
        
        if target_type == 'website':
            speak(f"Opening {target}, ma'am.")
            smart_open(target, 'website', parsed.get('url'))
            return
        elif target_type == 'app':
            speak(f"Opening {target}, ma'am.")
            if not smart_open(target, 'app'):
                speak(f"I couldn't find {target}, ma'am. Let me search for it.")
                smart_search(f"how to open {target}")
            return
    
    elif parsed['intent'] == 'search':
        # Handle SEARCH commands
        query = parsed['target']
        platform = parsed.get('platform', 'google')
        
        if platform == 'youtube':
            speak(f"Searching YouTube for {query}, ma'am.")
        elif platform == 'google':
            speak(f"Searching for {query}, ma'am.")
        else:
            speak(f"Searching {platform} for {query}, ma'am.")
        
        smart_search(query, platform)
        return
    
    elif parsed['intent'] == 'play':
        # Handle PLAY commands
        query = parsed['target']
        platform = parsed.get('platform', 'youtube')
        media_type = parsed.get('type', 'video')
        
        if media_type == 'music':
            speak(f"Playing {query} on {platform}, ma'am.")
        else:
            speak(f"Playing {query}, ma'am.")
        
        title = smart_play(query, platform)
        return
    
    # --- LEGACY COMMAND PROCESSING (Fallback for non-parsed commands) ---
    command = command_lower
    
    # --- 1. System Automation ---
    
    # Open Websites (legacy - keep for backward compatibility)
    if "open" in command and any(site in command for site in ["youtube", "gmail", "google", "facebook", "instagram", "twitter", "linkedin", "github", "stackoverflow", "reddit", "netflix", "amazon", "spotify"]):

        for site in ["youtube", "gmail", "google", "facebook", "instagram", "twitter", "linkedin", "github", "stackoverflow", "reddit", "netflix", "amazon", "spotify"]:
            if site in command:
                speak(f"Opening {site}, ma'am.")
                open_website(site)
                return
    
    # Open Applications
    if "open" in command:
        app_name = command.replace("open", "").strip()
        speak(f"Opening {app_name}, ma'am.")
        if open_application(app_name):
            return

    # Volume Control
    if "volume" in command:
        if "set" in command or "change" in command:
            # Extract number
            numbers = re.findall(r'\d+', command)
            if numbers:
                level = numbers[0]
                speak(f"Setting volume to {level} percent.")
                set_volume(level)
                return
        elif "up" in command or "increase" in command:
             speak("Increasing volume.")
             subprocess.run(['osascript', '-e', 'set volume output volume (output volume of (get volume settings) + 10)'])
             return
        elif "down" in command or "decrease" in command:
             speak("Decreasing volume.")
             subprocess.run(['osascript', '-e', 'set volume output volume (output volume of (get volume settings) - 10)'])
             return

    # --- 2. Reminders, Timers, and Alarms ---
    # Check for various reminder/timer/alarm phrasings
    if "remind" in command or "reminder" in command or "timer" in command or "alarm" in command:
        try:
            from datetime import datetime, timedelta
            
            # PATTERN 1: Specific time (alarm) - "at 11:00 AM", "for 11:00 AM tomorrow"
            # Matches: "11:00 AM", "11 AM", "11:30 PM", etc.
            time_specific_pattern = r'(?:at|for)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|AM|PM)'
            time_match = re.search(time_specific_pattern, command)
            
            if time_match:
                hour = int(time_match.group(1))
                minute = int(time_match.group(2)) if time_match.group(2) else 0
                am_pm = time_match.group(3).lower()
                
                # Convert to 24-hour format
                if am_pm == 'pm' and hour != 12:
                    hour += 12
                elif am_pm == 'am' and hour == 12:
                    hour = 0
                
                # Determine if it's today or tomorrow
                now = datetime.now()
                target_date = now.date()
                
                if 'tomorrow' in command:
                    target_date = (now + timedelta(days=1)).date()
                elif 'today' in command:
                    target_date = now.date()
                else:
                    # If time has passed today, assume tomorrow
                    target_time = datetime.combine(now.date(), datetime.min.time()).replace(hour=hour, minute=minute)
                    if target_time <= now:
                        target_date = (now + timedelta(days=1)).date()
                
                # Create target datetime
                target_datetime = datetime.combine(target_date, datetime.min.time()).replace(hour=hour, minute=minute)
                seconds_until = int((target_datetime - now).total_seconds())
                
                if seconds_until <= 0:
                    speak("That time has already passed, ma'am. Please specify a future time.")
                    return
                
                # Extract task description
                task = command
                # Remove time-related parts
                task = re.sub(time_specific_pattern, '', task, flags=re.IGNORECASE).strip()
                task = re.sub(r'\b(set|a|an|the|remind|reminder|alarm|me|to|for|at|today|tomorrow)\b', '', task, flags=re.IGNORECASE).strip()
                task = ' '.join(task.split())
                
                if not task or len(task) < 2:
                    task = "alarm"
                
                # Format time for response
                time_str = target_datetime.strftime("%I:%M %p")
                day_str = "tomorrow" if target_date > now.date() else "today"
                
                speak(f"Alarm set for {time_str} {day_str}, ma'am.")
                set_reminder(task, seconds_until)
                return
            
            # PATTERN 2: Duration-based (existing functionality)
            # "in 20 seconds", "after 20 sec", "for 20 seconds"
            time_pattern = r'(in|after|for)\s+(\d+)\s+(second|minute|hour|sec|min|hr)s?'
            match = re.search(time_pattern, command)
            
            if match:
                amount = int(match.group(2))
                unit = match.group(3)
                
                seconds = 0
                if "sec" in unit:
                    seconds = amount
                elif "min" in unit:
                    seconds = amount * 60
                elif "hour" in unit or "hr" in unit:
                    seconds = amount * 3600
                
                # Extract task: everything that's not the time part or command words
                task = command
                
                # 1. Remove the time part FIRST (e.g. "in 20 seconds")
                # Use the exact match we found to ensure we remove the right thing
                task = re.sub(time_pattern, '', task, count=1, flags=re.IGNORECASE).strip()
                
                # 2. Remove command words
                task = re.sub(r'\b(set|a|an|the|remind|reminder|timer|me|to|for|service)\b', '', task, flags=re.IGNORECASE).strip()
                
                # Clean up extra spaces
                task = ' '.join(task.split())
                
                if not task or len(task) < 2:
                    task = "the timer" if "timer" in command else "something"
                
                if seconds > 0:
                    if "timer" in command:
                        speak(f"Timer set for {amount} {unit}s, ma'am.")
                    else:
                        speak(f"I've set a reminder for {task} in {amount} {unit}s.")
                    set_reminder(task, seconds)
                    return
            else:
                speak("I heard the reminder command, but I couldn't find the time. Please say something like 'in 5 minutes', 'for 20 seconds', or 'at 11:00 AM tomorrow'.")
                return
        except Exception as e:
            print(f"Reminder Error: {e}")
            import traceback
            traceback.print_exc()
            speak("I encountered an error setting that reminder, ma'am.")
            return

    # --- 3. Basic Interactions ---
    if command in ["jarvis", "hello", "hi", "hey", ""]:
        speak("Yes ma'am, ready for your command.")
        return
    
    if "background" in command or "color" in command or "change" in command:
        # Extract color
        colors = ["blue", "green", "pink", "purple", "red", "yellow", "white", "black", "orange", "cyan", "grey", "gray"]
        found_color = None
        for c in colors:
            if c in command:
                found_color = c
                break
        
        if found_color:
            speak(f"Changing background to {found_color}, ma'am.")
            gui_queue.put(("color", found_color))
        else:
            speak("I didn't catch the color, ma'am.")
            
    elif "video" in command:
        if "start" in command or "play" in command:
            speak("Starting video background, ma'am.")
            gui_queue.put(("video_start", None))
        elif "stop" in command or "pause" in command:
            speak("Stopping video background, ma'am.")
            gui_queue.put(("video_stop", None))
            
    elif "darker" in command or "dark" in command:
        speak("Making background darker, ma'am.")
        gui_queue.put(("darker", None))
    elif "lighter" in command or "light" in command or "bright" in command:
        speak("Making background lighter, ma'am.")
        gui_queue.put(("lighter", None))
        
    # --- 4. Notes & File Operations ---
    elif "save note" in command or "take note" in command or "write note" in command:
        note_content = command.replace("save note", "").replace("take note", "").replace("write note", "").strip()
        if note_content:
            filepath = save_note(note_content)
            if filepath:
                speak(f"Note saved successfully, ma'am.")
            else:
                speak("I couldn't save the note, ma'am.")
        else:
            speak("What would you like me to note down, ma'am?")
        return
    
    # --- 5. Time Queries ---
    elif "time" in command and any(word in command for word in ["what", "current", "now"]):
        # Extract location if present
        location = None
        
        # Common patterns: "time in X", "time at X", "time in X now"
        time_patterns = [
            r'time (?:in|at) ([a-z\s]+?)(?:\s+now)?(?:\s+\?)?$',
            r'current time (?:in|at) ([a-z\s]+)',
            r'what (?:is|\'s) (?:the )?time (?:in|at) ([a-z\s]+)',
        ]
        
        for pattern in time_patterns:
            match = re.search(pattern, command)
            if match:
                location = match.group(1).strip()
                # Remove common words
                location = re.sub(r'\b(the|now|currently|right)\b', '', location).strip()
                break
        
        # Get the time
        current_time = get_current_time(location)
        
        if current_time:
            if location:
                speak(f"The current time in {location.title()} is {current_time}, ma'am.")
            else:
                speak(f"The current time is {current_time}, ma'am.")
        else:
            if location:
                speak(f"I don't have timezone information for {location}, ma'am. Let me search for that.")
                # Fall through to question answering
            else:
                # No location, just give local time
                from datetime import datetime
                now = datetime.now()
                speak(f"The current time is {now.strftime('%I:%M %p')}, ma'am.")
        return
    
    # --- 6. System Information ---
    elif "battery" in command:
        battery = get_battery_status()
        if battery:
            speak(f"Battery is at {battery} percent, ma'am.")
        else:
            speak("I couldn't check the battery status, ma'am.")
        return
    
    # --- 7. Screenshot ---
    elif "screenshot" in command or "take a picture" in command or "capture screen" in command:
        filepath = take_screenshot()
        if filepath:
            speak("Screenshot taken and saved to desktop, ma'am.")
        else:
            speak("I couldn't take a screenshot, ma'am.")
        return
    
    # --- 8. Math Calculations ---
    elif "calculate" in command or "what is" in command and any(op in command for op in ['+', '-', '*', '/', 'plus', 'minus', 'times', 'divided']):
        # Extract the math expression
        expr = command.replace("calculate", "").replace("what is", "").strip()
        # Replace words with symbols
        expr = expr.replace("plus", "+").replace("minus", "-").replace("times", "*").replace("divided by", "/")
        result = calculate(expr)
        if result:
            speak(f"The answer is {result}, ma'am.")
        else:
            speak("I couldn't calculate that, ma'am.")
        return
        
    elif "stop" in command and "video" not in command:
        # Stop command - Silence JARVIS immediately
        print("Stopping speech...")
        gui_queue.put(("status", "🤫 Silenced"))
        # Kill any running 'say' processes immediately
        subprocess.run(['killall', 'say'], stderr=subprocess.DEVNULL)
        return

    # Window management - check for minimize/restore/hide BEFORE exit/close
    elif "minimise" in command or "minimize" in command or "hide" in command:
        # Check if it's for JARVIS window specifically
        if "window" in command or "jarvis" in command:
            speak("Minimizing window, ma'am.")
            gui_queue.put(("minimize", None))
            return
        else:
            # Minimize another application
            app_name = command
            for word in ["minimise", "minimize", "hide", "the", "application", "app", "window", "of", "please"]:
                app_name = app_name.replace(word, "")
            app_name = app_name.strip()
            
            if app_name and len(app_name) > 2:
                speak(f"Minimizing {app_name}, ma'am.")
                try:
                    # AppleScript to minimize all windows of the app
                    script = f'''
                    tell application "System Events"
                        tell process "{app_name.title()}"
                            set visible to false
                        end tell
                    end tell
                    '''
                    subprocess.run(['osascript', '-e', script], timeout=3)
                except Exception as e:
                    speak(f"I couldn't minimize {app_name}, ma'am.")
                return

    elif "restore" in command or "show" in command or "maximise" in command or "maximize" in command:
        if "window" in command or "jarvis" in command or "application" in command or "app" in command:
            speak("Restoring window, ma'am.")
            gui_queue.put(("restore", None))
            return

    # Exit/Shutdown - "shutdown jarvis", "exit jarvis", or "thank you jarvis"
    elif ("shutdown" in command or "quit" in command or "thank you" in command or "thanks" in command) and ("jarvis" in command or len(command.split()) <= 3):
        speak("You're welcome, ma'am. Powering down.")
        # Give it a moment to speak before killing
        time.sleep(2)
        sys.exit(0)
    
    # Exit/Close application - handle "close X" or "exit X"
    elif ("exit" in command or "close" in command or "quit" in command):
        # Extract app name - remove common words
        app_name = command
        for word in ["exit", "close", "quit", "the", "application", "app", "window", "of", "please"]:
            app_name = app_name.replace(word, "")
        app_name = app_name.strip()
        
        # Check if there's a valid app name
        if app_name and len(app_name) > 2 and app_name not in ["it", "this", "that"]:
            speak(f"Attempting to close {app_name}, ma'am.")
            # Try to close the app using osascript
            try:
                result = subprocess.run(
                    ['osascript', '-e', f'tell application "{app_name.title()}" to quit'], 
                    timeout=3,
                    capture_output=True,
                    text=True
                )
                if result.returncode != 0:
                    speak(f"I couldn't close {app_name}, ma'am. It may not be running or the name might be incorrect.")
            except subprocess.TimeoutExpired:
                speak(f"The command timed out, ma'am.")
            except Exception as e:
                speak(f"I couldn't close {app_name}, ma'am. You may need to close it manually.")
            return
    else:
        # --- 8. Intelligent Question Answering ---
        answer = answer_question(command)
        
        if answer:
            # JARVIS has an answer
            speak(answer)
        else:
            # Last resort: Try a more aggressive web search before giving up
            try:
                # Try one more time with a relaxed search
                fallback_answer, source = fallback.get_answer(command)
                if fallback_answer:
                    speak(fallback_answer)
                    return
            except:
                pass
            
            # Only if everything fails, open browser
            import urllib.parse
            search_query = urllib.parse.quote(command)
            search_url = f"https://www.google.com/search?q={search_query}"
            
            speak(f"Let me search the web for you, ma'am.")
            webbrowser.open(search_url)

# --- Main ---

def main():
    # Start background voice listener (returns stop function)
    stop_listening = listen_for_wake_word()
    
    # Start GUI (this blocks until window closes)
    root = tk.Tk()
    
    # Initialize AI (prompts for key if needed)
    # We do this after creating root so we can use it as parent for dialog
    root.after(1000, lambda: initialize_ai(root))
    
    app = GUI(root)
    
    try:
        root.mainloop()
    finally:
        stop_listening(wait_for_stop=False)

if __name__ == "__main__":
    main()
