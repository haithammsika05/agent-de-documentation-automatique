from pydantic import BaseModel, Field


from pydantic import BaseModel, Field
from pydantic import BaseModel, Field


class ExplainCodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=30)

class ExplainCodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="python", max_length=30)

class AnalyzeRequest(BaseModel):
    project_path: str = Field(
        min_length=1,
        description="Chemin local du projet à analyser"
    )


class GenerateReadmeRequest(BaseModel):
    project_path: str = Field(
        min_length=1,
        description="Chemin du projet à documenter"
    )
    output_path: str = Field(
        min_length=1,
        description="Chemin du README à générer"
    )
