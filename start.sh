#!/bin/bash
# Boot the FastAPI Backend framework on port 8000
uvicorn backend:app --host 0.0.0.0 --port 8000 &

# Boot the Streamlit Frontend on port 8501
streamlit run frontend.py --server.port 8501 --server.address 0.0.0.0