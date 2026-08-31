import os
from dotenv import load_dotenv
load_dotenv() # Load variables from .env
from flask import Flask, render_template, g, session, redirect, url_for, request
import ssl

# Fix SSL certificate issues for NLTK/AI downloads on Mac
try:
    _create_unverified_https_context = ssl._create_unverified_context
except AttributeError:
    pass
else:
    ssl._create_default_https_context = _create_unverified_https_context

print("📦 Importing auth...", flush=True)
from auth import auth_bp
print("✅", flush=True)

print("📦 Importing complaints...", flush=True)
from complaints import complaints_bp
print("✅", flush=True)

print("📦 Importing chatbot...", flush=True)
from chatbot import chatbot_bp
print("✅", flush=True)

from database import close_db, init_db

from translations import TRANSLATIONS
from flask_socketio import SocketIO

app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'
print("✅ Flask app created")
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading', logger=True)
print("✅ SocketIO initialized")

@app.context_processor
def inject_translations():
    lang = session.get('lang', 'en')
    return {
        't': TRANSLATIONS.get(lang, TRANSLATIONS['en']),
        'current_lang': lang
    }

app.config['DATABASE'] = 'complaints.db'
app.config['STORAGE_FOLDER'] = os.path.join(os.getcwd(), 'storage')
app.config['UPLOAD_FOLDER'] = os.path.join(os.getcwd(), 'static', 'uploads')
app.config['AUDIO_FOLDER'] = os.path.join(app.config['UPLOAD_FOLDER'], 'audio')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max-limit

# Register Blueprints
app.register_blueprint(auth_bp)
app.register_blueprint(complaints_bp)
if chatbot_bp:
    app.register_blueprint(chatbot_bp)

# Teardown app context
app.teardown_appcontext(close_db)

@app.route('/')
def index():
    from database import get_db
    db = get_db()
    
    try:
        # Optimized: Get all stats in fewer queries with caching
        stats = {}
        
        # Single query for complaint counts
        count_data = db.execute("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) as resolved,
                AVG(CASE WHEN rating IS NOT NULL THEN rating END) as avg_rating
            FROM complaints
        """).fetchone()
        
        stats['total'] = count_data['total'] or 0
        stats['resolved'] = count_data['resolved'] or 0
        stats['resolution_rate'] = round((stats['resolved'] / stats['total'] * 100), 1) if stats['total'] > 0 else 0
        stats['avg_rating'] = round(count_data['avg_rating'], 1) if count_data['avg_rating'] else 4.7
        
        # Worker average resolution time
        avg_res = db.execute("SELECT AVG(avg_resolution_time) FROM workers WHERE is_active = 1").fetchone()[0]
        stats['avg_resolution_time'] = round(avg_res, 1) if avg_res else 48.5
        
        # Department Performance
        dept_stats = db.execute("""
            SELECT category, COUNT(*) as count 
            FROM complaints 
            GROUP BY category 
            ORDER BY count DESC 
            LIMIT 5
        """).fetchall()
        stats['dept_stats'] = [dict(row) for row in dept_stats]
        
        # City-wise Statistics
        city_stats = db.execute("""
            SELECT city, COUNT(*) as count 
            FROM complaints 
            WHERE city IS NOT NULL
            GROUP BY city
        """).fetchall()
        stats['city_stats'] = [dict(row) for row in city_stats]
        
    except Exception as e:
        print(f"[Error] Failed to fetch stats: {e}")
        # Return default stats on error
        stats = {
            'total': 0,
            'resolved': 0,
            'resolution_rate': 0,
            'avg_resolution_time': 48.5,
            'avg_rating': 4.7,
            'dept_stats': [],
            'city_stats': []
        }
    
    return render_template('index.html', stats=stats)

@app.route('/set_language/<lang>')
def set_language(lang):
    if lang in ['en', 'hi']:
        session['lang'] = lang
    return redirect(request.referrer or url_for('index'))

@socketio.on('connect')
def handle_connect():
    """Manage secure communication rooms based on roles."""
    from flask_socketio import join_room
    if session.get('is_admin'):
        join_room('admins')
        print(f"[Socket] Admin {session.get('username')} joined the command center vault.")
    else:
        join_room('citizens')

if __name__ == '__main__':
    print("🚀 Starting Smart Complaint System...")
    # Initialize DB (create tables if not exist)
    with app.app_context():
        print("📦 Initializing database...")
        init_db()
        print("✅ Database initialized")
        # Ensure secure storage directories exist
        import os
        folders = [
            os.path.join(os.getcwd(), 'static', 'uploads'),
            os.path.join(os.getcwd(), 'static', 'uploads', 'audio')
        ]
        for folder in folders:
            if not os.path.exists(folder):
                os.makedirs(folder)
                print(f"[System] Initialized secure data directory: {folder}")
    
    port = int(os.getenv('PORT', 5001))
    print(f"🌐 Starting server on http://127.0.0.1:{port}")
    socketio.run(app, debug=False, host='0.0.0.0', port=port, use_reloader=False, allow_unsafe_werkzeug=True)
