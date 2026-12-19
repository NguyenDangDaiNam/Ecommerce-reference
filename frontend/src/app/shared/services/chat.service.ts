import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, tap } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface ChatPartner {
  user_id: number;
  display_name: string;
  is_pro_store: boolean;
  last_active_at: string | null;
  is_online: boolean;
  activity_text: string;
}

export interface ChatProductSummary {
  product_id: number;
  title: string;
  slug?: string | null;
  price: number;
  thumbnail_url?: string | null;
  transfer_method?: number;
  pickup_province?: string | null;
  quantity?: number;
}

export interface ChatConversationItem {
  conversation_id: number;
  buyer_id: number;
  seller_id: number;
  my_role: 'buyer' | 'seller';
  partner: ChatPartner;
  product: ChatProductSummary | null;
  last_message: string | null;
  last_message_sender_id: number | null;
  last_message_at: string | null;
  unread_count: number;
}

export interface ChatMessageItem {
  message_id: number;
  conversation_id: number;
  sender_id: number;
  content: string;
  is_read: boolean;
  created_at: string;
}

@Injectable({
  providedIn: 'root'
})
export class ChatService {
  private http = inject(HttpClient);
  private baseUrl = `${environment.apiUrl}/chat`;

  private unreadCountSubject = new BehaviorSubject<number>(0);
  unreadCount$ = this.unreadCountSubject.asObservable();

  heartbeat(): Observable<{ unread_count: number }> {
    return this.http.post<{ unread_count: number }>(`${this.baseUrl}/heartbeat`, {}).pipe(
      tap((res) => this.unreadCountSubject.next(res?.unread_count || 0))
    );
  }

  refreshUnreadCount(): Observable<{ unread_count: number }> {
    return this.http.get<{ unread_count: number }>(`${this.baseUrl}/unread-count`).pipe(
      tap((res) => this.unreadCountSubject.next(res?.unread_count || 0))
    );
  }

  setUnreadCount(count: number): void {
    this.unreadCountSubject.next(Math.max(0, count));
  }

  startConversation(sellerId: number, productId?: number | null): Observable<ChatConversationItem> {
    return this.http.post<ChatConversationItem>(`${this.baseUrl}/conversations/start`, {
      seller_id: sellerId,
      product_id: productId ?? null
    });
  }

  getConversations(): Observable<ChatConversationItem[]> {
    return this.http.get<ChatConversationItem[]>(`${this.baseUrl}/conversations`).pipe(
      tap((list) => {
        const total = (list || []).reduce((sum, c) => sum + (c.unread_count || 0), 0);
        this.unreadCountSubject.next(total);
      })
    );
  }

  getMessages(conversationId: number): Observable<{
    conversation: ChatConversationItem;
    messages: ChatMessageItem[];
  }> {
    return this.http.get<{ conversation: ChatConversationItem; messages: ChatMessageItem[] }>(
      `${this.baseUrl}/conversations/${conversationId}/messages`
    );
  }

  sendMessage(conversationId: number, content: string): Observable<ChatMessageItem> {
    return this.http.post<ChatMessageItem>(
      `${this.baseUrl}/conversations/${conversationId}/messages`,
      { content }
    );
  }
}
