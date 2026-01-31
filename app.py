import streamlit as st
import requests
import re
import base64
import os
import time
import img2pdf
from PIL import Image
import io

# --- PAGE CONFIG ---
st.set_page_config(page_title="7/12 Automator Pro", page_icon="📄", layout="wide")

# --- CUSTOM CSS ---
st.markdown("""
<style>
    .stButton>button {
        width: 100%;
        border-radius: 5px;
        height: 3em;
        background-color: #FF4B4B;
        color: white;
    }
    div[data-testid="stExpander"] div[role="button"] p {
        font-size: 1.1rem;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

# --- ROBUST BACKEND CLASS ---
class BhulekhBot:
    def __init__(self):
        self.url = "https://bhulekh.mahabhumi.gov.in/NewBhulekh.aspx"
        self.session = requests.Session()
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36",
            "X-MicrosoftAjax": "Delta=true",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Referer": self.url,
            "Origin": "https://bhulekh.mahabhumi.gov.in"
        }
        self.state = {}
        self.last_response_text = ""

    def update_state(self, ajax_text):
        """
        State Parser: Essential for maintaining session sync.
        Captures ViewState from both partial updates and full page loads.
        """
        self.last_response_text = ajax_text
        
        # 1. Pipe-Delimited (Async Updates)
        if "|" in ajax_text:
            parts = ajax_text.split('|')
            for i in range(len(parts)):
                token = parts[i]
                if token in ["__VIEWSTATE", "__EVENTVALIDATION", "__VIEWSTATEGENERATOR"]:
                    if i + 1 < len(parts):
                        self.state[token] = parts[i+1]

        # 2. Standard HTML Hidden Inputs (Fallback)
        # We parse this even on Async updates because sometimes they are mixed.
        # Regex is faster and more robust than BS4 for this specific task.
        for key in ["__VIEWSTATE", "__EVENTVALIDATION", "__VIEWSTATEGENERATOR"]:
            # Pattern A: id="KEY" value="VALUE"
            match = re.search(fr'id="{key}"[^>]*value="([^"]*)"', ajax_text)
            if match: self.state[key] = match.group(1)
            
            # Pattern B: value="VALUE" id="KEY"
            match = re.search(fr'value="([^"]*)"[^>]*id="{key}"', ajax_text)
            if match: self.state[key] = match.group(1)

        # 3. Catch other hidden inputs (ViewStateId, etc) to be safe
        # We use a simple regex loop for this
        hidden_inputs = re.findall(r'<input[^>]*type="hidden"[^>]*>', ajax_text, re.IGNORECASE)
        for tag in hidden_inputs:
            id_match = re.search(r'id="([^"]+)"', tag)
            val_match = re.search(r'value="([^"]*)"', tag)
            if id_match:
                raw_id = id_match.group(1)
                # Don't overwrite the main system keys we just handled specifically
                if not raw_id.startswith("__"): 
                    name = raw_id.replace("_", "$")
                    val = val_match.group(1) if val_match else ""
                    self.state[name] = val

    def get_dropdown(self, html, partial_id):
        """Finds options using Regex to avoid parser errors on partial HTML."""
        select_start = re.search(fr'<select[^>]*id="[^"]*{partial_id}"[^>]*>', html, re.IGNORECASE)
        if not select_start: return []

        start_idx = select_start.end()
        end_idx = html.find('</select>', start_idx)
        if end_idx == -1: return []

        content = html[start_idx:end_idx]
        items = re.findall(r'value="([^"]+)"[^>]*>(.*?)</option>', content, re.IGNORECASE)
        
        clean_items = []
        for val, name in items:
            name = name.strip()
            val = val.strip()
            if val and val != "0" and "--" not in name and "Select" not in name:
                clean_items.append({"name": name, "id": val})
        return clean_items

    def init_session(self):
        try:
            res = self.session.get(self.url, headers=self.headers)
            self.update_state(res.text)
            return self.get_dropdown(res.text, "ddlMainDist")
        except: return []

    def fetch_talukas(self, dist_id):
        payload = {
            "ctl00$ContentPlaceHolder1$ScriptManager1": "ctl00$ContentPlaceHolder1$UpdatePanel1|ctl00$ContentPlaceHolder1$ddlMainDist",
            "__EVENTTARGET": "ctl00$ContentPlaceHolder1$ddlMainDist",
            **self.state, "ctl00$ContentPlaceHolder1$ddlMainDist": dist_id, "__ASYNCPOST": "true"
        }
        res = self.session.post(self.url, headers=self.headers, data=payload)
        self.update_state(res.text)
        return self.get_dropdown(res.text, "ddlTalForAll")

    def fetch_villages(self, dist_id, tal_id):
        payload = {
            "ctl00$ContentPlaceHolder1$ScriptManager1": "ctl00$ContentPlaceHolder1$UpdatePanel1|ctl00$ContentPlaceHolder1$ddlTalForAll",
            "__EVENTTARGET": "ctl00$ContentPlaceHolder1$ddlTalForAll",
            **self.state, 
            "ctl00$ContentPlaceHolder1$ddlMainDist": dist_id,
            "ctl00$ContentPlaceHolder1$ddlTalForAll": tal_id,
            "ctl00$ContentPlaceHolder1$rbtnSelectType": "SelectSatbara", 
            "__ASYNCPOST": "true"
        }
        res = self.session.post(self.url, headers=self.headers, data=payload)
        self.update_state(res.text)
        return self.get_dropdown(res.text, "ddlVillForAll")

    def select_village(self, dist_id, tal_id, vil_id):
        payload = {
            "ctl00$ContentPlaceHolder1$ScriptManager1": "ctl00$ContentPlaceHolder1$UpdatePanel1|ctl00$ContentPlaceHolder1$ddlVillForAll",
            "__EVENTTARGET": "ctl00$ContentPlaceHolder1$ddlVillForAll",
            **self.state, "ctl00$ContentPlaceHolder1$ddlMainDist": dist_id,
            "ctl00$ContentPlaceHolder1$ddlTalForAll": tal_id, "ctl00$ContentPlaceHolder1$ddlVillForAll": vil_id,
            "ctl00$ContentPlaceHolder1$rbtnSelectType": "SelectSatbara", "__ASYNCPOST": "true"
        }
        res = self.session.post(self.url, headers=self.headers, data=payload)
        self.update_state(res.text)
        time.sleep(0.5)

    def search_surveys(self, dist_id, tal_id, vil_id, survey_no):
        payload = {
            "ctl00$ContentPlaceHolder1$ScriptManager1": "ctl00$ContentPlaceHolder1$UpdatePanel1|ctl00$ContentPlaceHolder1$btnsearchfind",
            "__EVENTTARGET": "", **self.state,
            "ctl00$ContentPlaceHolder1$ddlMainDist": dist_id, "ctl00$ContentPlaceHolder1$ddlTalForAll": tal_id,
            "ctl00$ContentPlaceHolder1$ddlVillForAll": vil_id, "ctl00$ContentPlaceHolder1$rbtnSearchType": "17",
            "ctl00$ContentPlaceHolder1$ddlSelectSearchType": "2", "ctl00$ContentPlaceHolder1$txtcsno": survey_no,
            "ctl00$ContentPlaceHolder1$rbtnSelectType": "SelectSatbara", "ctl00$ContentPlaceHolder1$rbtnULPIN": "Know-no",
            "__ASYNCPOST": "true", "ctl00$ContentPlaceHolder1$btnsearchfind": "Search"
        }
        res = self.session.post(self.url, headers=self.headers, data=payload)
        self.update_state(res.text)
        
        # Check for captcha in search response
        match = re.search(r'data:image/png;base64,([A-Za-z0-9+/=]+)', res.text)
        captcha_b64 = match.group(1) if match else None
        
        return self.get_dropdown(res.text, "ddlsurveyno"), captcha_b64

    def get_captcha_image(self, dist_id, tal_id, vil_id, survey_no, sub_id):
        x, y = 15, 15
        payload = {
            "ctl00$ContentPlaceHolder1$ScriptManager1": "ctl00$ContentPlaceHolder1$UpdatePanel1|ctl00$ContentPlaceHolder1$btnreferesh",
            "__EVENTTARGET": "", **self.state,
            "ctl00$ContentPlaceHolder1$ddlMainDist": dist_id, "ctl00$ContentPlaceHolder1$ddlTalForAll": tal_id,
            "ctl00$ContentPlaceHolder1$ddlVillForAll": vil_id, "ctl00$ContentPlaceHolder1$txtcsno": survey_no,
            "ctl00$ContentPlaceHolder1$ddlsurveyno": sub_id, "ctl00$ContentPlaceHolder1$rbtnSelectType": "SelectSatbara",
            "ctl00$ContentPlaceHolder1$btnreferesh.x": str(x), "ctl00$ContentPlaceHolder1$btnreferesh.y": str(y),
            "__ASYNCPOST": "true"
        }
        res = self.session.post(self.url, headers=self.headers, data=payload)
        self.update_state(res.text)
        match = re.search(r'data:image/png;base64,([A-Za-z0-9+/=]+)', res.text)
        return match.group(1) if match else None

    def download_file(self, dist_id, tal_id, vil_id, survey_no, sub_id, captcha):
        # 1. Handshake
        payload_shake = {
            "ctl00$ContentPlaceHolder1$ScriptManager1": "ctl00$ContentPlaceHolder1$UpdatePanel1|ctl00$ContentPlaceHolder1$ddlsurveyno",
            "__EVENTTARGET": "ctl00$ContentPlaceHolder1$ddlsurveyno", **self.state,
            "ctl00$ContentPlaceHolder1$ddlMainDist": dist_id, "ctl00$ContentPlaceHolder1$ddlTalForAll": tal_id,
            "ctl00$ContentPlaceHolder1$ddlVillForAll": vil_id, "ctl00$ContentPlaceHolder1$txtcsno": survey_no,
            "ctl00$ContentPlaceHolder1$ddlsurveyno": sub_id, "ctl00$ContentPlaceHolder1$rbtnSelectType": "SelectSatbara",
            "ctl00$ContentPlaceHolder1$rbtnSearchType": "17", "ctl00$ContentPlaceHolder1$ddlSelectSearchType": "2",
            "__ASYNCPOST": "true"
        }
        res_shake = self.session.post(self.url, headers=self.headers, data=payload_shake)
        
        # --- CRITICAL FIX: CAPTURE NEW STATE FROM HANDSHAKE ---
        self.update_state(res_shake.text)

        # 2. Submit
        payload_submit = {
            "ctl00$ContentPlaceHolder1$ScriptManager1": "ctl00$ContentPlaceHolder1$UpdatePanel1|ctl00$ContentPlaceHolder1$btnmainsubmit",
            "__EVENTTARGET": "", **self.state,
            "ctl00$ContentPlaceHolder1$ddlMainDist": dist_id, "ctl00$ContentPlaceHolder1$ddlTalForAll": tal_id,
            "ctl00$ContentPlaceHolder1$ddlVillForAll": vil_id, "ctl00$ContentPlaceHolder1$txtcsno": survey_no,
            "ctl00$ContentPlaceHolder1$ddlsurveyno": sub_id, "ctl00$ContentPlaceHolder1$txtmobile1": "9999999999",
            "ctl00$ContentPlaceHolder1$txtcaptcha": captcha, "ctl00$ContentPlaceHolder1$rbtnSelectType": "SelectSatbara",
            "ctl00$ContentPlaceHolder1$rbtnSearchType": "17", "ctl00$ContentPlaceHolder1$ddlSelectSearchType": "2",
            "ctl00$ContentPlaceHolder1$rbtnULPIN": "Know-no", "__ASYNCPOST": "true",
            "ctl00$ContentPlaceHolder1$btnmainsubmit": "Submit"
        }
        res = self.session.post(self.url, headers=self.headers, data=payload_submit)
        
        # Update state again for next loop
        self.update_state(res.text) 
        
        # --- Find JPEG Document ---
        match = re.search(r'src="data:image/(?:jpeg|jpg);base64,([^"]+)"', res.text, re.IGNORECASE)
        if match:
            return match.group(1)
        return None

# --- INITIALIZE STATE ---
if 'bot' not in st.session_state:
    st.session_state.bot = BhulekhBot()
    st.session_state.districts = st.session_state.bot.init_session()
    st.session_state.talukas = []
    st.session_state.villages = []
    st.session_state.search_results = {}
    st.session_state.captcha_img = None
    st.session_state.ready_to_download = False

# --- SIDEBAR: LOCATION SELECTOR ---
with st.sidebar:
    st.title("📍 Location Setup")
    
    if st.button("🔄 Reset Connection"):
        st.session_state.bot = BhulekhBot()
        st.session_state.districts = st.session_state.bot.init_session()
        st.session_state.talukas = []
        st.session_state.villages = []
        st.session_state.search_results = {}
        st.session_state.captcha_img = None
        st.session_state.ready_to_download = False
        st.success("Reset Done!")
        time.sleep(0.5)
        st.experimental_rerun()

    # District
    dist_names = [d['name'] for d in st.session_state.districts]
    sel_dist = st.selectbox("Select District", [""] + dist_names)
    
    if sel_dist:
        dist_obj = next(d for d in st.session_state.districts if d['name'] == sel_dist)
        if 'last_dist' not in st.session_state or st.session_state.last_dist != sel_dist:
            with st.spinner("Fetching Talukas..."):
                st.session_state.talukas = st.session_state.bot.fetch_talukas(dist_obj['id'])
                st.session_state.last_dist = sel_dist
            st.session_state.villages = []
            st.session_state.search_results = {}
            st.session_state.captcha_img = None
            st.session_state.ready_to_download = False
            
        # Taluka
        tal_names = [t['name'] for t in st.session_state.talukas]
        sel_tal = st.selectbox("Select Taluka", [""] + tal_names)
        
        if sel_tal:
            tal_obj = next(t for t in st.session_state.talukas if t['name'] == sel_tal)
            if 'last_tal' not in st.session_state or st.session_state.last_tal != sel_tal:
                with st.spinner("Fetching Villages..."):
                    st.session_state.villages = st.session_state.bot.fetch_villages(dist_obj['id'], tal_obj['id'])
                    st.session_state.last_tal = sel_tal
                st.session_state.search_results = {}
                st.session_state.captcha_img = None
                st.session_state.ready_to_download = False
                
            # Village
            vil_names = [v['name'] for v in st.session_state.villages]
            sel_vil = st.selectbox("Select Village", [""] + vil_names)
            
            if sel_vil:
                vil_obj = next(v for v in st.session_state.villages if v['name'] == sel_vil)
                st.session_state.selected_location = {
                    "d": dist_obj['id'], "t": tal_obj['id'], "v": vil_obj['id'],
                    "name": f"{sel_vil}_{sel_tal}"
                }
                if 'last_vil' not in st.session_state or st.session_state.last_vil != sel_vil:
                    st.session_state.bot.select_village(dist_obj['id'], tal_obj['id'], vil_obj['id'])
                    st.session_state.last_vil = sel_vil

    with st.expander("🛠️ Debug Info"):
        if st.button("Show Response"):
            st.text(st.session_state.bot.last_response_text[:2000])

# --- MAIN PAGE ---
st.title("📄 7/12 Satbara Automator")
st.markdown("---")

if 'selected_location' in st.session_state:
    st.success(f"Active Location: **{sel_vil}, {sel_tal}, {sel_dist}**")
    
    col1, col2 = st.columns([3, 1])
    with col1:
        raw_input = st.text_input("Enter Survey Numbers (comma separated)", placeholder="e.g. 156, 157/1")
    with col2:
        expand_mode = st.checkbox("Fetch ALL sub-divisions?", value=True)

    if st.button("🔍 Search Records"):
        with st.spinner("Scanning database..."):
            st.session_state.search_results = {}
            loc = st.session_state.selected_location
            st.session_state.captcha_img = None 
            
            tokens = [t.strip() for t in raw_input.split(',') if t.strip()]
            groups = {}
            for t in tokens:
                match = re.match(r'^(\d+)', t)
                if match:
                    base = match.group(1)
                    if base not in groups: groups[base] = set()
                    if t == base: groups[base].add('BASE_ONLY')
                    else: groups[base].add(t.replace("-", "").strip())

            for base, targets in groups.items():
                res, captcha_found = st.session_state.bot.search_surveys(loc['d'], loc['t'], loc['v'], base)
                
                if captcha_found and not st.session_state.captcha_img:
                    st.session_state.captcha_img = captcha_found
                
                valid = []
                for rec in res:
                    norm_name = rec['name'].replace("-", "").strip()
                    if norm_name in targets: valid.append(rec)
                    elif 'BASE_ONLY' in targets:
                        if expand_mode:
                            if rec['name'].startswith(base): valid.append(rec)
                        elif rec['name'] == base: valid.append(rec)
                
                if valid:
                    st.session_state.search_results[base] = valid
            
            if st.session_state.search_results:
                st.session_state.ready_to_download = True
                if not st.session_state.captcha_img:
                    first_base = list(st.session_state.search_results.keys())[0]
                    first_rec = st.session_state.search_results[first_base][0]
                    b64 = st.session_state.bot.get_captcha_image(loc['d'], loc['t'], loc['v'], first_base, first_rec['id'])
                    st.session_state.captcha_img = b64
            else:
                st.warning("No records found.")

    if st.session_state.get('ready_to_download') and st.session_state.search_results:
        st.markdown("### ✅ Found Records")
        total_files = 0
        for base, recs in st.session_state.search_results.items():
            with st.expander(f"Survey {base} ({len(recs)} files)", expanded=True):
                st.write(", ".join([r['name'] for r in recs]))
                total_files += len(recs)

        st.markdown("### 🔐 Security Check")
        c1, c2 = st.columns([1, 2])
        with c1:
            if st.session_state.captcha_img:
                st.image(base64.b64decode(st.session_state.captcha_img), caption="Server Captcha")
            else:
                st.warning("Captcha didn't load.")
            
            if st.button("🔄 Refresh Captcha"):
                with st.spinner("Refreshing..."):
                    loc = st.session_state.selected_location
                    first_base = list(st.session_state.search_results.keys())[0]
                    first_rec = st.session_state.search_results[first_base][0]
                    b64 = st.session_state.bot.get_captcha_image(loc['d'], loc['t'], loc['v'], first_base, first_rec['id'])
                    if b64:
                        st.session_state.captcha_img = b64
                        st.experimental_rerun()
        
        with c2:
            user_captcha = st.text_input("Enter Captcha Code", key="captcha_input")
        
        if st.button("🚀 Start Download"):
            if not user_captcha:
                st.error("Please enter the captcha code!")
            else:
                progress_bar = st.progress(0)
                status_text = st.empty()
                downloaded_paths = []
                loc = st.session_state.selected_location
                counter = 0
                
                for base, recs in st.session_state.search_results.items():
                    st.session_state.bot.search_surveys(loc['d'], loc['t'], loc['v'], base)
                    for rec in recs:
                        status_text.text(f"Downloading: {rec['name']}...")
                        success = False
                        for retry in range(10): 
                            b64_pdf = st.session_state.bot.download_file(loc['d'], loc['t'], loc['v'], base, rec['id'], user_captcha)
                            if b64_pdf:
                                fname = f"temp_{counter}.jpg"
                                with open(fname, "wb") as f: f.write(base64.b64decode(b64_pdf))
                                downloaded_paths.append(fname)
                                success = True
                                break
                            else:
                                time.sleep(2)
                        if not success: st.warning(f"Failed: {rec['name']}")
                        counter += 1
                        progress_bar.progress(counter / total_files)

                if downloaded_paths:
                    status_text.text("Processing PDF...")
                    A4_W, A4_H = 2480, 3508
                    a4_images = []
                    for p in downloaded_paths:
                        try:
                            img = Image.open(p)
                            img_ratio = img.width / img.height
                            new_w = A4_W if img_ratio > (A4_W/A4_H) else int(A4_H * img_ratio)
                            new_h = int(A4_W / img_ratio) if img_ratio > (A4_W/A4_H) else A4_H
                            img_r = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
                            bg = Image.new('RGB', (A4_W, A4_H), (255, 255, 255))
                            bg.paste(img_r, ((A4_W - new_w)//2, (A4_H - new_h)//2))
                            t_name = p + ".jpg"
                            bg.save(t_name, quality=80)
                            a4_images.append(t_name)
                        except: pass
                    
                    pdf_bytes = img2pdf.convert(a4_images)
                    for f in downloaded_paths + a4_images:
                        try: os.remove(f)
                        except: pass
                        
                    st.success("🎉 Completed!")
                    st.download_button("⬇️ Download PDF", pdf_bytes, file_name=f"{loc['name']}.pdf", mime="application/pdf")
                else:
                    st.error("Download failed. Captcha might be wrong.")
else:
    st.info("👈 Select Location from sidebar")