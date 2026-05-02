from pydantic import BaseModel, Field


class ContactEnrollRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    handle: str = Field(min_length=1, max_length=240)
    platform: str = Field(min_length=1, max_length=40)
