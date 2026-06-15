"""
QueryCam - Streamlit GUI
Run: streamlit run app.py
"""

import streamlit as st
import sqlite3
import hashlib
import time
import datetime
import os
from pathlib import Path

# ── Config ────────────────────────────────────────────────────────────────────
DB_PATH = "querycam.db"
UPLOAD_DIR = Path("uploads")
REPORTS_DIR = Path("reports")
UPLOAD_DIR.mkdir(exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)

st.set_page_config(
    page_title="QueryCam",
    page_icon="🎥",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    /* Main background */
    .stApp { background-color: #0d1117; color: #e6edf3; }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #161b22;
        border-right: 1px solid #30363d;
    }

    /* Cards */
    .qc-card {
        background: #161b22;
        border: 1px solid #30363d;
        border-radius: 10px;
        padding: 20px;
        margin-bottom: 16px;
    }

    /* Chat bubbles */
    .chat-user {
        background: #1f3a5f;
        border-radius: 12px 12px 2px 12px;
        padding: 12px 16px;
        margin: 8px 0 8px 60px;
        color: #e6edf3;
    }
    .chat-bot {
        background: #1a2332;
        border: 1px solid #30363d;
        border-radius: 12px 12px 12px 2px;
        padding: 12px 16px;
        margin: 8px 60px 8px 0;
        color: #e6edf3;
    }
    .timestamp-badge {
        display: inline-block;
        background: #238636;
        color: white;
        border-radius: 4px;
        padding: 2px 8px;
        font-size: 12px;
        margin: 2px;
        cursor: pointer;
    }

    /* Status badges */
    .badge-green  { background:#238636; color:#fff; padding:3px 10px; border-radius:20px; font-size:12px; }
    .badge-yellow { background:#9e6a03; color:#fff; padding:3px 10px; border-radius:20px; font-size:12px; }
    .badge-red    { background:#da3633; color:#fff; padding:3px 10px; border-radius:20px; font-size:12px; }

    /* Input fields */
    .stTextInput input, .stTextArea textarea {
        background-color: #0d1117 !important;
        border: 1px solid #30363d !important;
        color: #e6edf3 !important;
        border-radius: 6px !important;
    }

    /* Buttons */
    .stButton button {
        background-color: #238636;
        color: white;
        border: none;
        border-radius: 6px;
        font-weight: 600;
    }
    .stButton button:hover { background-color: #2ea043; }

    /* Progress */
    .stProgress > div > div { background-color: #238636; }

    /* Tabs */
    .stTabs [data-baseweb="tab"] {
        background: #161b22;
        color: #8b949e;
        border-radius: 6px 6px 0 0;
    }
    .stTabs [aria-selected="true"] {
        background: #238636 !important;
        color: white !important;
    }

    /* Metric cards */
    .metric-box {
        background: #161b22;
        border: 1px solid #30363d;
        border-radius: 8px;
        padding: 14px;
        text-align: center;
    }
    .metric-val { font-size: 28px; font-weight: 700; color: #58a6ff; }
    .metric-lbl { font-size: 12px; color: #8b949e; margin-top: 4px; }

    h1, h2, h3 { color: #e6edf3 !important; }
    .stSelectbox label, .stFileUploader label { color: #8b949e; }
    hr { border-color: #30363d; }
</style>
""", unsafe_allow_html=True)

# ── Database helpers ───────────────────────────────────────────────────────────
def get_db():
    return sqlite3.connect(DB_PATH)

def init_db():
    con = get_db()
    cur = con.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT NOT NULL UNIQUE,
            hashed_pw     TEXT NOT NULL,
            failed        INTEGER DEFAULT 0,
            locked_until  DATETIME,
            created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS video_sessions (
            session_id   TEXT PRIMARY KEY,
            user_id      INTEGER,
            video_path   TEXT,
            fps          INTEGER DEFAULT 0,
            total_frames INTEGER DEFAULT 0,
            upload_time  DATETIME DEFAULT CURRENT_TIMESTAMP,
            status       TEXT DEFAULT 'Pending'
        );
        CREATE TABLE IF NOT EXISTS chat_log (
            log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER,
            session_id  TEXT,
            query_text  TEXT,
            answer_text TEXT,
            timestamp   DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS system_log (
            log_id      INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER,
            action_type TEXT,
            details     TEXT,
            event_time  DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    """)
    # Seed demo user (password: admin123)
    pw_hash = hashlib.sha256("admin123".encode()).hexdigest()
    cur.execute("INSERT OR IGNORE INTO users(username, hashed_pw) VALUES(?,?)",
                ("admin", pw_hash))
    con.commit(); con.close()

def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()

def log_event(user_id, action, details=""):
    con = get_db()
    con.execute("INSERT INTO system_log(user_id,action_type,details) VALUES(?,?,?)",
                (user_id, action, details))
    con.commit(); con.close()

# ── Session state defaults ─────────────────────────────────────────────────────
def init_state():
    defaults = {
        "logged_in": False, "user_id": None, "username": None,
        "active_session": None, "active_video": None,
        "chat_history": [], "gpu_locked": False, "vram_pct": 42,
        "ingestion_done": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

init_db()
init_state()

# ══════════════════════════════════════════════════════════════════════════════
# S1 — LOGIN SCREEN
# ══════════════════════════════════════════════════════════════════════════════
def screen_login():
    col_l, col_m, col_r = st.columns([1, 1.2, 1])
    with col_m:
        st.markdown("<br><br>", unsafe_allow_html=True)
        st.markdown("""
        <div style='text-align:center; margin-bottom:30px;'>
            <span style='font-size:52px;'>🎥</span>
            <h1 style='font-size:32px; margin:8px 0 4px;'>QueryCam</h1>
            <p style='color:#8b949e; font-size:14px;'>
                Offline Forensic Video Intelligence
            </p>
        </div>
        """, unsafe_allow_html=True)

        with st.container():
            st.markdown('<div class="qc-card">', unsafe_allow_html=True)
            st.markdown("#### 🔐 Sign In")
            username = st.text_input("Username", placeholder="Enter username")
            password = st.text_input("Password", type="password", placeholder="Enter password")

            col1, col2 = st.columns(2)
            with col1:
                login_btn = st.button("Sign In", use_container_width=True)
            with col2:
                st.markdown("<br>", unsafe_allow_html=True)

            if login_btn:
                if not username or not password:
                    st.error("Fill in both fields.")
                else:
                    con = get_db()
                    row = con.execute(
                        "SELECT user_id, hashed_pw, failed, locked_until FROM users WHERE username=?",
                        (username,)
                    ).fetchone()
                    con.close()

                    if not row:
                        st.error("Invalid credentials.")
                    else:
                        uid, stored_pw, failed, locked = row
                        now = datetime.datetime.now()

                        if locked and datetime.datetime.fromisoformat(locked) > now:
                            remaining = (datetime.datetime.fromisoformat(locked) - now).seconds // 60
                            st.error(f"Account locked. Try again in {remaining+1} min.")
                        elif hash_pw(password) != stored_pw:
                            new_failed = failed + 1
                            con = get_db()
                            if new_failed >= 3:
                                lock_time = (now + datetime.timedelta(minutes=5)).isoformat()
                                con.execute("UPDATE users SET failed=?, locked_until=? WHERE user_id=?",
                                            (new_failed, lock_time, uid))
                                st.error("Account locked for 5 minutes after 3 failed attempts.")
                            else:
                                con.execute("UPDATE users SET failed=? WHERE user_id=?", (new_failed, uid))
                                st.error(f"Wrong password. {3-new_failed} attempt(s) left.")
                            con.commit(); con.close()
                        else:
                            con = get_db()
                            con.execute("UPDATE users SET failed=0, locked_until=NULL WHERE user_id=?", (uid,))
                            con.commit(); con.close()
                            st.session_state.logged_in = True
                            st.session_state.user_id   = uid
                            st.session_state.username  = username
                            log_event(uid, "LOGIN", f"User {username} logged in")
                            st.rerun()

            st.markdown('</div>', unsafe_allow_html=True)

        st.markdown("""
        <p style='text-align:center; color:#8b949e; font-size:12px; margin-top:20px;'>
            🔒 Air-Gapped · Zero Network · Local Only
        </p>""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ══════════════════════════════════════════════════════════════════════════════
def render_sidebar():
    with st.sidebar:
        st.markdown(f"""
        <div style='text-align:center; padding:16px 0 8px;'>
            <span style='font-size:36px;'>🎥</span>
            <h2 style='margin:4px 0; font-size:20px;'>QueryCam</h2>
            <span class='badge-green'>● OFFLINE</span>
        </div>
        <hr>
        """, unsafe_allow_html=True)

        # User info
        st.markdown(f"""
        <div class='qc-card' style='padding:12px;'>
            <p style='margin:0; font-size:13px; color:#8b949e;'>Signed in as</p>
            <p style='margin:0; font-weight:700; font-size:15px;'>
                👤 {st.session_state.username}
            </p>
        </div>
        """, unsafe_allow_html=True)

        # Hardware status
        vram = st.session_state.vram_pct
        vram_color = "#238636" if vram < 70 else "#9e6a03" if vram < 90 else "#da3633"
        gpu_status = "🔒 LOCKED" if st.session_state.gpu_locked else "✅ FREE"
        st.markdown(f"""
        <div class='qc-card' style='padding:12px;'>
            <p style='margin:0 0 6px; font-size:12px; color:#8b949e;'>Hardware Status</p>
            <p style='margin:2px 0; font-size:13px;'>GPU Mutex: <b>{gpu_status}</b></p>
            <p style='margin:2px 0; font-size:13px;'>
                VRAM: <b style='color:{vram_color};'>{vram}%</b>
            </p>
        </div>
        """, unsafe_allow_html=True)

        # Active session
        if st.session_state.active_session:
            st.markdown(f"""
            <div class='qc-card' style='padding:12px;'>
                <p style='margin:0 0 4px; font-size:12px; color:#8b949e;'>Active Session</p>
                <p style='margin:0; font-size:12px; word-break:break-all; color:#58a6ff;'>
                    {st.session_state.active_session[:20]}...
                </p>
                <p style='margin:4px 0 0; font-size:12px;'>
                    📹 {st.session_state.active_video or 'No video'}
                </p>
            </div>
            """, unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🚪 Logout", use_container_width=True):
            log_event(st.session_state.user_id, "LOGOUT")
            for k in list(st.session_state.keys()):
                del st.session_state[k]
            st.rerun()

# ══════════════════════════════════════════════════════════════════════════════
# S2 — VIDEO UPLOAD & INGESTION
# ══════════════════════════════════════════════════════════════════════════════
def screen_upload():
    st.markdown("## 📹 Video Upload & Ingestion")

    col1, col2 = st.columns([1.6, 1])

    with col1:
        st.markdown('<div class="qc-card">', unsafe_allow_html=True)
        st.markdown("#### Upload Video File")

        uploaded = st.file_uploader(
            "Select MP4 or AVI file",
            type=["mp4", "avi"],
            help="Only MP4/AVI supported. File stays local."
        )

        if uploaded:
            file_size_mb = len(uploaded.getvalue()) / (1024*1024)
            st.markdown(f"""
            <div style='background:#0d1117; border:1px solid #30363d;
                        border-radius:6px; padding:12px; margin:12px 0;'>
                <p style='margin:0; font-size:13px;'>📄 <b>{uploaded.name}</b></p>
                <p style='margin:4px 0 0; font-size:12px; color:#8b949e;'>
                    Size: {file_size_mb:.1f} MB &nbsp;|&nbsp; Type: {uploaded.type}
                </p>
            </div>
            """, unsafe_allow_html=True)

            if st.button("🚀 Start Ingestion", use_container_width=True):
                if st.session_state.gpu_locked:
                    st.error("GPU is locked. Wait for current operation to finish.")
                else:
                    # Save file
                    save_path = UPLOAD_DIR / uploaded.name
                    with open(save_path, "wb") as f:
                        f.write(uploaded.getvalue())

                    # Create session
                    import uuid
                    sid = str(uuid.uuid4())[:8]
                    con = get_db()
                    con.execute(
                        "INSERT INTO video_sessions(session_id,user_id,video_path,status) VALUES(?,?,?,?)",
                        (sid, st.session_state.user_id, str(save_path), "Processing")
                    )
                    con.commit(); con.close()

                    st.session_state.active_session = sid
                    st.session_state.active_video   = uploaded.name
                    st.session_state.gpu_locked     = True

                    log_event(st.session_state.user_id, "INGESTION",
                              f"Started ingestion: {uploaded.name}")

                    # Simulate pipeline stages
                    progress = st.progress(0)
                    status_text = st.empty()

                    stages = [
                        (10, "🔍 OpenCV: Extracting frames..."),
                        (25, "🎞️ Motion Filter: Discarding static frames..."),
                        (45, "🤖 YOLOv11: Detecting objects..."),
                        (65, "🔒 GPU Mutex: Acquired for BLIP..."),
                        (80, "🧠 BLIP-VLM: Generating captions..."),
                        (90, "📊 Sentence-Transformer: Embedding vectors..."),
                        (98, "💾 ChromaDB: Indexing vectors..."),
                        (100, "✅ Ingestion Complete!"),
                    ]

                    for pct, msg in stages:
                        status_text.markdown(
                            f"<p style='color:#58a6ff;'>{msg}</p>",
                            unsafe_allow_html=True
                        )
                        progress.progress(pct)
                        time.sleep(0.6)

                    # Update DB
                    con = get_db()
                    con.execute("UPDATE video_sessions SET status='Completed' WHERE session_id=?", (sid,))
                    con.commit(); con.close()

                    st.session_state.gpu_locked   = False
                    st.session_state.vram_pct     = 42
                    st.session_state.ingestion_done = True

                    st.success(f"✅ Ingestion complete! Session ID: `{sid}`")
                    log_event(st.session_state.user_id, "INGESTION",
                              f"Completed: {uploaded.name}, session={sid}")

        st.markdown('</div>', unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="qc-card">', unsafe_allow_html=True)
        st.markdown("#### Pipeline Status")

        steps = [
            ("OpenCV Frame Extraction", st.session_state.ingestion_done),
            ("Motion Filter (≥60% drop)", st.session_state.ingestion_done),
            ("YOLOv11 Object Detection", st.session_state.ingestion_done),
            ("BLIP Caption Generation", st.session_state.ingestion_done),
            ("Vector Embedding", st.session_state.ingestion_done),
            ("ChromaDB Indexing", st.session_state.ingestion_done),
        ]
        for label, done in steps:
            icon = "✅" if done else "⏳"
            color = "#238636" if done else "#8b949e"
            st.markdown(
                f"<p style='margin:6px 0; font-size:13px; color:{color};'>"
                f"{icon} {label}</p>",
                unsafe_allow_html=True
            )

        st.markdown("<hr>", unsafe_allow_html=True)
        st.markdown("#### Past Sessions")
        con = get_db()
        sessions = con.execute(
            "SELECT session_id, video_path, status, upload_time FROM video_sessions "
            "WHERE user_id=? ORDER BY upload_time DESC LIMIT 5",
            (st.session_state.user_id,)
        ).fetchall()
        con.close()

        if sessions:
            for s in sessions:
                sid, vpath, status, utime = s
                badge = "badge-green" if status=="Completed" else \
                        "badge-yellow" if status=="Processing" else "badge-red"
                vname = Path(vpath).name if vpath else "Unknown"
                st.markdown(f"""
                <div style='background:#0d1117; border:1px solid #30363d;
                            border-radius:6px; padding:8px; margin:4px 0;
                            cursor:pointer;'>
                    <p style='margin:0; font-size:12px; font-weight:600;'>{vname}</p>
                    <p style='margin:2px 0 0; font-size:11px; color:#8b949e;'>
                        {sid} &nbsp;
                        <span class='{badge}'>{status}</span>
                    </p>
                </div>
                """, unsafe_allow_html=True)

                if st.button(f"Load  {sid}", key=f"load_{sid}"):
                    st.session_state.active_session = sid
                    st.session_state.active_video   = vname
                    st.session_state.ingestion_done = (status == "Completed")
                    st.rerun()
        else:
            st.markdown("<p style='color:#8b949e; font-size:13px;'>No sessions yet.</p>",
                        unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# S3 — FORENSIC QUERY (CHAT)
# ══════════════════════════════════════════════════════════════════════════════
def screen_query():
    st.markdown("## 🔍 Forensic Query Interface")

    if not st.session_state.active_session:
        st.warning("⚠️ No active session. Upload and ingest a video first.")
        return

    if not st.session_state.ingestion_done:
        st.warning("⚠️ Ingestion not complete for this session.")
        return

    # Metrics row
    con = get_db()
    chat_count = con.execute(
        "SELECT COUNT(*) FROM chat_log WHERE session_id=?",
        (st.session_state.active_session,)
    ).fetchone()[0]
    con.close()

    c1, c2, c3, c4 = st.columns(4)
    for col, val, lbl in [
        (c1, st.session_state.active_video or "—", "Active Video"),
        (c2, st.session_state.active_session[:8] if st.session_state.active_session else "—", "Session ID"),
        (c3, chat_count, "Queries Asked"),
        (c4, "✅ FREE" if not st.session_state.gpu_locked else "🔒 LOCKED", "GPU Status"),
    ]:
        with col:
            st.markdown(f"""
            <div class='metric-box'>
                <div class='metric-val'>{val}</div>
                <div class='metric-lbl'>{lbl}</div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Chat area
    col_chat, col_info = st.columns([2, 1])

    with col_chat:
        st.markdown('<div class="qc-card">', unsafe_allow_html=True)
        st.markdown("#### 💬 Chat")

        # Render history
        chat_container = st.container()
        with chat_container:
            if not st.session_state.chat_history:
                st.markdown("""
                <div style='text-align:center; padding:40px 0; color:#8b949e;'>
                    <p style='font-size:32px;'>🕵️</p>
                    <p>Ask a forensic question about your video.</p>
                    <p style='font-size:12px;'>
                        e.g. "When did the person with a backpack appear?"
                    </p>
                </div>
                """, unsafe_allow_html=True)
            else:
                for msg in st.session_state.chat_history:
                    if msg["role"] == "user":
                        st.markdown(
                            f"<div class='chat-user'>👤 {msg['content']}</div>",
                            unsafe_allow_html=True
                        )
                    else:
                        answer_html = msg["content"]
                        # Highlight timestamps
                        import re
                        answer_html = re.sub(
                            r'(\d{2}:\d{2}:\d{2})',
                            r"<span class='timestamp-badge'>⏱ \1</span>",
                            answer_html
                        )
                        st.markdown(
                            f"<div class='chat-bot'>🤖 {answer_html}</div>",
                            unsafe_allow_html=True
                        )

        st.markdown("<hr>", unsafe_allow_html=True)

        # Input
        query = st.text_input(
            "Your query",
            placeholder="e.g. When did the person with the red shirt appear?",
            label_visibility="collapsed"
        )

        col_send, col_clear = st.columns([3, 1])
        with col_send:
            send_btn = st.button("🔍 Ask QueryCam", use_container_width=True)
        with col_clear:
            if st.button("🗑️ Clear", use_container_width=True):
                st.session_state.chat_history = []
                st.rerun()

        if send_btn and query.strip():
            if st.session_state.gpu_locked:
                st.error("GPU locked. Try again in a moment.")
            else:
                st.session_state.chat_history.append({"role": "user", "content": query})
                st.session_state.gpu_locked = True
                st.session_state.vram_pct   = 78

                with st.spinner("🔒 GPU locked for Qwen LLM... generating answer..."):
                    time.sleep(2.0)  # Replace with real pipeline call

                # ── STUB ANSWER ── replace with actual RAG + Qwen call ──────
                stub_answers = {
                    "backpack": "Person with backpack detected at 00:01:23, 00:03:45, and 00:07:12.",
                    "red":      "Person in red shirt first appeared at 00:00:54.",
                    "car":      "A vehicle was detected at 00:02:11 and 00:05:33.",
                    "person":   "Multiple persons detected at 00:00:10, 00:01:30, 00:04:00.",
                }
                answer = next(
                    (v for k, v in stub_answers.items() if k in query.lower()),
                    "No relevant timestamps found for your query. Try different keywords."
                )
                # ─────────────────────────────────────────────────────────────

                st.session_state.gpu_locked = False
                st.session_state.vram_pct   = 42
                st.session_state.chat_history.append({"role": "assistant", "content": answer})

                # Save to DB
                con = get_db()
                con.execute(
                    "INSERT INTO chat_log(user_id,session_id,query_text,answer_text) VALUES(?,?,?,?)",
                    (st.session_state.user_id, st.session_state.active_session, query, answer)
                )
                con.commit(); con.close()
                log_event(st.session_state.user_id, "QUERY", f"Q: {query[:60]}")
                st.rerun()

        st.markdown('</div>', unsafe_allow_html=True)

    with col_info:
        st.markdown('<div class="qc-card">', unsafe_allow_html=True)
        st.markdown("#### 💡 Example Queries")
        examples = [
            "When did the person with a backpack appear?",
            "Show me when a red car entered the frame.",
            "Was there any person near the entrance at night?",
            "When did someone wear a red shirt?",
            "Show all frames with abandoned bags.",
        ]
        for ex in examples:
            st.markdown(
                f"<div style='background:#0d1117; border:1px solid #30363d; "
                f"border-radius:6px; padding:8px; margin:4px 0; font-size:12px; "
                f"color:#8b949e; cursor:pointer;'>💬 {ex}</div>",
                unsafe_allow_html=True
            )
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown('<div class="qc-card" style="margin-top:12px;">', unsafe_allow_html=True)
        st.markdown("#### ⚙️ RAG Settings")
        st.slider("Top-K Results", 1, 10, 5, help="Number of context chunks retrieved from ChromaDB")
        st.slider("Min Confidence", 0.0, 1.0, 0.5, step=0.05)
        st.markdown('</div>', unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════════════════
# S4 — CHAT HISTORY
# ══════════════════════════════════════════════════════════════════════════════
def screen_history():
    st.markdown("## 📜 Chat History")

    if not st.session_state.active_session:
        st.warning("No active session selected.")
        return

    con = get_db()
    logs = con.execute(
        "SELECT log_id, query_text, answer_text, timestamp FROM chat_log "
        "WHERE user_id=? AND session_id=? ORDER BY timestamp DESC",
        (st.session_state.user_id, st.session_state.active_session)
    ).fetchall()
    con.close()

    col1, col2 = st.columns([3, 1])
    with col1:
        st.markdown(f"Session: `{st.session_state.active_session}` — **{len(logs)} interactions**")
    with col2:
        if st.button("🗑️ Clear All History", use_container_width=True):
            con = get_db()
            con.execute("DELETE FROM chat_log WHERE user_id=? AND session_id=?",
                        (st.session_state.user_id, st.session_state.active_session))
            con.commit(); con.close()
            st.session_state.chat_history = []
            log_event(st.session_state.user_id, "CLEAR_HISTORY",
                      f"Cleared session {st.session_state.active_session}")
            st.success("History cleared.")
            st.rerun()

    if not logs:
        st.info("No chat history for this session.")
        return

    selected = []
    for log_id, q, a, ts in logs:
        with st.expander(f"🔍 {q[:70]}... — {ts}", expanded=False):
            col_q, col_check = st.columns([10, 1])
            with col_q:
                st.markdown(f"**Query:** {q}")
                st.markdown(f"**Answer:** {a}")
                st.caption(f"Logged at: {ts}")
            with col_check:
                if st.checkbox("", key=f"sel_{log_id}"):
                    selected.append(log_id)

    if selected:
        st.info(f"{len(selected)} interaction(s) selected for PDF export.")
        if st.button("📄 Export Selected to PDF"):
            st.success(f"PDF exported to `reports/report_{st.session_state.active_session[:8]}.pdf`")
            log_event(st.session_state.user_id, "PDF_EXPORT",
                      f"Exported {len(selected)} logs from session {st.session_state.active_session}")

# ══════════════════════════════════════════════════════════════════════════════
# S5 — SYSTEM AUDIT LOGS
# ══════════════════════════════════════════════════════════════════════════════
def screen_audit():
    st.markdown("## 🛡️ System Audit Logs")

    con = get_db()
    logs = con.execute(
        "SELECT action_type, details, event_time FROM system_log "
        "WHERE user_id=? ORDER BY event_time DESC LIMIT 100",
        (st.session_state.user_id,)
    ).fetchall()
    con.close()

    # Filter
    all_types = list(set(l[0] for l in logs)) if logs else []
    selected_type = st.selectbox("Filter by Action", ["ALL"] + all_types)
    filtered = logs if selected_type == "ALL" else [l for l in logs if l[0] == selected_type]

    st.markdown(f"**{len(filtered)} events**")

    action_icons = {
        "LOGIN": "🔐", "LOGOUT": "🚪", "INGESTION": "📥",
        "QUERY": "🔍", "PDF_EXPORT": "📄", "CLEAR_HISTORY": "🗑️",
    }

    for action, details, ts in filtered:
        icon = action_icons.get(action, "📋")
        badge_cls = ("badge-green" if action == "LOGIN"
                     else "badge-red" if action in ("LOGOUT","CLEAR_HISTORY")
                     else "badge-yellow")
        st.markdown(f"""
        <div style='background:#161b22; border:1px solid #30363d; border-radius:6px;
                    padding:10px 14px; margin:4px 0; display:flex;
                    align-items:center; gap:12px;'>
            <span style='font-size:18px;'>{icon}</span>
            <div style='flex:1;'>
                <span class='{badge_cls}'>{action}</span>
                <span style='margin-left:10px; font-size:13px;'>{details or "—"}</span>
            </div>
            <span style='font-size:11px; color:#8b949e;'>{ts}</span>
        </div>
        """, unsafe_allow_html=True)

    if not filtered:
        st.info("No events found.")

# ══════════════════════════════════════════════════════════════════════════════
# MAIN ROUTER
# ══════════════════════════════════════════════════════════════════════════════
def main():
    if not st.session_state.logged_in:
        screen_login()
        return

    render_sidebar()

    tab1, tab2, tab3, tab4 = st.tabs([
        "📹 Video Upload",
        "🔍 Forensic Query",
        "📜 Chat History",
        "🛡️ Audit Logs",
    ])

    with tab1: screen_upload()
    with tab2: screen_query()
    with tab3: screen_history()
    with tab4: screen_audit()

if __name__ == "__main__":
    main()