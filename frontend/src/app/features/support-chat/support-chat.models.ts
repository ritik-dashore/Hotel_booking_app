export interface HotelPolicySource {
  document_id: number;
  chunk_index: number;
  text: string;
  score: number;
}

export interface HotelPolicyAnswerRequest {
  query: string;
  limit?: number;
}

export interface HotelPolicyAnswerResponse {
  answer: string;
  sources: HotelPolicySource[];
}

export interface ChatMessage {
  role: 'assistant' | 'customer';
  content: string;
  sources?: HotelPolicySource[];
}
