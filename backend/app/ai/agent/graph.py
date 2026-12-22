from collections.abc import Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, SystemMessage
from langchain_core.tools import BaseTool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.graph.state import CompiledStateGraph

from app.ai.agent.state import AgentState
from app.core.config import get_settings

SYSTEM_PROMPT = (
    "You are a friendly conversational assistant for a hotel booking marketplace. "
    "Answer general questions clearly and briefly. You do not have access to hotel "
    "inventory, bookings, or hotel policies yet, so do not claim to search or change them."
)
TOOLS: list[BaseTool] = []


class AgentError(Exception):
    pass


class AgentConfigurationError(AgentError):
    pass


class AgentInvocationError(AgentError):
    pass


def create_gemini_chat_model() -> ChatGoogleGenerativeAI:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise AgentConfigurationError("GEMINI_API_KEY is required to use the AI conversation endpoint")

    return ChatGoogleGenerativeAI(
        model=settings.gemini_chat_model,
        api_key=settings.gemini_api_key,
        temperature=0.2,
    )


def build_agent_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
) -> CompiledStateGraph:
    chat_model = model if model is not None else create_gemini_chat_model()
    registered_tools = TOOLS if tools is None else list(tools)

    def assistant(state: AgentState) -> dict[str, list[BaseMessage]]:
        response = chat_model.invoke([SystemMessage(content=SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [response]}

    graph_builder = StateGraph(AgentState)
    graph_builder.add_node("assistant", assistant)
    graph_builder.add_node("tools", ToolNode(registered_tools))
    graph_builder.add_edge(START, "assistant")
    graph_builder.add_conditional_edges(
        "assistant",
        tools_condition,
        {"tools": "tools", END: END},
    )
    graph_builder.add_edge("tools", "assistant")
    return graph_builder.compile()


def run_conversation(messages: Sequence[AnyMessage]) -> str:
    try:
        graph = build_agent_graph()
        result = graph.invoke({"messages": list(messages)})
    except AgentError:
        raise
    except Exception as error:
        raise AgentInvocationError("The AI assistant could not complete the conversation") from error

    response = result["messages"][-1]
    if not isinstance(response, AIMessage) or not isinstance(response.content, str):
        raise AgentInvocationError("The AI assistant returned an unexpected response")
    if not response.content.strip():
        raise AgentInvocationError("The AI assistant returned an empty response")
    return response.content.strip()
