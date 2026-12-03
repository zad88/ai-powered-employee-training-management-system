from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CourseCertificateIssue(BaseModel):
    certificate_number: str | None = Field(default=None, max_length=150)
    certificate_uri: str | None = Field(default=None, max_length=1000)


class CourseCertificateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    enrollment_id: int
    certificate_number: str | None = None
    certificate_uri: str | None = None
    issued_at: datetime
    issued_by_user_id: int | None = None
