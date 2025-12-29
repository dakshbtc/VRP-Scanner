from fastapi import APIRouter
from schemas import MessageResponse

router = APIRouter()


@router.get("/status", response_model=MessageResponse)
async def get_status():
    """Get API status"""
    return {"message": "VRP Scanner API is operational"}

