import os

import requests
import streamlit as st


API_URL = os.getenv("API_URL", "http://localhost:8000")


st.set_page_config(page_title="VRP Scanner", layout="wide")

st.title("VRP Scanner Frontend")

st.sidebar.header("Settings")
st.sidebar.write(f"Backend API URL: `{API_URL}`")


def check_backend_health():
    try:
        r = requests.get(f"{API_URL}/health", timeout=3)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": str(e)}


st.subheader("Backend health")
health = check_backend_health()
st.json(health)


