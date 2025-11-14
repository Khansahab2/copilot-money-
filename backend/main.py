# File: backend/backend/main.py (Bulletproof Version)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.apis.chat import router as chat_router
from dotenv import load_dotenv  # <-- IMPORT THIS
import os                       # <-- IMPORT THIS (if not already there)

# --- ADD THIS LINE AT THE VERY TOP ---
# This explicitly finds and loads the .env file into the environment
load_dotenv()
# ------------------------------------

# Create the main FastAPI application instance
app = FastAPI(
    title="Copilate Money API",
    description="Backend API for the Copilate Money educational chatbot.",
    version="1.0.0",
)

# --- CORS Middleware block (already have this) ---
origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include the chat router
app.include_router(chat_router)

# A simple root endpoint to confirm the server is running
@app.get("/")
def read_root():
    # Let's add a quick test to see if the key is loaded
    gemini_key = os.getenv("GEMINI_API_KEY")
    key_status = "Loaded Successfully" if gemini_key else "NOT FOUND"
    return {
        "status": "ok",
        "message": "Welcome to the Copilate Money API!",
        "gemini_key_status": key_status
    }