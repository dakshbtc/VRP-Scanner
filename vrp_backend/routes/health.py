from fastapi import APIRouter
from schemas import HealthResponse, MessageResponse

router = APIRouter()


@router.get("/", response_model=MessageResponse)
async def root():
    """Root endpoint"""
    return {"message": "Welcome to VRP Scanner API"}


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "message": "API is running"}

