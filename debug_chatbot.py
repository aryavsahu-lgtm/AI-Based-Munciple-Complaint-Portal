#!/usr/bin/env python3
"""Debug script for chatbot import"""

import sys
import os

print("Step 1: Setup environment", file=sys.stderr, flush=True)
from dotenv import load_dotenv
load_dotenv()

print("Step 2: Import Flask", file=sys.stderr, flush=True)
from flask import Flask
app = Flask(__name__)
app.secret_key = 'test'

print("Step 3: Import auth", file=sys.stderr, flush=True)
from auth import auth_bp

print("Step 4: Import complaints", file=sys.stderr, flush=True)
from complaints import complaints_bp

app.register_blueprint(auth_bp)
app.register_blueprint(complaints_bp)

print("Step 5: Starting app context", file=sys.stderr, flush=True)
with app.app_context():
    print("Step 6: Now trying to import chatbot", file=sys.stderr, flush=True)
    sys.stderr.flush()
    from chatbot import chatbot_bp
    print("✅ Chatbot imported successfully!", file=sys.stderr, flush=True)
