"""Authenticated video metadata and bounded, revocable monitoring streams."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from starlette.background import BackgroundTask

from backend.services.auth_service import auth_service
from backend.services.session_service_pg import session_service_pg as session_service
from backend.services.video_service_pg import MonitorBusy, video_service

router = APIRouter(prefix="/videos", tags=["Videos"])


def source_error(error):
    if isinstance(error, (FileNotFoundError, LookupError)):
        return HTTPException(404, "Session or video file not found")
    if isinstance(error, ValueError):
        return HTTPException(400, "Invalid video source")
    return HTTPException(422, "Video cannot be opened or decoded")


@router.get("/info")
def get_video_info():
    try:
        return video_service.get_video_info()
    except (OSError, RuntimeError, ValueError, LookupError) as error:
        raise source_error(error) from None


@router.get("/frame")
def get_video_frame():
    try:
        return Response(video_service.get_first_frame_jpeg(), media_type="image/jpeg")
    except (OSError, RuntimeError, ValueError, LookupError) as error:
        raise source_error(error) from None


@router.get("/sessions/{session_id}/monitor")
def monitor_session_video(session_id: str, request: Request,
                          transport: Literal["mjpeg", "sse"] = Query(default="mjpeg")):
    session = session_service.get_session_config(session_id)
    if session is None:
        raise HTTPException(404, "Session not found")
    if session["status"] != "RUNNING":
        raise HTTPException(409, "Session must be RUNNING to monitor video")
    token = None
    try:
        token = video_service.reserve_monitor(session_id)
        video_service.get_video_info(session_id)
    except MonitorBusy as error:
        raise HTTPException(409, str(error)) from None
    except (LookupError, ValueError, RuntimeError, OSError) as error:
        if token:
            video_service.release_monitor(session_id, token)
        session_service.mark_stream_error(session_id)
        raise source_error(error) from None
    except Exception:
        if token:
            video_service.release_monitor(session_id, token)
        raise
    hashed = request.state.auth_token_hash
    return StreamingResponse(
        video_service.generate_monitoring_stream(
            session_id, token, transport=transport,
            authorize=lambda: bool(auth_service.authenticate_hash(hashed)),
        ),
        media_type="text/event-stream" if transport == "sse" else "multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"},
        background=BackgroundTask(video_service.release_monitor, session_id, token, finish=True),
    )
