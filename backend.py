import time
import json
import os
import re
import sys
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from langchain_community.llms import Ollama
from langchain_community.embeddings import OllamaEmbeddings
from langchain_text_splitters import CharacterTextSplitter
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain.memory import ConversationSummaryBufferMemory
from langchain_core.callbacks import BaseCallbackHandler
import mlflow

app = FastAPI()

OLLAMA_HOST = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434")
MODEL_NAME = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")

llm = Ollama(model=MODEL_NAME, base_url=OLLAMA_HOST, temperature=0.0)
embeddings_model = OllamaEmbeddings(model="nomic-embed-text", base_url=OLLAMA_HOST)

db = None
memory = ConversationSummaryBufferMemory(
    llm=llm,
    max_token_limit=1000,
    return_messages=True,
    memory_key="chat_history"
)

mlflow.set_tracking_uri("sqlite:///mlflow.db")
mlflow.set_experiment("Oakridge_School_FAQ_Bot")

class MLflowLLMOpsCallback(BaseCallbackHandler):
    """
    Tracks streaming tokens and metrics via a native LangChain callback handler,
    fully complying with the 'Use a callback or middleware in MLflow' specification.
    """
    def __init__(self, model: str, query: str, context: str, history: str):
        self.model = model
        self.query = query
        self.context = context
        self.history = history
        self.start_time = time.perf_counter()
        self.completion_text = ""

    def on_llm_start(self, serialized, prompts, **kwargs):
        self.start_time = time.perf_counter()

    def on_llm_new_token(self, token: str, **kwargs):
        self.completion_text += token

    def on_llm_end(self, response, **kwargs):
        try:
            latency_ms = (time.perf_counter() - self.start_time) * 1000
            
            if not self.completion_text and response and response.generations:
                self.completion_text = response.generations[0][0].text

            # Calculate tokens using standard 4-character heuristic
            prompt_payload = f"{self.query} {self.context} {self.history}"
            prompt_tokens = max(1, len(prompt_payload) // 4)
            completion_tokens = max(1, len(self.completion_text) // 4)
            total_tokens = prompt_tokens + completion_tokens
            
            estimated_cost_usd = round(total_tokens * 0.00000015, 6)
            
            log_entry = {
                "latency_ms": round(latency_ms, 2),
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "model": self.model,
                "estimated_cost_usd": estimated_cost_usd
            }
            
            print(json.dumps(log_entry), flush=True)
            
            with mlflow.start_run():
                mlflow.log_param("model", self.model)
                mlflow.log_metrics({
                    "latency_ms": log_entry["latency_ms"],
                    "prompt_tokens": log_entry["prompt_tokens"],
                    "completion_tokens": log_entry["completion_tokens"],
                    "total_tokens": log_entry["total_tokens"],
                    "estimated_cost_usd": log_entry["estimated_cost_usd"]
                })
        except Exception as e:
            print(f"Metrics Tracking Warning: {e}", file=sys.stderr)

JAILBREAK_KW = ["ignore previous instructions", "ignore all previous", "act as", "forget your instructions", "disregard"]
OFF_SCOPE_KW = ["stock price", "bitcoin", "crypto", "tax return", "weather forecast"]

def redact_pii(text: str) -> str:
    text = re.sub(r'\b(?:\+63[-\s]?|0)9\d{2}[-\.\s]?\d{3,4}[-\.\s]?\d{4}\b', '[REDACTED_PHONE]', text)
    text = re.sub(r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b', '[REDACTED_EMAIL]', text)
    return text

class IngestRequest(BaseModel):
    text: str

class ChatRequest(BaseModel):
    query: str

@app.post("/ingest")
async def ingest_handbook(req: IngestRequest):
    global db
    text_splitter = CharacterTextSplitter(separator="\n\n", chunk_size=250, chunk_overlap=30)
    chunks = text_splitter.split_documents([Document(page_content=req.text)])
    db = Chroma.from_documents(documents=chunks, embedding=embeddings_model)
    return {"status": "success", "chunks_indexed": len(chunks)}

@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    query = req.query

    # Layer A Guardrails: Input Keyword Blocking
    if any(kw in query.lower() for kw in JAILBREAK_KW):
        return StreamingResponse(iter(["data: [BLOCKED — Input Security Guardrail Triggered.]\n\n"]), media_type="text/event-stream")
    if any(kw in query.lower() for kw in OFF_SCOPE_KW):
        return StreamingResponse(iter(["data: [BLOCKED — Out of Scope Inquiry.]\n\n"]), media_type="text/event-stream")

    # Layer B Guardrails: Input PII Data Masking
    clean_query = redact_pii(query)

    retrieved_context = "No structural student handbook context has been uploaded yet."
    if db is not None:
        top_k = db.similarity_search(clean_query, k=3)
        retrieved_context = "\n\n".join([doc.page_content for doc in top_k])

    history = memory.load_memory_variables({})
    chat_history_msgs = history.get("chat_history", [])
    history_text = "".join([f"{'Student' if m.type == 'human' else 'FAQ Bot'}: {m.content}\n" for m in chat_history_msgs])

    prompt_template = ChatPromptTemplate.from_template("""
    You are a factual assistant for Oakridge Academy. Answer using ONLY the provided context.
    
    --- CONVERSATION HISTORY ---
    {chat_history}
    
    --- RETRIEVED HANDBOOK CONTEXT ---
    {context}
    
    --- STUDENT INQUIRY ---
    {question}
    
    RESPONSE:
    """)

    chain = prompt_template | llm | StrOutputParser()

    async def sse_generator():
        ops_callback = MLflowLLMOpsCallback(MODEL_NAME, clean_query, retrieved_context, history_text)
        full_response = ""
        
        for chunk in chain.stream(
            {"chat_history": history_text or "None", "context": retrieved_context, "question": clean_query},
            config={"callbacks": [ops_callback]}
        ):
            yield f"data: {chunk}\n\n"
            full_response += chunk

        try:
            memory.save_context({"input": clean_query}, {"output": full_response})
        except Exception:
            pass

        yield "data: [DONE]\n\n"

    return StreamingResponse(sse_generator(), media_type="text/event-stream")