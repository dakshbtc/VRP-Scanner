"""
Pydantic response schemas for API endpoints.
"""
from pydantic import BaseModel
from typing import Optional


class HealthResponse(BaseModel):
    """Health check response model"""
    status: str
    message: str


class MessageResponse(BaseModel):
    """Generic message response model"""
    message: str

