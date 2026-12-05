"""Endpoints that are specified but not built yet."""

from typing import NoReturn

from fastapi import HTTPException, status

from asf_control_plane.routers.responses import error_response

NOT_IMPLEMENTED_DETAIL = "Not implemented yet."
NOT_IMPLEMENTED = {501: error_response(501, NOT_IMPLEMENTED_DETAIL)}


def not_implemented() -> NoReturn:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, NOT_IMPLEMENTED_DETAIL)
