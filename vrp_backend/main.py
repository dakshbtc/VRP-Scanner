from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routes import router
from config import (
    CORS_ORIGINS,
    CORS_CREDENTIALS,
    CORS_METHODS,
    CORS_HEADERS,
    API_TITLE,
    API_DESCRIPTION,
    API_VERSION,
    HOST,
    PORT,
)
import uvicorn

# Initialize FastAPI app
app = FastAPI(
    title=API_TITLE,
    description=API_DESCRIPTION,
    version=API_VERSION
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=CORS_CREDENTIALS,
    allow_methods=CORS_METHODS,
    allow_headers=CORS_HEADERS,
)

# Include routers
app.include_router(router)


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT)
