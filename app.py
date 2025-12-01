from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from prisma import Prisma
from agents import process_query
import uvicorn
import contextlib

# Global Prisma client
db = Prisma()

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    await db.connect()
    yield
    await db.disconnect()

app = FastAPI(title="Real Estate Chatbot", lifespan=lifespan)

class QueryRequest(BaseModel):
    query: str

class QueryResponse(BaseModel):
    intent: str
    response: str
    followup_question: str | None = None
    options_for_followup_questions: list[str] = []
    cards: list[dict] = []

@app.post("/chat", response_model=QueryResponse)
async def chat_endpoint(request: QueryRequest):
    try:
        result = await process_query(request.query, db)
        return QueryResponse(
            intent=result["intent"], 
            response=result["response"],
            followup_question=result.get("followup_question"),
            options_for_followup_questions=result.get("options_for_followup_questions", []),
            cards=result.get("cards", [])
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/")
def read_root():
    return {"message": "Welcome to the Real Estate Chatbot API"}

if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
