export interface AgentChatRequest {
  message: string;
  conversation_id?: string;
}

export interface AgentChatResponse {
  conversation_id: string;
  reply: string;
}

export interface ChatMessage {
  role: 'assistant' | 'customer';
  content: string;
}
