#!/usr/bin/env python3
"""Debug script for chatbot import - narrow down the issue"""

import sys
import os

print("Step 1: Setup", file=sys.stderr, flush=True)
from dotenv import load_dotenv
load_dotenv()

from flask import Flask
app = Flask(__name__)

print("Step 2: Import from ai_engine.chatbot", file=sys.stderr, flush=True)
sys.stderr.flush()

# This is what chatbot/routes.py does at the top
print("   - Importing SmartChatbot", file=sys.stderr, flush=True)
sys.stderr.flush()
from ai_engine.chatbot import SmartChatbot
print("   ✅", file=sys.stderr, flush=True)
sys.stderr.flush()

print("Step 3: Importing database", file=sys.stderr, flush=True)
from database import get_db
print("✅", file=sys.stderr, flush=True)

print("Done!")
