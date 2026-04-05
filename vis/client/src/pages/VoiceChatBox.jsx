import React, { useEffect, useRef } from 'react';

function VoiceChatBox({ messages, voiceStatus, assistantRunning, transcriptMode }) {
  const messagesRef = useRef(null);

  useEffect(() => {
    const node = messagesRef.current;
    if (!node) {
      return;
    }
    node.scrollTop = node.scrollHeight;
  }, [messages, voiceStatus]);

  return (
    <section className="voice-chat-box" aria-label="Voice conversation transcript">
      {/* <div className="voice-chat-header">
        <div>
          <strong>Conversation</strong>
          <p>Voice session with visual dialogue history</p>
        </div>
        <span className={`voice-chat-badge ${assistantRunning ? 'active' : 'idle'}`}>
          {assistantRunning ? 'Live' : 'Standby'}
        </span>
      </div> */}

      <div ref={messagesRef} className="voice-chat-messages">
        {messages.map((message, index) => {
          const isAssistant = message.role === 'assistant';
          return (
            <div
              key={message.id || `${message.role}-${index}-${message.text.slice(0, 24)}`}
              className={`voice-chat-row ${isAssistant ? 'assistant' : 'user'}`}
            >
              <div className={`voice-chat-bubble ${isAssistant ? 'assistant' : 'user'}`}>
                <span className="voice-chat-role">{isAssistant ? 'Assistant' : 'You'}</span>
                <p>{message.text}</p>
              </div>
            </div>
          );
        })}
      </div>

      <div className="voice-chat-footer">
        <div className="voice-chat-status" aria-live="polite">
          <span className={`voice-chat-status-dot ${assistantRunning ? 'active' : 'idle'}`} />
          <span>{voiceStatus}</span>
        </div>
        <div className="voice-chat-source">{transcriptMode}</div>
      </div>
    </section>
  );
}

export default VoiceChatBox;