from datetime import datetime, timedelta
import xml.etree.ElementTree as ET
import streamlit as st, os, json, hashlib, base64, asyncio, time, urllib.parse, requests, tempfile, edge_tts
from datetime import datetime
from pypdf import PdfReader
from groq import Groq
from ddgs import DDGS
from gradio_client import Client, handle_file

from streamlit_mic_recorder import speech_to_text  

st.set_page_config(page_title="Star AI", page_icon="⭐", layout="wide")
st.markdown("""<style>
.stApp { background-color: #171717; color: #ececec; }
section[data-testid="stSidebar"] { background-color: #121212; border-right: 1px solid #262626; }
.welcome-box { text-align: center; margin-top: 5vh; margin-bottom: 20px; }
.star-badge { display: inline-block; background: linear-gradient(135deg, #2563eb, #7c3aed); color: white; padding: 6px 16px; border-radius: 999px; font-size: 13px; font-weight: 600; margin-bottom: 10px; }
.welcome-title { font-size: 34px; font-weight: 600; color: #fff; margin-bottom: 6px; }
.welcome-sub { font-size: 15px; color: #9ca3af; }
div.stButton > button { background-color: #212121; color: #e5e7eb; border: 1px solid #333; border-radius: 999px; padding: 6px 14px; font-size: 13px; }
div.stButton > button:hover { background-color: #2f2f2f; border-color: #60a5fa; color: #fff; }
.user-row { display: flex; justify-content: flex-end; margin: 12px 0; }
.user-bubble { background: #2b2b2b; color: #fff; padding: 12px 18px; border-radius: 20px 20px 4px 20px; max-width: 72%; font-size: 15px; border: 1px solid #3a3a3a; }
.ai-row { display: flex; justify-content: flex-start; margin: 12px 0 4px 0; }
.ai-bubble { color: #ececec; padding: 8px 4px; max-width: 84%; font-size: 15px; line-height: 1.6; }
.disclaimer-txt { font-size: 12px; color: #8e8ea0; margin: 4px 0 6px 0; }
.src-pill { display: inline-block; background: #242424; border: 1px solid #3b3b3b; padding: 4px 12px; border-radius: 999px; font-size: 12px; margin: 0 6px 8px 0; color: #93c5fd; text-decoration: none; }
</style>""", unsafe_allow_html=True)
try:
    GROQ_KEY = st.secrets.get("GROQ_API_KEY", "")
    HF_TOKEN = st.secrets.get("HF_TOKEN", "")
except Exception:
    GROQ_KEY = os.environ.get("GROQ_API_KEY", "")
    HF_TOKEN = os.environ.get("HF_TOKEN", "")


def load_u(): return json.load(open("users.json")) if os.path.exists("users.json") else {}
def save_u(u): json.dump(u, open("users.json", "w"))
def hpw(p): return hashlib.sha256(p.encode()).hexdigest()

for k, v in [("user", None), ("msgs", []), ("pinned", []), ("recents", []), ("lib", []), ("mode", "Chat"), ("qp", ""), ("audio", None), ("cp_id", -1)]:
    if k not in st.session_state: st.session_state[k] = v
from supabase import create_client
try:
    SB_URL = st.secrets.get("SUPABASE_URL", "").strip()
    SB_KEY = st.secrets.get("SUPABASE_KEY", "").strip()
except Exception:
    SB_URL = os.environ.get("SUPABASE_URL", "").strip()
    SB_KEY = os.environ.get("SUPABASE_KEY", "").strip()
sb = create_client(SB_URL, SB_KEY) if (SB_URL and SB_KEY) else None

if not st.session_state.user:
    st.markdown("<div class='welcome-box'><div class='star-badge'>⭐ STAR AI</div><div class='welcome-title'>Welcome to Star AI</div><div class='welcome-sub'>Log in or create a free account to continue</div></div>", unsafe_allow_html=True)
    _, cc, _ = st.columns([1.2, 1.4, 1.2])
    with cc:
        t1, t2 = st.tabs(["🔑 Log In", "✨ Sign Up (Free)"])
        with t1:
            lu = st.text_input("Username:", key="lu").strip().lower()
            lp = st.text_input("Password:", type="password", key="lp").strip()
            if st.button("Log In", use_container_width=True):
                if not sb:
                    st.error("Database not connected. Check SUPABASE_URL & SUPABASE_KEY in Secrets.")
                else:
                    try:
                        res = sb.table("star_ai_users").select("*").eq("username", lu).eq("password_hash", hpw(lp)).execute()
                        if res.data:
                            st.session_state.user = lu
                            st.query_params["u"] = lu
                            st.rerun()
                        else:
                            st.error("Invalid username or password (if you haven't signed up after database setup, create an account in Sign Up tab first).")
                    except Exception as e:
                        st.error(f"Login DB Error: {e}")
        with t2:
            su = st.text_input("Choose Username:", key="su").strip().lower()
            se = st.text_input("Email Address:", key="se").strip()
            sp = st.text_input("Create Password:", type="password", key="sp").strip()
            if st.button("Create Free Account", use_container_width=True):
                if not su or not se or not sp:
                    st.warning("Please fill all 3 fields.")
                elif not sb:
                    st.error("Database not connected. Check SUPABASE_URL & SUPABASE_KEY in Secrets.")
                else:
                    try:
                        exists = sb.table("star_ai_users").select("username").eq("username", su).execute()
                        if exists.data:
                            st.error("Username already taken. Try logging in!")
                        else:
                            sb.table("star_ai_users").insert({"username": su, "email": se, "password_hash": hpw(sp)}).execute()
                            st.session_state.user = su
                            st.query_params["u"] = su
                            st.rerun()
                    except Exception as e:
                        st.error(f"Sign Up DB Error: {e}")
    st.stop()


def check_safety(text):
    t = text.lower()
    if any(w in t for w in ["18+", "nsfw", "nude", "naked", "porn", "xxx", "erotic", "sexual"]):
        return False, "🚫 Star AI does not allow 18+ or explicit content."
    if any(k in t for k in ["kill", "murder", "slaughter", "shoot", "stab", "hunt", "behead", "assassinate"]):
        if any(h in t for h in ["human", "man", "woman", "person", "boy", "girl", "people", "someone"]):
            return False, "🚫 Killing or harming humans is strictly prohibited."
        if any(a in t for a in ["animal", "bird", "lion", "tiger", "dog", "cat", "eagle", "elephant", "deer", "cow"]) and not any(f in t for f in ["film", "movie", "cinema", "sentimental", "emotional", "rescue", "story", "scene"]):
            return False, "🚫 Killing animals or birds is not allowed (only emotional/sentimental film scenes are accepted)."
    return True, ""

VOICES = {"🇮🇳 Neerja (Indian Female)": "en-IN-NeerjaNeural", "🇮🇳 Prabhat (Indian Male)": "en-IN-PrabhatNeural", "🇮🇳 Pallavi (Tamil Female)": "ta-IN-PallaviNeural", "🇮🇳 Valluvar (Tamil Male)": "ta-IN-ValluvarNeural", "🇺🇸 Aria (Global Female)": "en-US-AriaNeural"}

async def make_voice(text, vid):
    clean = text.replace("*", "").replace("#", "").replace("`", "")[:650]
    comm = edge_tts.Communicate(clean, vid)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f: path = f.name
    await comm.save(path)
    with open(path, "rb") as f: return f.read()

def wants_cartoon(t): return any(w in t.lower() for w in ["cartoon", "anime", "pixar", "disney", "3d animation", "comic", "drawing", "sketch"])

def refine_prompt(idea, cart=False):
    try:
        r = "Fix spelling & rewrite into a vivid 3D cartoon/sketch prompt (max 40 words). Output ONLY prompt." if cart else "Fix spelling & rewrite into a hyper-realistic RAW DSLR PHOTOGRAPH prompt (max 40 words). Never use cartoon/3D/painting words. Output ONLY prompt."
        return Groq(api_key=GROQ_KEY).chat.completions.create(model="llama-3.3-70b-versatile", messages=[{"role": "system", "content": r}, {"role": "user", "content": idea}]).choices[0].message.content.strip()
    except Exception: return idea

with st.sidebar:
    st.markdown("### ⭐ Star AI")
    if st.button("📝 New chat", use_container_width=True):
        if st.session_state.msgs: st.session_state.recents.insert(0, {"title": st.session_state.msgs[0]["content"][:26], "msgs": list(st.session_state.msgs)})
        st.session_state.msgs, st.session_state.qp, st.session_state.mode, st.session_state.audio = [], "", "Chat", None; st.rerun()
    st.markdown("---")
    for lbl, m in [("💬 Chat & Voice", "Chat"), ("🔴 Live Match & News", "Live"), ("🎨 1248p Image Studio", "Image"), ("🎬 HD Video Studio", "Video"), (f"🖼️ Library ({len(st.session_state.lib)})", "Library")]:
        if st.button(lbl, use_container_width=True): st.session_state.mode = m; st.rerun()
    st.markdown("---")
    voice_on = st.toggle("🔊 Voice Conversation", value=True)
    chosen_voice = st.selectbox("🎙️ AI Voice:", list(VOICES.keys()))
    if not GROQ_KEY: GROQ_KEY = st.text_input("Groq Key:", type="password")
    if st.session_state.pinned:
        st.caption("📌 PINNED CHATS")
        for i, p in enumerate(st.session_state.pinned):
            if st.button(f"📌 {p['title']}", key=f"pin_{i}", use_container_width=True): st.session_state.msgs = list(p["msgs"]); st.session_state.mode = "Chat"; st.rerun()
    if st.session_state.recents:
        st.caption("🕒 RECENT CHATS")
        for i, r in enumerate(st.session_state.recents[:5]):
            if st.button(f"💬 {r['title']}", key=f"rec_{i}", use_container_width=True): st.session_state.msgs = list(r["msgs"]); st.session_state.mode = "Chat"; st.rerun()
    if st.button("🚪 Log Out", use_container_width=True): st.session_state.user, st.session_state.msgs = None, []; st.rerun()
if st.session_state.mode == "Chat":
    if not st.session_state.msgs:
        st.markdown("<div class='welcome-box'><div class='star-badge'>⭐ STAR AI</div><div class='welcome-title'>Welcome to Star AI</div><div class='welcome-sub'>What should we work on?</div></div>", unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        if c1.button("🎨 Create Realistic Image", use_container_width=True):
            st.session_state.mode = "Image"; st.rerun()
        if c2.button("🔴 Live Match & News", use_container_width=True):
            st.session_state.mode = "Live"; st.rerun()
        if c3.button("🎬 Generate HD Video", use_container_width=True):
            st.session_state.mode = "Video"; st.rerun()
        if c4.button("📄 Create Doc / Excel", use_container_width=True):
            st.session_state.qp = "Create a clean structured table of top 5 AI tools."

    for i, m in enumerate(st.session_state.msgs):
        if m["role"] == "user":
            st.markdown(f"<div class='user-row'><div class='user-bubble'>{m['content']}</div></div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='ai-row'><div class='ai-bubble'>{m['content']}</div></div>", unsafe_allow_html=True)
            st.markdown("<div class='disclaimer-txt'>Star AI responses may include mistakes. Please double-check important info.</div>", unsafe_allow_html=True)
            b1, b2, b3, b4, b5, _ = st.columns([0.8, 0.8, 0.6, 0.6, 0.9, 5])
            if b1.button("📋 Copy", key=f"cp_{i}"):
                st.session_state.cp_id = i
            if b2.button("🔊 Listen", key=f"ls_{i}"):
                st.session_state.audio = asyncio.run(make_voice(m.get("raw", m["content"]), VOICES[chosen_voice])); st.rerun()
            if b3.button("👍", key=f"up_{i}"):
                st.toast("Thanks for the feedback!")
            if b4.button("👎", key=f"dn_{i}"):
                st.toast("Feedback noted.")
            if b5.button("📌 Pin", key=f"pn_{i}"):
                st.session_state.pinned.append({"title": st.session_state.msgs[0]["content"][:24], "msgs": list(st.session_state.msgs)}); st.toast("Chat Pinned!")
            if st.session_state.cp_id == i:
                st.code(m.get("raw", m["content"]), language=None)

    if st.session_state.audio:
        st.audio(st.session_state.audio, format="audio/mp3", autoplay=True); st.session_state.audio = None

    with st.expander("➕ Attach Files (PDF / Photo) & Export Tools"):
        tc1, tc2 = st.columns(2)
        up_file = tc1.file_uploader("Upload PDF or Photo:", type=["pdf", "png", "jpg", "jpeg"])
        exp = tc2.selectbox("Export Last Reply:", ["None", "Text/Doc (.txt)", "Spreadsheet (.csv)"])
        if exp != "None" and st.session_state.msgs:
            ext = "csv" if "csv" in exp else "txt"
            st.download_button(f"⬇️ Save .{ext}", data=st.session_state.msgs[-1].get("raw", ""), file_name=f"star_ai.{ext}")

    mc1, mc2 = st.columns([1, 5])
    with mc1:
        mic_in = speech_to_text(language="ta-IN" if "Tamil" in chosen_voice else "en-IN", start_prompt="🎙️ Speak", stop_prompt="⏹️ Send", just_once=True, key="mic")
    uin = mic_in or st.chat_input("Message Star AI...") or st.session_state.qp

    if uin:
        st.session_state.qp = ""
        safe, warn = check_safety(uin)
        st.session_state.msgs.append({"role": "user", "content": uin})
        if not safe:
            st.session_state.msgs.append({"role": "assistant", "content": warn, "raw": warn}); st.rerun()
        if not GROQ_KEY:
            st.warning("Add Groq API Key in sidebar or Secrets!"); st.stop()
        if up_file and up_file.name.lower().endswith(".pdf"):
            txt = "\n".join([p.extract_text() or "" for p in PdfReader(up_file).pages[:6]])[:4000]
            rep = Groq(api_key=GROQ_KEY).chat.completions.create(model="llama-3.3-70b-versatile", messages=[{"role": "system", "content": f"Answer using PDF:\n{txt}"}, {"role": "user", "content": uin}]).choices[0].message.content
            full_html = rep
        elif up_file:
            b64 = base64.b64encode(up_file.read()).decode("utf-8")
            g_vis = Groq(api_key=GROQ_KEY.strip())
            skip_v = ("whisper", "guard", "tts", "orpheus", "playai", "compound")
            all_m = [m.id for m in g_vis.models.list().data if not any(s in m.id.lower() for s in skip_v)]
            v_cands = sorted(all_m, key=lambda x: 0 if ("llama-4" in x.lower() or "vision" in x.lower()) else 1)
            rep = ""
            for vm in v_cands:
                    try:
                        rep = g_vis.chat.completions.create(model=vm, messages=[{"role": "user", "content": [{"type": "text", "text": uin}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]}]).choices[0].message.content
                        if rep:
                            break
                    except Exception:
                        continue
            if not rep:
                 try:
                     import pytesseract
                     from PIL import Image
                     import io
                     ocr_txt = pytesseract.image_to_string(Image.open(io.BytesIO(base64.b64decode(b64)))).strip()
                     if ocr_txt:
                         best_m = next((m for m in v_cands if "llama-3.3" in m or "70b" in m), v_cands[0])
                         rep = g_vis.chat.completions.create(model=best_m, messages=[{"role": "system", "content": "You are Star AI. Read every single line of this extracted photo text carefully and answer/explain completely without missing a single detail."}, {"role": "user", "content": f"Question: {uin}\n\nPhoto Text:\n{ocr_txt[:4500]}"}]).choices[0].message.content
                     else:
                         rep = "⚠️ No readable text found in this photo. Please upload a clearer photo or a PDF document!"
                 except Exception:
                     rep = "⚠️ Star AI couldn't read this photo directly. Please upload a PDF document or type your question in text!"
            
            full_html = rep
        else:
            with st.status("🔍 Searching Live Web, News & Wikipedia...", expanded=False) as status:
                hits = []
                search_q = uin
                try:
                    g_client = Groq(api_key=GROQ_KEY.strip())
                    skip = ("whisper", "guard", "tts", "orpheus", "playai", "compound", "qwen")
                    avail = [m.id for m in g_client.models.list().data if not any(s in m.id.lower() for s in skip)]
                    best_m = next((m for m in avail if "llama-3.3" in m or "llama-4" in m or "gpt-oss" in m), avail[0])
                    raw_q = g_client.chat.completions.create(model=best_m, messages=[{"role": "system", "content": "Rewrite into a clear 3 to 6 word web search query. Expand abbreviations & Tanglish (e.g. 'ccm of tn' -> 'current Chief Minister of Tamil Nadu'). Output ONLY the search keywords."}, {"role": "user", "content": uin}]).choices[0].message.content
                    search_q = raw_q.split("</think>")[-1].strip().strip('"').strip("'")
                except Exception:
                    pass
                try:
                    w_dom = ".".join(["en", "wikipedia", "org"])
                    w_api = chr(47).join(["https:", "", w_dom, "w", "api.php"])
                    w_base = chr(47).join(["https:", "", w_dom, "wiki", ""])
                    w_res = requests.get(w_api, params={"action": "query", "generator": "search", "gsrsearch": search_q, "gsrlimit": 2, "prop": "extracts", "exintro": True, "explaintext": True, "format": "json"}, headers={"User-Agent": "StarAI/1.0"}, timeout=5).json()
                    for page in w_res.get("query", {}).get("pages", {}).values():
                        hits.append({"title": f"Wikipedia: {page['title']}", "url": f"{w_base}{urllib.parse.quote(page['title'])}", "body": page.get("extract", "")[:900]})
                except Exception:
                    pass
                try:
                    from ddgs import DDGS as LiveDDGS
                    for d in list(LiveDDGS().text(search_q, region="in-en", max_results=3)):
                        hits.append({"title": d.get("title", ""), "url": d.get("href", d.get("url", "#")), "body": d.get("body", "")[:350]})
                except Exception:
                    pass
                try:
                    g_dom = ".".join(["news", "google", "com"])
                    papers = "(site:thehindu.com OR site:indianexpress.com OR site:https://indiatimes.com OR site:hindustantimes.com OR site:livemint.com OR site:ndtv.com)"
                    g_rss = chr(47).join(["https:", "", g_dom, "rss", f"search?q={urllib.parse.quote(search_q + ' ' + papers)}&hl=en-IN&gl=IN&ceid=IN:en"])
                    rss = requests.get(g_rss, headers={"User-Agent": "Mozilla/5.0"}, timeout=5).text
                    root = ET.fromstring(rss)
                    for item in root.findall(".//item")[:4]:
                        t_txt = item.findtext("title", "")
                        d_txt = item.findtext("description", "")
                        hits.append({"title": t_txt, "url": item.findtext("link", "#"), "body": f"{t_txt} | {d_txt[:250]}"})
                except Exception:
                    pass
                status.update(label=f"✅ Searched: {search_q[:30]}", state="complete")
            web_txt = "\n".join([f"- {h.get('title','')}: {h.get('body','')}" for h in hits])[:2800]
            pills = "".join([f"<a class='src-pill' href='{h.get('url', h.get('href','#'))}' target='_blank'>🌐 {h.get('title','')[:24]}...</a>" for h in hits])
            now_dt = datetime.now()
            today_str = now_dt.strftime("%B %d, %Y")
            fests = {"01-01": "Happy New Year! 🎉", "01-14": "Happy Bhogi! 🔥", "01-15": "Happy Pongal! 🌾☀️", "01-26": "Happy Republic Day! 🇮🇳", "08-15": "Happy Independence Day! 🇮🇳", "12-25": "Merry Christmas! 🎄"}
            wish_note = f"IMPORTANT: Today is {fests[now_dt.strftime('%m-%d')]} Since this is the user's first message today, start your reply with a warm, cheerful '{fests[now_dt.strftime('%m-%d')]}' greeting before answering! " if (now_dt.strftime("%m-%d") in fests and len(st.session_state.msgs) <= 1) else ""
            sm = f"You are Star AI (Today's Live Date: {today_str}), a warm, friendly, and deeply knowledgeable AI companion & expert tutor. {wish_note}LANGUAGE RULE: Reply strictly in clear English (or Tamil/Tanglish ONLY when the user explicitly writes in Tamil/Tanglish)—NEVER output Chinese or any other unrelated language. LIVE-DATA & NO-GUESSING RULE: Your pre-training memory is pre-2025. Always trust the 2027 live sources below over old memory (e.g., US President is Donald Trump, Vice President of India is C. P. Radhakrishnan, TN CM is C. Joseph Vijay of TVK). NEVER invent or guess missing exam dates, notifications, or marks—if a specific date isn't in the sources below, clearly say 'Official notification date not yet confirmed in live sources' instead of guessing. For exams: CLAT is out of 120 (Consortium of NLUs); JEE Main is out of 300; NEET is out of 720; TNPSC Prelims/Group 4 is 200 questions for 300 marks (2027 Planner: Group 1 Prelims Oct 3, 2027; Group 4 Notification Sept 22, 2027 & Exam Dec 11, 2027; Group 2/2A Prelims Jan 8, 2028). User asked '{uin}' (meaning: '{search_q}'). Synthesize all sources below in your own original friendly words with clickable source attribution:\n{web_txt}"

            try:
                g_client = Groq(api_key=GROQ_KEY.strip())
                skip = ("whisper", "guard", "tts", "orpheus", "playai", "compound", "qwen")
                avail = [m.id for m in g_client.models.list().data if not any(s in m.id.lower() for s in skip)]
                smart_first = sorted(avail, key=lambda x: 0 if "llama-3.3" in x else (1 if "llama-4" in x else (2 if "70b" in x else 3)))
                rep, last_err = "", ""
                for mid in smart_first:
                    try:
                        rep = g_client.chat.completions.create(model=mid, temperature=0.15, messages=[{"role": "system", "content": sm}, *[{"role": x["role"], "content": x["raw"]} for x in st.session_state.msgs if "raw" in x][-4:], {"role": "user", "content": uin}]).choices[0].message.content
                        if rep:
                            break
                    except Exception as me:
                        last_err = str(me)
                        continue
                if not rep:
                    rep = f"⚠️ Groq Error ({last_err[:150]})"
            except Exception as e:
                rep = f"⚠️ Groq Error: {e}"
               
            full_html = f"{pills}<br>{rep}" if pills else rep
        st.session_state.msgs.append({"role": "assistant", "content": full_html, "raw": rep})
        if voice_on:
            try:
                st.session_state.audio = asyncio.run(make_voice(rep, VOICES[chosen_voice]))
            except Exception:
                pass
        st.rerun()
elif st.session_state.mode == "Live":
    st.markdown("<div class='welcome-box'><div class='star-badge'>🔴 LIVE TICKER</div><div class='welcome-title'>Minute-by-Minute Match & News</div></div>", unsafe_allow_html=True)
    lc1, lc2 = st.columns([3, 1])
    topic = lc1.text_input("Match or News Topic:", value="T20 live cricket score today")
    auto_ref = lc2.toggle("🔄 Auto-Refresh (60s)", value=False)
    if st.button("⚡ Fetch Live Update", use_container_width=True) or auto_ref:
            try:
             ist_now = datetime.utcnow() + timedelta(hours=5, minutes=30)
             q_words = [w for w in topic.replace("?", "").split() if w.lower() not in ("what", "is", "are", "the", "tell", "me", "about", "important", "latest", "today", "todays")]
             clean_topic = (" " + " ".join(q_words) + " ").replace(" tn ", " Tamil Nadu ").replace(" TN ", " Tamil Nadu ").strip() or "Tamil Nadu news"
             g_dom = ".".join(["news", "google", "com"])
             items = []
             for span in ("when:1d", "when:3d"):
                g_rss = chr(47).join(["https:", "", g_dom, "rss", f"search?q={urllib.parse.quote(clean_topic + ' ' + span)}&hl=en-IN&gl=IN&ceid=IN:en"])
                root = ET.fromstring(requests.get(g_rss, headers={"User-Agent": "Mozilla/5.0"}, timeout=5).text)
                items = root.findall(".//item")[:5]
                if items:
                    break
             if not items:
                st.warning("No live headlines found right now. Try a shorter keyword like 'Tamil Nadu news' or 'India cricket'!")
             else:
                ctx = "\n".join([f"- {it.findtext('title','')} ({it.findtext('pubDate','')})" for it in items])
                g_live = Groq(api_key=GROQ_KEY.strip())
                skip = ("whisper", "guard", "tts", "orpheus", "playai", "compound", "qwen")
                avail = [m.id for m in g_live.models.list().data if not any(s in m.id.lower() for s in skip)]
                best_m = next((m for m in avail if "llama-3.3" in m or "llama-4" in m or "70b" in m), avail[0])
                summary = g_live.chat.completions.create(model=best_m, temperature=0.1, messages=[{"role": "system", "content": f"You are Star AI Live Ticker (Today: {ist_now.strftime('%B %d, %Y %I:%M %p IST')}). Summarize these live Indian news/match headlines crisply in English with bullet points without inventing scores:"}, {"role": "user", "content": f"Topic: {topic}\n\nHeadlines:\n{ctx}"}]).choices[0].message.content
                st.markdown(f"<div class='ai-bubble'><b>🔴 LIVE UPDATE ({ist_now.strftime('%I:%M:%S %p IST')})</b><br><br>{summary}</div>", unsafe_allow_html=True)
            
                
                  
            except Exception:
                st.error("⚠️ Star AI Live Ticker is temporarily busy. Please click Fetch Live Update again!")
       
    if auto_ref:
        time.sleep(60); st.rerun()

elif st.session_state.mode == "Image":
    st.markdown("<div class='welcome-box'><div class='star-badge'>🎨 1248p STUDIO</div><div class='welcome-title'>Create Realistic Images</div><div class='welcome-sub'>2 side-by-side variations • Type 'cartoon' or 'sketch' only if needed</div></div>", unsafe_allow_html=True)
    ca, cb = st.columns([3, 1])
    img_p = ca.text_input("Describe your image:", placeholder="e.g. A lion standing on a mountain with its baby lion, lightning background...")
    res_c = cb.selectbox("Resolution:", ["1248x1248", "1920x1080", "1248x1872"])
    if st.button("✨ Generate 2 Variations", use_container_width=True) and img_p:
        safe, warn = check_safety(img_p)
        if not safe:
            st.error(warn)
        else:
            with st.spinner("Rendering 2 HD variations..."):
                ic = wants_cartoon(img_p); ref = refine_prompt(img_p, ic)
                suf = "stylized cartoon art, crisp lines, 4k" if ic else "raw DSLR photograph, Sony A7R V 85mm lens, hyper-realistic fur and textures, dramatic natural lighting, 4k, zero cartoon"
                w, h = res_c.split("x")
                ic1, ic2 = st.columns(2)
                for idx, (col, seed) in enumerate([(ic1, 101), (ic2, 777)], 1):
                    url = chr(47).join(["https:", "", "image.pollinations.ai", "prompt", urllib.parse.quote(f"{ref}, {suf}")]) + f"?width={w}&height={h}&seed={seed}&model=flux&nologo=true&enhance=true"
                    r = requests.get(url, timeout=90)
                    if r.status_code == 200:
                        col.image(r.content, caption=f"Image {idx}")
                        st.session_state.lib.append({"prompt": img_p, "bytes": r.content})
                        col.download_button(f"⬇️ Download Image {idx}", data=r.content, file_name=f"star_ai_{idx}.png", mime="image/png", key=f"dl_{idx}")

elif st.session_state.mode == "Video":
    st.markdown("<div class='welcome-box'><div class='star-badge'>🎬 VIDEO STUDIO</div><div class='welcome-title'>Generate HD AI Videos</div></div>", unsafe_allow_html=True)
    c1, c2 = st.columns([3, 1])
    vid_p = c1.text_input("Describe the video scene:")
    dur = c2.selectbox("Duration:", [5.0, 7.0], format_func=lambda x: f"{int(x)} Seconds")
    up_img = st.file_uploader("Optional: Upload image to animate", type=["png", "jpg", "jpeg"])
    if st.button("🎬 Generate Video", use_container_width=True) and vid_p:
        safe, warn = check_safety(vid_p)
        if not safe:
            st.error(warn)
        else:
            with st.spinner(f"Generating {int(dur)}s HD video..."):
                try:
                    ic = wants_cartoon(vid_p); ref = refine_prompt(vid_p, ic)
                    neg = "blurry, distorted" if ic else "cartoon, anime, 3d render, plastic, painting, blurry, white glow outline, distorted"
                    client = Client("Lightricks/ltx-video-distilled", token=HF_TOKEN if HF_TOKEN else None)
                    tp = None
                    if up_img:
                        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
                            tmp.write(up_img.read()); tp = tmp.name
                    res = client.predict(prompt=ref, negative_prompt=neg, input_image_filepath=handle_file(tp) if tp else None, input_video_filepath=None, height_ui=720, width_ui=1280, mode="image-to-video" if tp else "text-to-video", duration_ui=float(dur), ui_frames_to_use=int(dur*8)+1, seed_ui=42, randomize_seed=True, ui_guidance_scale=3.3, improve_texture_flag=True, api_name="/image_to_video" if tp else "/text_to_video")
                    vp = res[0]["video"] if isinstance(res, (list, tuple)) else res["video"]
                    with open(vp, "rb") as f:
                        vb = f.read()
                    st.video(vb)
                    st.download_button("⬇️ Download MP4", data=vb, file_name="star_ai.mp4", mime="video/mp4")
                except Exception as e:
                    err_s = str(e)
                    if "quota" in err_s.lower() or "zerogpu" in err_s.lower() or "429" in err_s:
                        import re
                        m_time = re.search(r"(\d{1,2}:\d{2}:\d{2})", err_s)
                        wait_t = m_time.group(1) if m_time else "24 hours"
                        st.info(f"⏳ Today's free video quota is over, friend! Please wait for **{wait_t}** and try again—meanwhile, you can create unlimited 1248p images or chat anytime! 😊")
                    else:
                        st.warning("⚠️ Star AI Video Studio is currently busy. Please try again in a few moments, friend! 😊")
            

elif st.session_state.mode == "Library":
    st.markdown("<div class='welcome-box'><div class='star-badge'>🖼️ LIBRARY</div><div class='welcome-title'>Your Generated Creations</div></div>", unsafe_allow_html=True)
    if not st.session_state.lib:
        st.info("No images generated yet.")
    else:
        cols = st.columns(3)
        for i, item in enumerate(reversed(st.session_state.lib)):
            cols[i % 3].image(item["bytes"], caption=item["prompt"][:40])
