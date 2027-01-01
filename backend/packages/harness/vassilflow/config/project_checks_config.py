"""Configuration for running a project's code: the images its owner may pick from."""

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class CheckEnvironment(BaseModel):
    """One local Docker image that projects may run their code in."""

    name: str = Field(min_length=1, max_length=64, description="Name that project owners pick; a project stores it, so a rename switches the project's checks off")
    description: str = Field(default="", max_length=200, description="What the image holds, shown next to its name")
    image_id: str = Field(pattern=r"^sha256:[0-9a-f]{64}$", description="Immutable ID of a local Linux image with Python, pytest and the projects' dependencies; it is never pulled")


class ProjectChecksConfig(BaseModel):
    """Off while ``environments`` is empty.

    Only the operator names images, here. The owner of a project picks one by its
    name in the project's settings; neither the API nor an agent takes an image,
    a command or a path.
    """

    environments: list[CheckEnvironment] = Field(default_factory=list, max_length=20, description="Images that project owners can switch on for their projects")

    browser: Literal["chrome", "msedge", "chromium"] | None = Field(
        default=None,
        description="Browser on this machine that opens the pages of a project, without a network and with an empty profile; needs the `browser` extra. `chromium` is Playwright's own, the others are the installed ones",
    )

    scripts: str | None = Field(
        default=None,
        max_length=64,
        description="Name of the environment in which agents run Python of their own (`run_python`), in chats and on the work board, without a network and on a copy of the files; None: they run none",
    )

    @field_validator("environments")
    @classmethod
    def _unique_names(cls, value: list[CheckEnvironment]) -> list[CheckEnvironment]:
        if len({entry.name for entry in value}) != len(value):
            raise ValueError("project_checks.environments must have unique names")
        return value

    @model_validator(mode="after")
    def _known_script_environment(self) -> "ProjectChecksConfig":
        if self.scripts is not None and self.image(self.scripts) is None:
            raise ValueError("project_checks.scripts must name one of project_checks.environments")
        return self

    def image(self, name: str | None) -> str | None:
        """The image of a stored choice, or None once the operator removed it."""
        return next((entry.image_id for entry in self.environments if entry.name == name), None)
