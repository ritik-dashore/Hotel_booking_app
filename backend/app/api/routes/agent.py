from fastapi import APIRouter, HTTPException, status
from langchain_core.messages import AIMessage, HumanMessage

from app.ai.agent.graph import AgentError, run_conversation
from app.schemas.agent import ConversationRequest, ConversationResponse

router = APIRouter(prefix="/agent", tags=["AI conversation"])


@router.post("/chat", response_model=ConversationResponse)
def chat(request: ConversationRequest) -> ConversationResponse:
    messages = [
        AIMessage(content=turn.content) if turn.role == "assistant" else HumanMessage(content=turn.content)
        for turn in request.history
    ]
    messages.append(HumanMessage(content=request.message))

    try:
        reply = run_conversation(messages)
    except AgentError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    return ConversationResponse(reply=reply)
