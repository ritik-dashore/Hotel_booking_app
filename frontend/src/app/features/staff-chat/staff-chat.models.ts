export type StaffConversationStatus = 'open' | 'closed';
export type StaffMessageSender = 'customer' | 'hotel_owner' | 'ai_assistant';

export interface StaffChatConversation {
  id: number;
  hotel_id: number;
  hotel_name: string;
  customer_id: number;
  status: StaffConversationStatus;
  created_at: string;
  updated_at: string;
  last_message: string | null;
}

export interface StaffChatMessage {
  id: number;
  conversation_id: number;
  sender_id: number | null;
  sender_type: StaffMessageSender;
  content: string;
  created_at: string;
}
