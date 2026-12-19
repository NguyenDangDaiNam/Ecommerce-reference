import { Component, OnInit, OnDestroy, ViewChild, ElementRef, inject, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterModule } from '@angular/router';
import {
  ChatConversationItem,
  ChatMessageItem,
  ChatService
} from '../../shared/services/chat.service';
import { AuthService } from '../../core/services/auth.service';
import { UIService } from '../../core/services/ui.service';
import { mediaUrl } from '../../core/utils/media-url';

@Component({
  selector: 'app-messages',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule],
  templateUrl: './messages.html',
  styleUrl: './messages.scss'
})
export class MessagesComponent implements OnInit, OnDestroy {
  private chatService = inject(ChatService);
  private authService = inject(AuthService);
  private uiService = inject(UIService);
  private route = inject(ActivatedRoute);
  private cdr = inject(ChangeDetectorRef);

  @ViewChild('messageScroll') messageScroll?: ElementRef<HTMLDivElement>;

  conversations: ChatConversationItem[] = [];
  activeConversation: ChatConversationItem | null = null;
  messages: ChatMessageItem[] = [];

  loadingList = true;
  loadingMessages = false;
  sending = false;

  filterMode: 'all' | 'unread' = 'all';
  searchQuery = '';
  draftText = '';

  readonly quickSuggestions = [
    'Sản phẩm này còn không bạn?',
    'Có kèm phụ kiện gì không bạn?',
    'Đã qua sửa chữa chưa bạn?',
    'Hẹn xem hàng ở đâu tiện bạn?'
  ];

  private pollTimer: any = null;

  ngOnInit(): void {
    const sellerIdParam = Number(this.route.snapshot.queryParamMap.get('sellerId'));
    const productIdParam = Number(this.route.snapshot.queryParamMap.get('productId'));
    const convIdParam = Number(this.route.snapshot.queryParamMap.get('conversationId'));

    if (sellerIdParam > 0) {
      this.chatService.startConversation(sellerIdParam, productIdParam > 0 ? productIdParam : null).subscribe({
        next: (conv) => {
          this.loadConversations(conv.conversation_id);
        },
        error: (err) => {
          this.uiService.showError(err.error?.detail || 'Không thể bắt đầu cuộc trò chuyện.');
          this.loadConversations();
        }
      });
    } else {
      this.loadConversations(convIdParam > 0 ? convIdParam : undefined);
    }

    // Poll every 3 seconds for near-real-time updates
    this.pollTimer = setInterval(() => {
      this.pollUpdates();
    }, 3000);
  }

  ngOnDestroy(): void {
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  get currentUserId(): number {
    return Number(this.authService.currentUser()?.user_id || 0);
  }

  get filteredConversations(): ChatConversationItem[] {
    let list = this.conversations;
    if (this.filterMode === 'unread') {
      list = list.filter(c => c.unread_count > 0);
    }
    const q = this.searchQuery.trim().toLowerCase();
    if (q) {
      list = list.filter(c =>
        (c.partner.display_name || '').toLowerCase().includes(q) ||
        (c.product?.title || '').toLowerCase().includes(q) ||
        (c.last_message || '').toLowerCase().includes(q)
      );
    }
    return list;
  }

  loadConversations(selectId?: number): void {
    this.loadingList = this.conversations.length === 0;
    this.chatService.getConversations().subscribe({
      next: (list) => {
        this.conversations = list || [];
        this.loadingList = false;

        const targetId = selectId || this.activeConversation?.conversation_id;
        if (targetId) {
          const found = this.conversations.find(c => c.conversation_id === targetId);
          if (found) {
            this.selectConversation(found, false);
          } else if (this.conversations.length > 0 && !this.activeConversation) {
            this.selectConversation(this.conversations[0], false);
          }
        } else if (this.conversations.length > 0) {
          this.selectConversation(this.conversations[0], false);
        }
        this.cdr.detectChanges();
      },
      error: () => {
        this.loadingList = false;
        this.cdr.detectChanges();
      }
    });
  }

  selectConversation(conv: ChatConversationItem, showLoader = true): void {
    const switching = this.activeConversation?.conversation_id !== conv.conversation_id;
    this.activeConversation = conv;
    if (showLoader && switching) {
      this.loadingMessages = true;
    }
    this.chatService.getMessages(conv.conversation_id).subscribe({
      next: (res) => {
        const prevCount = this.messages.length;
        this.activeConversation = res.conversation;
        this.messages = res.messages || [];
        this.loadingMessages = false;

        // Clear unread count locally for this conversation
        const idx = this.conversations.findIndex(c => c.conversation_id === conv.conversation_id);
        if (idx >= 0) {
          this.conversations[idx] = { ...this.conversations[idx], unread_count: 0, partner: res.conversation.partner };
          const totalUnread = this.conversations.reduce((s, c) => s + (c.unread_count || 0), 0);
          this.chatService.setUnreadCount(totalUnread);
        }

        this.cdr.detectChanges();
        if (switching || this.messages.length > prevCount) {
          this.scrollToBottom();
        }
      },
      error: () => {
        this.loadingMessages = false;
        this.cdr.detectChanges();
      }
    });
  }

  private pollUpdates(): void {
    this.chatService.getConversations().subscribe({
      next: (list) => {
        this.conversations = list || [];
        if (this.activeConversation) {
          const activeId = this.activeConversation.conversation_id;
          this.chatService.getMessages(activeId).subscribe({
            next: (res) => {
              const prevCount = this.messages.length;
              this.activeConversation = res.conversation;
              this.messages = res.messages || [];
              const idx = this.conversations.findIndex(c => c.conversation_id === activeId);
              if (idx >= 0) {
                this.conversations[idx] = { ...this.conversations[idx], unread_count: 0, partner: res.conversation.partner };
              }
              this.cdr.detectChanges();
              if (this.messages.length > prevCount) {
                this.scrollToBottom();
              }
            },
            error: () => {}
          });
        } else {
          this.cdr.detectChanges();
        }
      },
      error: () => {}
    });
  }

  sendQuickSuggestion(text: string): void {
    this.draftText = text;
    this.sendCurrentMessage();
  }

  sendCurrentMessage(): void {
    if (!this.activeConversation || this.sending) return;
    const content = this.draftText.trim();
    if (!content) return;

    this.sending = true;
    const convId = this.activeConversation.conversation_id;
    this.chatService.sendMessage(convId, content).subscribe({
      next: (msg) => {
        this.messages = [...this.messages, msg];
        this.draftText = '';
        this.sending = false;

        // Update preview in left list and move conversation to top
        const idx = this.conversations.findIndex(c => c.conversation_id === convId);
        if (idx >= 0) {
          const updated = {
            ...this.conversations[idx],
            last_message: msg.content,
            last_message_sender_id: msg.sender_id,
            last_message_at: msg.created_at
          };
          this.conversations.splice(idx, 1);
          this.conversations.unshift(updated);
        }
        this.cdr.detectChanges();
        this.scrollToBottom();
      },
      error: (err) => {
        this.sending = false;
        this.uiService.showError(err.error?.detail || 'Không thể gửi tin nhắn.');
        this.cdr.detectChanges();
      }
    });
  }

  onKeydown(event: KeyboardEvent): void {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.sendCurrentMessage();
    }
  }

  private scrollToBottom(): void {
    setTimeout(() => {
      const el = this.messageScroll?.nativeElement;
      if (el) {
        el.scrollTop = el.scrollHeight;
      }
    }, 40);
  }

  getProductThumb(url?: string | null): string {
    return mediaUrl(url || '', 'assets/images/placeholder.png');
  }

  getPartnerInitial(name?: string): string {
    return (name || 'U').trim().charAt(0).toUpperCase();
  }

  getRelativeTime(dateStr?: string | null): string {
    if (!dateStr) return '';
    const t = new Date(dateStr).getTime();
    if (!Number.isFinite(t)) return '';
    const diffMin = Math.floor((Date.now() - t) / 60000);
    if (diffMin < 1) return 'Vừa xong';
    if (diffMin < 60) return `${diffMin} phút trước`;
    const diffHour = Math.floor(diffMin / 60);
    if (diffHour < 24) return `${diffHour} giờ trước`;
    const diffDay = Math.floor(diffHour / 24);
    return `${diffDay} ngày trước`;
  }
}
