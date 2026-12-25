import yaml
from pydantic import BaseModel, ConfigDict

DEFAULT_DRAFT_TIMEOUT_MINUTES = 60


class ProjectSettings(BaseModel):
    """The project's own settings its runtime follows."""

    # Frozen only: an older runtime must accept settings that gain a field.
    model_config = ConfigDict(frozen=True)

    requirements_draft_timeout_minutes: int


def dump_project_settings(settings: ProjectSettings) -> str:
    return yaml.safe_dump(settings.model_dump(mode="json"), sort_keys=False)


def load_project_settings(text: str) -> ProjectSettings:
    return ProjectSettings.model_validate(yaml.safe_load(text))
