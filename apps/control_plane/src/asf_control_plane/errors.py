class ControlPlaneError(Exception):
    status: int
    detail: str
