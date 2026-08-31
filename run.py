#!/usr/bin/env python3
"""Simple script to run the app with proper error handling"""

import sys
import os

print("Starting Smart Complaint System...", file=sys.stderr)
sys.stderr.flush()

try:
    print("Step 1: Importing Flask...", file=sys.stderr)
    sys.stderr.flush()
    from flask import Flask
    print("✅", file=sys.stderr)
    sys.stderr.flush()
    
    print("Step 2: Importing from app...", file=sys.stderr)
    sys.stderr.flush()
    from app import app, socketio, init_db
    print("✅ Modules imported", file=sys.stderr)
    sys.stderr.flush()
    
    with app.app_context():
        print("🔧 Initializing database...", file=sys.stderr)
        sys.stderr.flush()
        init_db()
        print("✅ Database initialized", file=sys.stderr)
        sys.stderr.flush()
        
        folders = [
            os.path.join(os.getcwd(), 'static', 'uploads'),
            os.path.join(os.getcwd(), 'static', 'uploads', 'audio')
        ]
        for folder in folders:
            if not os.path.exists(folder):
                os.makedirs(folder)
    
    port = int(os.getenv('PORT', 5001))
    print(f"🚀 Starting server on http://127.0.0.1:{port}", file=sys.stderr)
    sys.stderr.flush()
    
    socketio.run(app, debug=False, host='0.0.0.0', port=port, use_reloader=False, allow_unsafe_werkzeug=True)
    
except Exception as e:
    print(f"❌ ERROR: {e}", file=sys.stderr)
    import traceback
    traceback.print_exc(file=sys.stderr)
    sys.exit(1)
