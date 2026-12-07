from typing import Any
from pydantic import BaseModel, Field


class SettingsUpdate(BaseModel):
    askPermission: bool | None = None
    leadClipPath: str | None = None
    videoBaseDir: str | None = None
    courseraUrl: str | None = None


class StepRunRequest(BaseModel):
    stepId: str = Field(..., min_length=1)
    approved: bool = False


class StepResetRequest(BaseModel):
    stepId: str = Field(..., min_length=1)


class CourseConfigUpdate(BaseModel):
    courseraUrl: str | None = None
    leadClipPath: str | None = None
    videoBaseDir: str | None = None
    courseStatus: str | None = None


class ScanCoursesRequest(BaseModel):
    courseraUrl: str | None = None
    searchQuery: str | None = None


class ImportExistingCourseRequest(BaseModel):
    courseUrl: str = Field(..., min_length=1)
    courseTitle: str | None = None


class ApiResponse(BaseModel):
    ok: bool = True
    state: dict[str, Any] | None = None
    step: dict[str, Any] | None = None
    error: str | None = None
