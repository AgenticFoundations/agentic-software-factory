from asf_control_plane.errors import ControlPlaneError


class SandboxNotFoundError(ControlPlaneError):
    detail = "The project has no sandbox with this id."
