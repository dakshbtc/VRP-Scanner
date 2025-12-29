from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import desc
from database import get_db
from celery_client import celery_client

router = APIRouter()


class VRPDataPoint(BaseModel):
    """VRP data point model"""
    symbol: str
    implied_volatility: float
    realized_volatility: float
    vrp: float
    vrp_percentage: float
    underlying_price: float
    time_to_expiration: float
    calculation_timestamp: str


class VRPDataRequest(BaseModel):
    """Request model for VRP data"""
    vrp_data: List[VRPDataPoint]


@router.post("/vrp/data", response_model=dict)
async def receive_vrp_data(request: VRPDataRequest, db: Session = Depends(get_db)):
    """
    Receive VRP calculation results from the engine and store in database.
    
    This endpoint receives VRP data calculated by the engine service
    and stores it in the database using SQLAlchemy.
    """
    try:
        stored_count = 0
        
        for data_point in request.vrp_data:
            try:
                # Parse timestamp
                timestamp = datetime.fromisoformat(data_point.calculation_timestamp.replace('Z', '+00:00'))
                
                # Create VRPData record
                vrp_record = VRPData(
                    symbol=data_point.symbol,
                    timestamp=timestamp,
                    underlying_price=data_point.underlying_price,
                    implied_volatility=data_point.implied_volatility,
                    realized_volatility=data_point.realized_volatility,
                    vrp=data_point.vrp,
                    mfiv=None,  # Not provided in request
                    lookback_days=None,  # Not provided in request
                )
                
                db.add(vrp_record)
                stored_count += 1
            except Exception as e:
                print(f"⚠️  Error storing data point for {data_point.symbol}: {e}")
                continue
        
        db.commit()
        
        print(f"✅ Stored {stored_count}/{len(request.vrp_data)} VRP data points in database")
        
        return {
            "status": "success",
            "received": len(request.vrp_data),
            "stored": stored_count,
            "message": f"Successfully stored {stored_count} VRP data points in database"
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error processing VRP data: {str(e)}")


@router.post("/vrp/scan", response_model=dict)
async def trigger_vrp_scan(symbols: Optional[List[str]] = None, lookback_days: Optional[int] = None):
    """
    Trigger a VRP scan task using Celery.
    
    Args:
        symbols: Optional list of symbols to scan (e.g., ["NSE:RELIANCE", "NSE:TCS"]).
                 If None or empty, scans all available equity symbols.
        lookback_days: Optional number of days for realized volatility calculation
    
    Returns:
        Task information including Celery task_id
    """
    try:
        # Send task to Celery
        # Note: Task name must match the task name in celery_tasks.py
        task = celery_client.send_task(
            'scan_vrp',
            args=[symbols, lookback_days],
            kwargs={}
        )
        
        message = (
            f"VRP scan task queued for all equity symbols"
            if not symbols
            else f"VRP scan task queued for {len(symbols)} symbols"
        )
        
        return {
            "status": "success",
            "task_id": task.id,
            "message": message,
            "symbols": symbols if symbols else "all equity symbols",
            "state": task.state
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error queuing task: {str(e)}"
        )


@router.get("/vrp/task/{task_id}", response_model=dict)
async def get_task_result(task_id: str):
    """
    Get result of a VRP scan task from Celery.
    
    Args:
        task_id: Celery task ID to check results for
    
    Returns:
        Task result and status
    """
    try:
        # Get task result from Celery
        task_result = celery_client.AsyncResult(task_id)
        
        if task_result.state == 'PENDING':
            # Task is still waiting or doesn't exist
            return {
                "status": "pending",
                "task_id": task_id,
                "state": task_result.state,
                "message": "Task is pending or does not exist"
            }
        elif task_result.state == 'PROGRESS':
            # Task is in progress
            return {
                "status": "in_progress",
                "task_id": task_id,
                "state": task_result.state,
                "meta": task_result.info
            }
        elif task_result.state == 'SUCCESS':
            # Task completed successfully
            return {
                "status": "success",
                "task_id": task_id,
                "state": task_result.state,
                "result": task_result.result
            }
        elif task_result.state == 'FAILURE':
            # Task failed
            return {
                "status": "failed",
                "task_id": task_id,
                "state": task_result.state,
                "error": str(task_result.info) if task_result.info else "Task failed"
            }
        else:
            return {
                "status": "unknown",
                "task_id": task_id,
                "state": task_result.state
            }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error fetching task result: {str(e)}"
        )


@router.get("/vrp/data", response_model=dict)
async def get_vrp_data(
    symbol: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """
    Get VRP data from database using SQLAlchemy.
    
    Args:
        symbol: Optional symbol to filter by
        limit: Maximum number of records to return
        
    Returns:
        Dictionary with VRP data records
    """
    try:
        # Build query
        query = db.query(VRPData)
        
        # Filter by symbol if provided
        if symbol:
            query = query.filter(VRPData.symbol == symbol)
        
        # Order by timestamp descending and limit
        query = query.order_by(desc(VRPData.timestamp)).limit(limit)
        
        # Execute query
        records = query.all()
        
        # Convert to dictionaries
        data = [
            {
                "id": record.id,
                "symbol": record.symbol,
                "timestamp": record.timestamp.isoformat() if record.timestamp else None,
                "underlying_price": float(record.underlying_price) if record.underlying_price else None,
                "implied_volatility": float(record.implied_volatility) if record.implied_volatility else None,
                "realized_volatility": float(record.realized_volatility) if record.realized_volatility else None,
                "vrp": float(record.vrp) if record.vrp else None,
                "mfiv": float(record.mfiv) if record.mfiv else None,
                "lookback_days": record.lookback_days,
                "created_at": record.created_at.isoformat() if record.created_at else None,
            }
            for record in records
        ]
        
        return {
            "status": "success",
            "count": len(data),
            "data": data,
            "message": f"Retrieved {len(data)} VRP data records"
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error fetching VRP data: {str(e)}"
        )

