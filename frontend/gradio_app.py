"""
gradio_app.py  –  AI Chatbot UI  (v5)

ROOT CAUSE OF BOTTOM-PANEL BUG (v4):
  gr.Column inside gr.Blocks stacks vertically by default.
  Putting raw HTML divs next to Gradio components breaks Gradio's
  flexbox layout — the panel ended up below the chat instead of beside it.

SOLUTION (v5):
  The right panel is a FIXED OVERLAY positioned via CSS:
    position: fixed; top: 56px; right: 0; height: calc(100vh - 56px); width: 50%
  It sits on top of the page at z-index 100.
  The chat column gets padding-right: 50% when panel is open so content
  isn't hidden behind the overlay.
  This approach is completely independent of Gradio's layout engine.
"""

import os
import json
import httpx
import gradio as gr
from dotenv import load_dotenv

load_dotenv()

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

TOPBAR_H = "56px"   # keep in sync with CSS #topbar height

# ─────────────────────────────────────────────────────────────────────────────
# File card  (data-* survives Gradio HTML sanitisation; onclick= does NOT)
# ─────────────────────────────────────────────────────────────────────────────

LANG_META = {
    "python":     ("🐍", "#3b82f6"),
    "py":         ("🐍", "#3b82f6"),
    "javascript": ("📜", "#f59e0b"),
    "js":         ("📜", "#f59e0b"),
    "html":       ("🌐", "#10b981"),
    "java":       ("☕", "#ef4444"),
}

def make_file_card_html(file_id: str, filename: str, language: str) -> str:
    icon, color = LANG_META.get(language.lower(), ("📄", "#6b7280"))
    badge = language.upper()
    return (
        f'<div data-fileid="{file_id}" data-filename="{filename}" data-language="{language}" '
        f'style="display:flex;align-items:center;gap:14px;cursor:pointer;'
        f'border:1.5px solid #e5e7eb;border-radius:14px;padding:13px 18px;margin:8px 0;'
        f'background:#ffffff;max-width:100%;width:100%;box-sizing:border-box;'
        f'font-family:system-ui,sans-serif;user-select:none;'
        f'box-shadow:0 1px 3px rgba(0,0,0,.07);transition:all .15s">'
        f'<div style="width:40px;height:40px;border-radius:10px;flex-shrink:0;'
        f'background:{color}18;display:flex;align-items:center;justify-content:center;font-size:20px">'
        f'{icon}</div>'
        f'<div style="flex:1;min-width:0">'
        f'<div style="font-weight:600;font-size:13.5px;color:#111827;'
        f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{filename}</div>'
        f'<div style="font-size:11.5px;color:#6b7280;margin-top:3px;display:flex;align-items:center;gap:5px">'
        f'<span style="width:7px;height:7px;border-radius:50%;background:{color};display:inline-block"></span>'
        f'{badge} · Click to open</div>'
        f'</div>'
        f'<button data-dlid="{file_id}" data-dlname="{filename}" '
        f'style="flex-shrink:0;padding:7px 14px;border-radius:8px;'
        f'border:1px solid #e5e7eb;background:#f9fafb;'
        f'font-size:12px;font-weight:500;color:#374151;cursor:pointer;'
        f'display:flex;align-items:center;gap:5px;'
        f'transition:background .12s,border-color .12s">'
        f'<svg width="13" height="13" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
        f'<polyline points="7 10 12 15 17 10"/>'
        f'<line x1="12" y1="15" x2="12" y2="3"/></svg>'
        f'Download</button>'
        f'</div>'
    )


def format_with_cards(content: str, file_events: list) -> str:
    for f in file_events:
        placeholder = f"[[FILE_ARTIFACT:{f['filename']}]]"
        content = content.replace(
            placeholder,
            make_file_card_html(f["id"], f["filename"], f["language"])
        )
    return content


# ─────────────────────────────────────────────────────────────────────────────
# Streaming chat
# ─────────────────────────────────────────────────────────────────────────────

def chat(user_message, history, session_id):
    if not user_message.strip():
        yield history, session_id, ""
        return

    history = history + [[user_message, ""]]
    yield history, session_id, ""

    accumulated, file_events, new_sid = [], [], session_id

    try:
        with httpx.Client(timeout=120.0) as client:
            with client.stream(
                "POST", f"{BACKEND_URL}/chat",
                json={"prompt": user_message, "session_id": session_id or None},
                headers={"Accept": "text/event-stream"},
            ) as resp:
                for line in resp.iter_lines():
                    if not line.startswith("data: "):
                        continue
                    payload = json.loads(line[6:])

                    if payload["type"] == "text":
                        accumulated.append(payload["chunk"])
                        history[-1][1] = "".join(accumulated)
                        yield history, new_sid, ""

                    elif payload["type"] == "file":
                        file_events.append(payload)

                    elif payload["type"] == "done":
                        new_sid = payload.get("session_id", session_id)

                    elif payload["type"] == "error":
                        history[-1][1] += f"\n\n❌ {payload['message']}"
                        yield history, new_sid, ""
                        return

    except Exception as e:
        history[-1][1] += f"\n\n❌ Connection error: {e}"
        yield history, new_sid, ""
        return

    if file_events:
        full_text = "".join(accumulated)
        try:
            from file_detector_ui import replace_with_placeholders
            full_text = replace_with_placeholders(full_text, file_events)
        except ImportError:
            pass
        history[-1][1] = format_with_cards(full_text, file_events)

    yield history, new_sid, ""


# ─────────────────────────────────────────────────────────────────────────────
# CSS
# ─────────────────────────────────────────────────────────────────────────────

CSS = f"""
/* ── reset ── */
footer {{ display:none!important }}
.gradio-container {{ max-width:100%!important; padding:0!important; margin:0!important; }}
.main {{ padding:0!important; }}
*, *::before, *::after {{ box-sizing:border-box; }}

/* ── app shell ── */
#app-root {{
    display: flex;
    flex-direction: column;
    height: 100vh;
    overflow: hidden;
    font-family: system-ui, -apple-system, sans-serif;
    background: #f5f6fa;
}}

/* ── topbar ── */
#topbar {{
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 0 24px;
    height: {TOPBAR_H};
    min-height: {TOPBAR_H};
    background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%);
    flex-shrink: 0;
    box-shadow: 0 2px 8px rgba(79,70,229,.35);
    position: relative;
    z-index: 200;   /* above the panel */
}}
#topbar-avatar {{
    width:34px; height:34px;
    background:rgba(255,255,255,.2); border-radius:10px;
    display:flex; align-items:center; justify-content:center; font-size:18px;
}}
#topbar-title  {{ font-weight:700; font-size:16px; color:#fff; }}
#topbar-sub    {{ font-size:12px; color:rgba(255,255,255,.65); margin-left:4px; }}
#topbar-spacer {{ flex:1; }}
#topbar-status {{
    display:flex; align-items:center; gap:6px;
    font-size:12px; color:rgba(255,255,255,.8);
}}
#status-dot {{
    width:8px; height:8px; border-radius:50%;
    background:#4ade80; box-shadow:0 0 6px #4ade80;
}}

/* ── chat column — fills everything below topbar ── */
#chat-col {{
    display: flex;
    flex-direction: column;
    flex: 1;
    min-height: 0;
    overflow: hidden;
    background: #fff;
    /* When panel is open JS adds padding-right:50% so chat content
       isn't hidden behind the fixed overlay panel */
    transition: padding-right .28s cubic-bezier(.4,0,.2,1);
}}

/* chatbot messages area — scrollable */
#main-chatbot {{
    flex: 1 !important;
    min-height: 0 !important;
    overflow: hidden !important;
}}
/* Gradio wraps chatbot in .wrap > .overflow-y-auto */
#main-chatbot .wrap {{
    height: 100% !important;
    max-height: 100% !important;
}}
#main-chatbot .overflow-y-auto {{
    height: 100% !important;
    max-height: 100% !important;
    overflow-y: auto !important;
}}

/* ── input bar ── */
#input-bar {{
    display: flex;
    align-items: flex-end;
    gap: 8px;
    padding: 10px 16px 12px;
    border-top: 1px solid #e5e7eb;
    background: #fff;
    flex-shrink: 0;
}}
#msg-input textarea {{
    border-radius: 12px !important;
    font-size: 14px !important;
    resize: none !important;
    max-height: 130px !important;
    border: 1.5px solid #e5e7eb !important;
    transition: border-color .15s !important;
}}
#msg-input textarea:focus {{
    border-color: #4f46e5 !important;
    box-shadow: 0 0 0 3px rgba(79,70,229,.1) !important;
}}
#send-btn {{
    min-width: 80px !important; height: 44px !important;
    border-radius: 12px !important;
    background: linear-gradient(135deg,#4f46e5,#7c3aed) !important;
    border: none !important; font-weight: 600 !important;
}}
#btn-row {{
    padding: 4px 16px 10px;
    display: flex; gap: 8px;
    background: #fff; flex-shrink: 0;
}}
#clear-btn, #new-btn {{
    font-size:12px!important; padding:4px 12px!important;
    border-radius:8px!important; color:#6b7280!important;
}}

/* ═══════════════════════════════════════════════════════════════════════════
   RIGHT PANEL — fixed overlay, top-right, below topbar
   Starts off-screen (right: -50%), slides in when .open is added.
   ═══════════════════════════════════════════════════════════════════════════ */
#right-panel {{
    position: fixed;
    top: {TOPBAR_H};
    right: 0;
    width: 50%;
    height: calc(100vh - {TOPBAR_H});
    z-index: 150;

    display: flex;
    flex-direction: column;
    overflow: hidden;

    background: #1e1e2e;
    border-left: 1px solid #2d2d44;
    box-shadow: -4px 0 24px rgba(0,0,0,.25);

    /* hidden: slide out to the right */
    transform: translateX(100%);
    transition: transform .28s cubic-bezier(.4,0,.2,1);
}}
#right-panel.open {{
    transform: translateX(0) !important;
}}

/* ── panel header ── */
#panel-header {{
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 0 16px;
    height: 50px;
    min-height: 50px;
    border-bottom: 1px solid #2d2d44;
    background: #13131f;
    flex-shrink: 0;
}}
#panel-file-icon {{ font-size:18px; flex-shrink:0; }}
#panel-fname {{
    font-size:13.5px; font-weight:600; color:#e2e8f0;
    flex:1; min-width:0; overflow:hidden;
    text-overflow:ellipsis; white-space:nowrap;
}}
#panel-lang-badge {{
    font-size:10px; font-weight:600;
    padding:2px 8px; border-radius:20px;
    background:#2d2d44; color:#a5b4fc;
    letter-spacing:.04em; flex-shrink:0;
}}
.pb {{
    display:inline-flex; align-items:center; gap:5px;
    padding:5px 11px; border-radius:8px;
    border:1px solid #3d3d5c; background:#2d2d44;
    font-size:12px; font-weight:500; color:#c4c4d4;
    cursor:pointer; white-space:nowrap; flex-shrink:0;
    transition:background .12s, border-color .12s;
}}
.pb:hover {{ background:#3d3d5c; border-color:#6366f1; color:#e0e0f0; }}
.pb-x {{
    padding:5px 9px; font-size:16px;
    border:1px solid #3d3d5c; background:transparent;
    color:#6b7280; cursor:pointer; border-radius:8px;
    flex-shrink:0; transition:background .12s;
}}
.pb-x:hover {{ background:#3d3d5c; color:#e0e0f0; }}

/* ── code area — fills all height, scrolls ── */
#panel-code-area {{
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    overflow-x: auto;
    background: #1e1e2e;
}}
#panel-code-area pre {{
    margin: 0;
    padding: 22px 26px;
    font-size: 13.5px;
    line-height: 1.75;
    font-family: 'JetBrains Mono','Fira Code','Cascadia Code',
                 'Consolas','Courier New',monospace;
    color: #cdd6f4;
    white-space: pre;
    tab-size: 4;
}}

/* ── toast ── */
#pnl-toast {{
    position:fixed; bottom:24px; left:50%;
    transform:translateX(-50%) translateY(8px);
    background:#1e1b4b; color:#e0e7ff;
    padding:8px 20px; border-radius:10px;
    font-size:13px; font-weight:500;
    opacity:0; pointer-events:none;
    transition:opacity .2s, transform .2s;
    z-index:9999; border:1px solid #4338ca;
}}
#pnl-toast.show {{ opacity:1; transform:translateX(-50%) translateY(0); }}

/* ── file card hover ── */
[data-fileid]:hover {{
    background:#f0f0ff!important;
    border-color:#818cf8!important;
    box-shadow:0 4px 12px rgba(99,102,241,.15)!important;
    transform:translateY(-1px);
}}

/* ── chatbot bubble tweaks ── */
#main-chatbot .message.user > div {{
    background: linear-gradient(135deg,#4f46e5,#7c3aed)!important;
    color:#fff!important;
    border-radius:18px 18px 4px 18px!important;
}}
#main-chatbot .message.bot > div {{
    background:#f8f9ff!important;
    border:1px solid #e8e8f5!important;
    border-radius:18px 18px 18px 4px!important;
}}
"""


# ─────────────────────────────────────────────────────────────────────────────
# JavaScript
# ─────────────────────────────────────────────────────────────────────────────

JS_INIT = f"""
() => {{
  const BACKEND   = "{BACKEND_URL}";
  const PANEL_W   = "50%";    // matches CSS width of #right-panel

  let _fid = null, _fname = null, _fcode = "";

  const $  = id  => document.getElementById(id);
  const qs = sel => document.querySelector(sel);

  /* ── helpers ── */
  function setPre(code) {{
    const pre = qs('#panel-code-area pre');
    if (pre) pre.textContent = code;
  }}

  function toast(msg) {{
    const t = $('pnl-toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(t._tid);
    t._tid = setTimeout(() => t.classList.remove('show'), 2500);
  }}

  function langIcon(lang) {{
    return {{python:'🐍',py:'🐍',javascript:'📜',js:'📜',html:'🌐',java:'☕'}}[lang] || '📄';
  }}

  /* ── open panel ── */
  window.openFilePanel = async function(fileId, filename, language) {{
    _fid = fileId; _fname = filename;

    // Update header
    const fi = $('panel-file-icon');
    const fn = $('panel-fname');
    const lb = $('panel-lang-badge');
    if (fi) fi.textContent = langIcon(language);
    if (fn) fn.textContent = filename;
    if (lb) lb.textContent = language.toUpperCase();

    // Slide panel in
    $('right-panel').classList.add('open');

    // Push chat content left so it's not hidden under the panel
    const col = $('chat-col');
    if (col) col.style.paddingRight = PANEL_W;

    // Loading indicator
    setPre('// Loading ' + filename + ' …');

    try {{
      const res  = await fetch(BACKEND + '/file/' + fileId);
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      _fcode = data.content || '';
      setPre(_fcode);
      // Scroll to top of code
      const area = $('panel-code-area');
      if (area) area.scrollTop = 0;
    }} catch(err) {{
      setPre('// Error loading file:\\n// ' + err.message);
    }}
  }};

  /* ── close panel ── */
  window.closePanel = function() {{
    $('right-panel').classList.remove('open');

    // Restore full-width chat
    const col = $('chat-col');
    if (col) col.style.paddingRight = '0';

    _fid = null; _fname = null; _fcode = '';
    const fn = $('panel-fname'); if (fn) fn.textContent = '';
    const lb = $('panel-lang-badge'); if (lb) lb.textContent = '';
    setPre('');
  }};

  /* ── copy ── */
  window.copyCode = function() {{
    const text = _fcode || qs('#panel-code-area pre')?.textContent || '';
    if (!text.trim()) {{ toast('Nothing to copy'); return; }}
    navigator.clipboard.writeText(text)
      .then(()  => toast('✓ Copied to clipboard!'))
      .catch(() => toast('Copy failed'));
  }};

    /* ── download helper ── */
  function _doDownload(fid, fname) {{
    const a = document.createElement('a');
    a.href = BACKEND + '/file/' + fid + '/download';
    a.download = fname || 'file';
    document.body.appendChild(a); a.click();
    document.body.removeChild(a);
    toast('↓ Downloading ' + (fname || 'file'));
  }}

  /* ── download from panel button ── */
  window.downloadFile = function() {{
    if (!_fid) {{ toast('No file loaded'); return; }}
    _doDownload(_fid, _fname);
  }};

  /* ── delegated click: file cards + download buttons ──
     useCapture=true fires before Gradio's own handlers.   */
  document.addEventListener('click', function(e) {{
    // Download button inside card — check first (it's a child of the card)
    const dlBtn = e.target.closest('button[data-dlid]');
    if (dlBtn) {{
      e.stopPropagation();
      _doDownload(dlBtn.dataset.dlid, dlBtn.dataset.dlname);
      return;
    }}
    // Anywhere else on the card → open panel
    const card = e.target.closest('[data-fileid]');
    if (card) {{
      e.stopPropagation();
      window.openFilePanel(card.dataset.fileid, card.dataset.filename, card.dataset.language);
    }}
  }}, true);

  /* ── fix chatbot scroll ──
     Gradio injects a fixed height inline on the chatbot wrapper.
     Override it so the flex layout drives the height instead.     */
  function fixChatScroll() {{
    const bot = $('main-chatbot');
    if (!bot) return;
    bot.style.removeProperty('height');
    bot.style.flex    = '1';
    bot.style.minHeight = '0';
    bot.style.overflow  = 'hidden';

    // Gradio's inner scroll container
    const inner = bot.querySelector('.overflow-y-auto')
                || bot.querySelector('[class*="scroll"]');
    if (inner) {{
      inner.style.height    = '100%';
      inner.style.maxHeight = '100%';
      inner.style.overflowY = 'auto';
    }}
  }}

  fixChatScroll();
  setTimeout(fixChatScroll, 300);
  setTimeout(fixChatScroll, 1200);

  // Re-apply after every new message (Gradio may reset the style)
  const chatEl = $('main-chatbot');
  if (chatEl) {{
    new MutationObserver(fixChatScroll)
      .observe(chatEl, {{ childList:true, subtree:true }});
  }}

  console.log('✅ AI Chatbot v5 ready — backend:', BACKEND);
}}
"""


# ─────────────────────────────────────────────────────────────────────────────
# Build UI
# ─────────────────────────────────────────────────────────────────────────────

PANEL_HTML = """
<div id="right-panel">
  <div id="panel-header">
    <span id="panel-file-icon">📄</span>
    <span id="panel-fname">No file selected</span>
    <span id="panel-lang-badge"></span>

    <button class="pb" onclick="copyCode()" title="Copy code">
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none"
           stroke="currentColor" stroke-width="2.2"
           stroke-linecap="round" stroke-linejoin="round">
        <rect x="9" y="9" width="13" height="13" rx="2"/>
        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>
      </svg>Copy
    </button>

    <button class="pb" onclick="downloadFile()" title="Download file">
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none"
           stroke="currentColor" stroke-width="2.2"
           stroke-linecap="round" stroke-linejoin="round">
        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
        <polyline points="7 10 12 15 17 10"/>
        <line x1="12" y1="15" x2="12" y2="3"/>
      </svg>Download
    </button>

    <button class="pb-x" onclick="closePanel()" title="Close">✕</button>
  </div>

  <div id="panel-code-area"><pre></pre></div>
</div>
"""


def build_ui():
    with gr.Blocks(
        title="AI Coding Assistant",
        css=CSS,
        theme=gr.themes.Soft(primary_hue="indigo", neutral_hue="slate"),
        js=JS_INIT,
    ) as demo:

        gr.HTML('<div id="pnl-toast"></div>')

        # The panel is injected at body level — completely outside Gradio's
        # column/row layout so it can be position:fixed without interference
        gr.HTML(PANEL_HTML)

        with gr.Column(elem_id="app-root"):

            # ── topbar ───────────────────────────────────────────────
            gr.HTML("""
            <div id="topbar">
              <div id="topbar-avatar">🤖</div>
              <span id="topbar-title">AI Coding Assistant</span>
              <span id="topbar-sub">· Groq LLaMA 3.3 70B</span>
              <div id="topbar-spacer"></div>
              <div id="topbar-status">
                <div id="status-dot"></div>Online
              </div>
            </div>
            """)

            # ── chat column (only Gradio component here) ─────────────
            with gr.Column(elem_id="chat-col"):

                chatbot = gr.Chatbot(
                    elem_id="main-chatbot",
                    show_label=False,
                    bubble_full_width=False,
                    render_markdown=True,
                    height=520,
                    sanitize_html=False,
                )

                with gr.Row(elem_id="input-bar"):
                    msg_input = gr.Textbox(
                        placeholder="Ask me to write Python, JavaScript, HTML, or Java…",
                        show_label=False,
                        lines=1, max_lines=5,
                        elem_id="msg-input",
                        container=False,
                        scale=5,
                    )
                    send_btn = gr.Button(
                        "Send ➤", variant="primary",
                        elem_id="send-btn", scale=1,
                    )

                with gr.Row(elem_id="btn-row"):
                    clear_btn = gr.Button("🗑 Clear",       size="sm",
                                          elem_id="clear-btn", variant="secondary")
                    new_btn   = gr.Button("＋ New session", size="sm",
                                          elem_id="new-btn",   variant="secondary")

        # ── state ────────────────────────────────────────────────────
        session_id_state = gr.State("")

        # ── events ───────────────────────────────────────────────────

        def submit(user_msg, history, sid):
            yield from chat(user_msg, history or [], sid)

        send_btn.click(
            fn=submit,
            inputs=[msg_input, chatbot, session_id_state],
            outputs=[chatbot, session_id_state, msg_input],
        )
        msg_input.submit(
            fn=submit,
            inputs=[msg_input, chatbot, session_id_state],
            outputs=[chatbot, session_id_state, msg_input],
        )

        def clear_chat():
            return [], ""

        clear_btn.click(fn=clear_chat, outputs=[chatbot, session_id_state])
        new_btn.click(fn=clear_chat,   outputs=[chatbot, session_id_state])

    return demo


if __name__ == "__main__":
    port = int(os.getenv("GRADIO_PORT", 7860))
    demo = build_ui()
    demo.launch(server_port=port, share=False, show_error=True)