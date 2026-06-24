import streamlit as st
import httpx
from pypdf import PdfReader

INGEST_URL = "http://localhost:8000/ingest"
STREAM_URL = "http://localhost:8000/chat/stream"

st.set_page_config(page_title="Oakridge Admin Desk", page_icon="🏫")
st.title("🏫 Oakridge Academy FAQ Chatbot")

if "messages" not in st.session_state:
    st.session_state.messages = []
if "pdf_ready" not in st.session_state:
    st.session_state.pdf_ready = False

with st.sidebar:
    st.header("⚙️ Upload Student Handbook")
    uploaded_file = st.file_uploader("Ingest Student Handbook (PDF)", type="pdf")
    
    if uploaded_file and not st.session_state.pdf_ready:
        with st.spinner("Extracting parameters and updating vector core..."):
            reader = PdfReader(uploaded_file)
            raw_text = "".join([page.extract_text() + "\n" for page in reader.pages])
            
            try:
                resp = httpx.post(INGEST_URL, json={"text": raw_text}, timeout=60.0)
                if resp.status_code == 200:
                    st.success(f"Indexed {resp.json().get('chunks_indexed')} Vector Blocks!")
                    st.session_state.pdf_ready = True
                else:
                    st.error("Backend database handshake rejected.")
            except Exception as e:
                st.error(f"Failed to connect to backend engine: {e}")

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Inquire about uniform rules, health codes, or campus policies..."):
    st.chat_message("user").markdown(prompt)
    st.session_state.messages.append({"role": "user", "content": prompt})

    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_text = ""
        
        try:
            with httpx.Client(timeout=None) as client:
                with client.stream("POST", STREAM_URL, json={"query": prompt}) as r:
                    for line in r.iter_lines():
                        if line.startswith("data: "):
                            token = line[6:]
                            if token == "[DONE]":
                                break
                            full_text += token
                            placeholder.markdown(full_text + "▌")
            placeholder.markdown(full_text)
            st.session_state.messages.append({"role": "assistant", "content": full_text})
        except Exception as e:
            st.error(f"Network stream failure: {e}")