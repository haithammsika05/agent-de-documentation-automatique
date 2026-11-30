from pydantic import BaseModel, Field

from pydantic import BaseModel, Field

class ExplainCodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=30)


class ProjectAIAnalyzeRequest(BaseModel):
    project_path: str = Field(min_length=1)
    max_items: int = Field(default=10, ge=1, le=40)
class ExplainCodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=30)
