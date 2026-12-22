"""Configuration for the post-write source check and the run verification verdict."""

from typing import Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from vassilflow.config._boolean_guards import reject_boolean

DEFAULT_TEST_TOOLS: tuple[str, ...] = ("run_project_tests",)


class WriteCheckConfig(BaseModel):
    """Check written source files and collect evidence for the run verdict."""

    enabled: bool = Field(default=True, description="Check the syntax of files after a successful write and record run verification evidence")
    javascript: bool = Field(default=True, description="Check .js, .mjs and .cjs files with `node --check` when Node.js is on the Gateway host; it parses the file and runs no code")
    references: bool = Field(default=True, description="Check that local files an .html page (script, link, img) or an ES module (relative import) refers to exist")
    api_contract: bool = Field(default=False, description="Compare the API calls in a written frontend file with the FastAPI routes of the same project; only certain mismatches are reported")
    timeout_seconds: float = Field(default=10.0, gt=0, le=120, description="Time limit of one `node --check` call")
    max_file_bytes: int = Field(default=2_000_000, ge=1, description="Larger files are recorded as written but not checked")
    test_tools: list[str] = Field(default_factory=lambda: list(DEFAULT_TEST_TOOLS), description="Tools whose exit code reports a test run, in addition to test commands run through bash")
    block_dependents_on: list[Literal["failed", "partial", "unverified"]] = Field(
        default_factory=lambda: ["failed"],
        description="A coordination task whose run ends success with one of these verdicts settles as verification_failed, so tasks that depend on it do not start",
    )
    verdict_enabled: bool = Field(default=True, description="Persist a run.verification event with the run's verdict when the run ends")

    @field_validator("timeout_seconds", mode="before")
    @classmethod
    def _reject_boolean_float(cls, value: object, info: ValidationInfo) -> object:
        return reject_boolean(value, info, kind="a number")

    @field_validator("max_file_bytes", mode="before")
    @classmethod
    def _reject_boolean_int(cls, value: object, info: ValidationInfo) -> object:
        return reject_boolean(value, info, kind="an integer")
